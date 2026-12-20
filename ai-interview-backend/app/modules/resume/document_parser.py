"""
文档解析模块（Document Parsing）

在原有 pdfplumber 纯文本抽取之上，补齐复杂文件解析能力：
- 多栏（multi-column）阅读顺序重排，避免双栏简历文字错乱；
- 表格结构识别并转为 Markdown（保留在正文供 LLM 理解）；
- 基于字号 / 关键词的标题（section）检测，输出结构感知的文本；
- 扫描件检测（含图片且几乎抽不到文字）；
- DOCX / TXT 多格式接入；
- 多模态 VLM OCR 兜底（能力检测后降级，不引入新依赖即可启用）。

设计原则（遵循项目最小改动铁律）：
- 仅依赖已安装库（pdfplumber / python-docx / PIL），不新增第三方库；
- VLM OCR 仅在配置 AI_OCR_ENABLED=True 且环境具备渲染器（PyMuPDF 或 pdf2image）
  与多模态模型（AI_VISION_MODEL）时启用，否则自动降级为清晰错误提示。
"""
import hashlib
import io
import logging
import math
import os
import re
import zipfile
from dataclasses import dataclass

logger = logging.getLogger(__name__)
MAX_DOCX_IMAGE_PIXELS = 20_000_000
MAX_DOCX_UNCOMPRESSED_BYTES = 100 * 1024 * 1024
MAX_DOCX_ARCHIVE_ENTRIES = 5_000
MAX_DOCUMENT_UPLOAD_BYTES = 30 * 1024 * 1024
MAX_PDF_PAGES = 100
PDF_RENDER_DPI = 150
MAX_PDF_RENDER_PIXELS = 20_000_000
MIN_TEXT_QUALITY_RATIO = 0.5

# ---- 阈值常量（集中配置，便于调参）----
# 横向连续空白带宽度 > 页面宽度的这个比例，视为分栏分隔。
# A4 宽 595pt，0.03 约合 18pt，能覆盖真实简历 20~50pt 的栏间距；
# 旧的 0.16 要求 95pt 空白，实测在真实双栏 PDF 上检出率为 0/30。
COLUMN_GAP_RATIO = 0.03        # 横向连续空白带宽度 > 页面宽度 3% 视为分栏分隔
LINE_TOL_RATIO = 0.6           # 行合并容差（相对字高）
HEADING_SIZE_RATIO = 1.22      # 字号 > 页面中位数 * 1.22 视为标题候选
HEADING_MAX_LEN = 30           # 标题最大字符数，超过则不当标题
SECTION_KEYWORDS = (
    "教育", "工作", "项目", "实习", "经历", "技能", "荣誉", "奖励", "证书",
    "自我", "评价", "社团", "校园", "研究", "竞赛", "语言", "兴趣", "求职",
    "意向", "获奖", "社会", "实践",
)


def validate_document_content(file_content: bytes, file_name: str) -> None:
    """校验上传文档的文件签名，并检查压缩包元数据是否在限制范围内。"""
    ext = os.path.splitext(file_name)[1].lower()
    if ext not in (".pdf", ".docx", ".txt", ".md", ".text"):
        raise ValueError(f"不支持的文件类型：{ext}")
    if not file_content:
        raise ValueError("简历文件不能为空")
    if len(file_content) > MAX_DOCUMENT_UPLOAD_BYTES:
        raise ValueError("文件大小不能超过 30MB")

    if ext == ".pdf":
        if b"%PDF-" not in file_content[:1024]:
            raise ValueError("文件内容与 PDF 格式不匹配")
        return

    if ext == ".docx":
        try:
            with zipfile.ZipFile(io.BytesIO(file_content)) as archive:
                entries = archive.infolist()
                if len(entries) > MAX_DOCX_ARCHIVE_ENTRIES:
                    raise ValueError("DOCX 文件包含过多压缩条目")
                if sum(entry.file_size for entry in entries) > MAX_DOCX_UNCOMPRESSED_BYTES:
                    raise ValueError("DOCX 解压后的内容不能超过 100MB")
                names = {entry.filename for entry in entries}
        except zipfile.BadZipFile as exc:
            raise ValueError("文件内容与 DOCX 格式不匹配") from exc

        if "[Content_Types].xml" not in names or "word/document.xml" not in names:
            raise ValueError("文件内容与 DOCX 格式不匹配")
        return

    if b"%PDF-" in file_content[:1024]:
        raise ValueError("文件内容是 PDF，请使用 .pdf 扩展名")
    if zipfile.is_zipfile(io.BytesIO(file_content)):
        try:
            with zipfile.ZipFile(io.BytesIO(file_content)) as archive:
                names = set(archive.namelist())
        except zipfile.BadZipFile:
            names = set()
        if "[Content_Types].xml" in names and "word/document.xml" in names:
            raise ValueError("文件内容是 DOCX，请使用 .docx 扩展名")

    control_chars = sum(
        byte < 32 and byte not in (9, 10, 12, 13) for byte in file_content
    )
    if b"\x00" in file_content or control_chars > max(1, len(file_content) // 100):
        raise ValueError("文件内容与文本格式不匹配")


def _has_poor_native_text(text: str, min_chars: int) -> bool:
    visible_chars = [char for char in text if not char.isspace()]
    if not visible_chars:
        return True

    meaningful_chars = sum(char.isalnum() for char in visible_chars)
    if meaningful_chars < min_chars:
        return True
    return meaningful_chars / len(visible_chars) < MIN_TEXT_QUALITY_RATIO


def _median(vals):
    vals = [v for v in vals if v]
    if not vals:
        return 0
    s = sorted(vals)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2.0


def _looks_like_heading(text: str) -> bool:
    t = text.strip()
    if not t or len(t) > HEADING_MAX_LEN:
        return False
    if any(k in t for k in SECTION_KEYWORDS):
        return True
    # 全大写英文短词（如 EDUCATION / SKILLS）
    # 注意不能直接用 t.isupper()：中文和标点不参与大小写判定，
    # 所以 "· A/B 测试" 的 isupper() 也是 True，会被误判成标题。
    # 必须要求整串都是 ASCII 字母（允许空格），且全大写。
    if len(t) >= 2 and all(ch.isascii() and (ch.isalpha() or ch.isspace()) for ch in t):
        letters = [ch for ch in t if ch.isalpha()]
        if letters and all(ch.isupper() for ch in letters):
            return True
    return False


def _group_lines(words: list) -> list:
    """把已按 top 排序的 word 列表，按纵向邻近度聚合成行；行内按 x0 排序。"""
    if not words:
        return []
    lines = []
    cur = [words[0]]
    cur_top = words[0]["top"]
    h = (words[0].get("bottom") or words[0]["top"] + 10) - words[0]["top"]
    tol = max(2.0, h * LINE_TOL_RATIO)
    for w in words[1:]:
        if abs(w["top"] - cur_top) <= tol:
            cur.append(w)
        else:
            lines.append(cur)
            cur = [w]
            cur_top = w["top"]
            h = (w.get("bottom") or w["top"] + 10) - w["top"]
            tol = max(2.0, h * LINE_TOL_RATIO)
    lines.append(cur)
    for line in lines:
        line.sort(key=lambda w: w["x0"])
    return lines


def _detect_column_divider(words: list, page_w: float) -> float | None:
    """
    基于词的水平投影，查找贯穿页面高度的竖向空白带，作为分栏分隔线 x 坐标。
    找不到返回 None（单栏）。
    """
    bins = 100
    col_w = page_w / bins
    col_span = [None] * bins
    for w in words:
        b = min(bins - 1, int(w["x0"] / col_w))
        e = min(bins - 1, int(w["x1"] / col_w))
        for i in range(b, e + 1):
            if col_span[i] is None:
                col_span[i] = [w["top"], w["bottom"]]
            else:
                col_span[i][0] = min(col_span[i][0], w["top"])
                col_span[i][1] = max(col_span[i][1], w["bottom"])

    min_gap_bins = max(2, int(COLUMN_GAP_RATIO * bins))
    i = 0
    n = bins
    while i < n:
        if col_span[i] is None:
            j = i
            while j < n and col_span[j] is None:
                j += 1
            if j - i >= min_gap_bins and i > 0 and j < n:
                # 空白带左右均有文字 → 视为分栏分隔
                return (i + (j - i) / 2.0) * col_w
            i = j
        else:
            i += 1
    return None


def _extract_page_text(page) -> tuple[str, list]:
    """返回 (按阅读顺序重排的正文, 检测到的章节标题列表)。"""
    # extra_attrs=["size"] 是必需的：pdfplumber 默认不返回字号，缺少它会让
    # 下面 `w.get("size") or 0` 恒为 0、median_size 恒为 0，从而使标题判定
    # `line_size >= median_size * HEADING_SIZE_RATIO` 恒为真，每行都被当成标题。
    words = page.extract_words(extra_attrs=["size"])
    if not words:
        return "", []

    page_w = page.width
    divider = _detect_column_divider(words, page_w)
    if divider is not None:
        # 双栏：左栏整体读完再读右栏，避免上下错乱
        left = sorted([w for w in words if w["x0"] < divider], key=lambda w: w["top"])
        right = sorted([w for w in words if w["x0"] >= divider], key=lambda w: w["top"])
        lines = _group_lines(left) + _group_lines(right)
        logger.info(f"[doc-parse] 检测到多栏，分隔线 x={divider:.1f}（页面宽 {page_w:.1f}）")
    else:
        lines = _group_lines(sorted(words, key=lambda w: w["top"]))

    sizes = [w.get("size") or 0 for w in words]
    median_size = _median(sizes) or 0

    headings = []
    out_lines = []
    for line in lines:
        line_text = " ".join(w["text"] for w in line).strip()
        if not line_text:
            continue
        line_size = max((w.get("size") or 0) for w in line)
        is_heading = (line_size >= median_size * HEADING_SIZE_RATIO) or _looks_like_heading(line_text)
        if is_heading:
            headings.append({"title": line_text, "level": 2})
            out_lines.append(f"\n## {line_text}")
        else:
            out_lines.append(line_text)

    return "\n".join(out_lines).strip(), headings


def _table_to_markdown(rows: list) -> str:
    """把二维 cell 列表（含 None）转成 Markdown 表格（首行作表头）。"""
    clean = [r for r in rows if any(c is not None and str(c).strip() for c in r)]
    if not clean:
        return ""
    ncols = max(len(r) for r in clean)
    lines = []
    for ri, r in enumerate(clean):
        cells = [( "" if c is None else str(c).replace("\n", " ").strip()) for c in r]
        while len(cells) < ncols:
            cells.append("")
        lines.append("| " + " | ".join(cells) + " |")
        if ri == 0:
            lines.append("| " + " | ".join(["---"] * ncols) + " |")
    return "\n".join(lines)


def _extract_page_tables(page) -> list:
    """抽取页面表格并转 Markdown，失败则降级跳过。"""
    try:
        tables = page.extract_tables()
    except Exception as e:  # 极少数 PDF 表格解析会抛错，不能影响整页
        logger.warning(f"[doc-parse] extract_tables 失败: {e}")
        return []
    md_tables = []
    for tbl in tables:
        if not tbl:
            continue
        md = _table_to_markdown(tbl)
        if md:
            md_tables.append(md)
    return md_tables


def parse_pdf(file_path: str) -> "ParsedDocument":
    import pdfplumber
    from app.core.config import settings

    doc = ParsedDocument(source_type="pdf")
    min_chars = getattr(settings, "DOC_PARSER_MIN_TEXT_CHARS", 30)
    with pdfplumber.open(file_path) as pdf:
        doc.page_count = len(pdf.pages)
        if doc.page_count > MAX_PDF_PAGES:
            raise ValueError(f"PDF 页数不能超过 {MAX_PDF_PAGES} 页")
        parts = []
        for pi, page in enumerate(pdf.pages, start=1):
            page_has_images = bool(page.images)
            if page_has_images:
                doc.has_images = True
            page_text, headings = _extract_page_text(page)
            page_tables = _extract_page_tables(page)
            page_quality_text = "\n".join([page_text, *page_tables]).strip()
            doc.page_texts.append(
                "\n".join(
                    [*(f"[表格 P{pi}]\n{table}" for table in page_tables), page_text]
                ).strip()
            )
            if page_has_images and _has_poor_native_text(page_quality_text, min_chars):
                doc.scanned_pages.append(pi)
            for h in headings:
                doc.sections.append({**h, "page": pi})
            for t in page_tables:
                doc.tables.append({"page": pi, "markdown": t})
                parts.append(f"\n[表格 P{pi}]\n" + t)
            if page_text:
                parts.append(f"\n[第 {pi} 页]\n" + page_text)
        doc.text = "\n".join(parts).strip()

    doc.is_scanned = bool(doc.scanned_pages)
    if doc.is_scanned:
        page_list = ", ".join(str(page) for page in doc.scanned_pages)
        doc.warnings.append(f"检测到图片文字较少的页面（{page_list}），建议开启 OCR / 多模态解析")
    if not doc.text and not doc.tables:
        doc.warnings.append("未抽取到任何文本或表格")
    return doc


@dataclass(frozen=True)
class DocxImagePayload:
    anchor_id: str
    content_type: str
    image_bytes: bytes


class _DocxImageCollector:
    def __init__(self):
        self.payloads = []

    def add(self, part, relationship_id: str) -> str:
        target = part.related_parts.get(relationship_id)
        if target is None:
            return ""

        anchor_id = f"image-{len(self.payloads) + 1}"
        self.payloads.append(
            DocxImagePayload(
                anchor_id=anchor_id,
                content_type=target.content_type,
                image_bytes=target.blob,
            )
        )
        return f"[[DOCX_IMAGE:{anchor_id}]]"


def _iter_docx_paragraph_content(element, part, image_collector):
    from docx.oxml.ns import qn

    if element.tag == qn("w:t"):
        yield element.text or ""
        return
    if element.tag == qn("w:tab"):
        yield "\t"
        return
    if element.tag in (qn("w:br"), qn("w:cr")):
        yield "\n"
        return
    if element.tag in (qn("w:drawing"), qn("w:pict")):
        image_relationships = []
        for child in element.iter():
            if child.tag == qn("a:blip"):
                relationship_id = child.get(qn("r:embed"))
            elif child.tag.endswith("}imagedata"):
                relationship_id = child.get(qn("r:id"))
            else:
                continue
            if relationship_id and relationship_id not in image_relationships:
                image_relationships.append(relationship_id)
        for relationship_id in image_relationships:
            placeholder = image_collector.add(part, relationship_id)
            if placeholder:
                yield placeholder
        return
    if element.tag in (qn("w:pPr"), qn("w:rPr")):
        return

    for child in element.iterchildren():
        yield from _iter_docx_paragraph_content(child, part, image_collector)


def _docx_paragraph_text(paragraph, image_collector) -> str:
    return "".join(
        _iter_docx_paragraph_content(paragraph._p, paragraph.part, image_collector)
    ).strip()


def _docx_container_parts(container, image_collector, tables=None) -> list[str]:
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    parts = []
    for block in container.iter_inner_content():
        if isinstance(block, Paragraph):
            text = _docx_paragraph_text(block, image_collector)
            if text:
                parts.append(text)
        elif isinstance(block, Table):
            markdown = _docx_table_markdown(block, image_collector)
            if markdown:
                if tables is not None:
                    tables.append({"page": 0, "markdown": markdown})
                parts.append(f"[表格]\n{markdown}")
    return parts


def _docx_table_markdown(table, image_collector) -> str:
    rows = []
    for row in table.rows:
        cells = []
        for cell in row.cells:
            cell_parts = _docx_container_parts(cell, image_collector)
            cells.append("<br>".join(cell_parts))
        rows.append(cells)
    return _table_to_markdown(rows)


def parse_docx(file_path: str) -> "ParsedDocument":
    from docx import Document

    doc = ParsedDocument(source_type="docx")
    d = Document(file_path)   #先创建对象
    image_collector = _DocxImageCollector()
    parts = []
    seen_header_footer_parts = set()
    for section in d.sections:
        containers = [("页眉", section.header), ("页脚", section.footer)]
        if section.different_first_page_header_footer:
            containers.extend(
                [
                    ("首页页眉", section.first_page_header),
                    ("首页页脚", section.first_page_footer),
                ]
            )
        if d.settings.odd_and_even_pages_header_footer:
            containers.extend(
                [
                    ("偶数页页眉", section.even_page_header),
                    ("偶数页页脚", section.even_page_footer),
                ]
            )
        for label, container in containers:
            part_id = id(container.part)
            if part_id in seen_header_footer_parts:
                continue
            seen_header_footer_parts.add(part_id)
            container_parts = _docx_container_parts(
                container, image_collector, doc.tables
            )
            if container_parts:
                parts.append(f"[{label}]\n" + "\n".join(container_parts))

    parts.extend(_docx_container_parts(d, image_collector, doc.tables))
    doc.text = "\n\n".join(parts)
    doc.image_payloads = image_collector.payloads
    doc.has_images = bool(doc.image_payloads)
    doc.image_count = len(doc.image_payloads)
    if doc.has_images:
        doc.warnings.append(
            f"DOCX 含 {doc.image_count} 个图片位置；图片文字仅在启用多模态 OCR 时提取"
        )
    doc.page_count = 1
    return doc


def apply_docx_image_ocr(text: str, recognized_images: dict[str, str]) -> str:
    for anchor_id, image_text in recognized_images.items():
        marker = f"[[DOCX_IMAGE:{anchor_id}]]"
        replacement = f"[图片 OCR: {image_text.strip()}]" if image_text.strip() else ""
        text = text.replace(marker, replacement)
    return re.sub(r"\[\[DOCX_IMAGE:[^\]]+\]\]", " ", text).strip()


def parse_text(file_path: str, source_type: str = "txt") -> "ParsedDocument":
    doc = ParsedDocument(source_type=source_type)
    with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
        doc.text = f.read().strip()
    doc.page_count = 1
    return doc


def parse_document(file_path: str, file_name: str) -> "ParsedDocument":
    """按扩展名分发解析器。"""
    ext = os.path.splitext(file_name)[1].lower()
    if ext == ".pdf":
        return parse_pdf(file_path)
    if ext == ".md":
        return parse_text(file_path, source_type="md")
    if ext in (".docx",):
        return parse_docx(file_path)
    if ext in (".txt", ".md", ".text"):
        return parse_text(file_path)
    raise ValueError(f"不支持的文件类型：{ext}（当前支持 PDF / DOCX / TXT / MD）")


def _png_bytes(image) -> bytes:
    with io.BytesIO() as output:
        image.save(output, format="PNG")
        return output.getvalue()


def _render_pixels_exceed_limit(width: float, height: float) -> bool:
    if width <= 0 or height <= 0:
        return True
    scale = PDF_RENDER_DPI / 72
    return math.ceil(width * scale) * math.ceil(height * scale) > MAX_PDF_RENDER_PIXELS


def _pdf_pages_within_render_limit(
    file_path: str, selected_pages: list[int] | None
) -> bool:
    try:
        import pdfplumber

        with pdfplumber.open(file_path) as pdf:
            if len(pdf.pages) > MAX_PDF_PAGES:
                logger.warning("[doc-parse] PDF 页数超过渲染上限，跳过 OCR 渲染")
                return False
            page_numbers = selected_pages or list(range(1, len(pdf.pages) + 1))
            for page_number in page_numbers:
                if page_number < 1 or page_number > len(pdf.pages):
                    logger.warning("[doc-parse] OCR 请求的 PDF 页码无效: %s", page_number)
                    return False
                page = pdf.pages[page_number - 1]
                if _render_pixels_exceed_limit(page.width, page.height):
                    logger.warning(
                        "[doc-parse] PDF 第 %s 页渲染像素超过上限，跳过 OCR 渲染",
                        page_number,
                    )
                    return False
    except Exception as exc:
        logger.warning("[doc-parse] 无法确认 PDF 页面渲染尺寸，跳过 OCR 渲染: %s", exc)
        return False
    return True


def _render_pdf_pages(file_path: str, page_numbers: list[int] | None = None) -> list[bytes]:
    """
    把指定 PDF 页面渲染为 PNG 字节。优先 PyMuPDF(fitz)，其次 pdf2image。
    page_numbers 使用从 1 开始的页码；未指定时渲染全部页面。
    """
    selected_pages = sorted(set(page_numbers)) if page_numbers is not None else None
    if selected_pages == []:
        return []
    if not _pdf_pages_within_render_limit(file_path, selected_pages):
        return []

    try:
        import fitz  # PyMuPDF
        with fitz.open(file_path) as pdf:
            indexes = (
                list(range(len(pdf)))
                if selected_pages is None
                else [page - 1 for page in selected_pages]
            )
            rendered = []
            for index in indexes:
                page = pdf[index]
                if _render_pixels_exceed_limit(page.rect.width, page.rect.height):
                    logger.warning(
                        "[doc-parse] PDF 第 %s 页渲染像素超过上限，跳过 OCR 渲染",
                        index + 1,
                    )
                    return []
                rendered.append(
                    page.get_pixmap(dpi=PDF_RENDER_DPI).tobytes("png")
                )
            return rendered
    except ImportError:
        pass
    except Exception as exc:
        logger.warning("[doc-parse] PyMuPDF 渲染失败，尝试 pdf2image: %s", exc)

    try:
        from pdf2image import convert_from_path
    except ImportError:
        logger.warning("[doc-parse] 未安装 PyMuPDF/fitz 或 pdf2image，无法渲染 PDF 页面做 VLM OCR")
        return []

    try:
        if selected_pages is None:
            images = convert_from_path(file_path, dpi=PDF_RENDER_DPI)
        else:
            images = []
            for page_number in selected_pages:
                page_images = convert_from_path(
                    file_path,
                    dpi=PDF_RENDER_DPI,
                    first_page=page_number,
                    last_page=page_number,
                )
                if page_images:
                    images.append(page_images[0])
        encoded = []
        for image in images:
            try:
                encoded.append(_png_bytes(image))
            finally:
                image.close()
        return encoded
    except Exception as exc:
        logger.warning("[doc-parse] pdf2image 渲染失败: %s", exc)
        return []


async def ocr_pdf_with_vlm(
    file_path: str,
    vision_model: str | None = None,
    page_numbers: list[int] | None = None,
) -> dict[int, str] | None:
    """
    扫描件兜底：将指定页面渲染为图片并调用多模态模型识别。
    需环境安装 PyMuPDF/pdf2image 且配置 AI_VISION_MODEL；任一缺失则降级返回 None。
    """
    if not vision_model:
        return None
    selected_pages = sorted(set(page_numbers)) if page_numbers is not None else None
    images = _render_pdf_pages(file_path, selected_pages)
    if not images:
        return None

    selected_pages = selected_pages or list(range(1, len(images) + 1))
    if len(images) != len(selected_pages):
        logger.warning("[doc-parse] OCR 页面渲染数量与请求数量不匹配")
        return None

    from app.infrastructure.ai.service import AIService
    texts = {}
    for page_number, img_bytes in zip(selected_pages, images):
        try:
            txt = (await AIService.ocr_image(img_bytes, vision_model)).strip()
            if not txt:
                logger.warning("[doc-parse] VLM OCR 第 %s 页未识别到文字", page_number)
                return None
            texts[page_number] = txt
        except Exception as e:
            logger.warning(f"[doc-parse] VLM OCR 第 {page_number} 页失败: {e}")
            return None
    return texts or None


async def ocr_docx_images_with_vlm(
    image_payloads: list[DocxImagePayload], vision_model: str | None = None
) -> dict[str, str] | None:
    """识别 DOCX 内嵌图片并按图片锚点返回文字。"""
    if not vision_model or not image_payloads:
        return None

    try:
        from PIL import Image
    except ImportError:
        logger.warning("[doc-parse] 未安装 Pillow，无法 OCR DOCX 内嵌图片")
        return None

    from app.infrastructure.ai.service import AIService

    results = {}
    recognized_by_digest = {}
    for index, payload in enumerate(image_payloads, start=1):
        image_digest = hashlib.sha256(payload.image_bytes).digest()
        if image_digest in recognized_by_digest:
            results[payload.anchor_id] = recognized_by_digest[image_digest]
            continue

        try:
            with Image.open(io.BytesIO(payload.image_bytes)) as image:
                if image.width * image.height > MAX_DOCX_IMAGE_PIXELS:
                    logger.warning("[doc-parse] DOCX 内嵌图片 %s 尺寸过大，跳过 OCR", index)
                    continue
                rgb_image = image.convert("RGB")
                try:
                    png_bytes = _png_bytes(rgb_image)
                finally:
                    rgb_image.close()
            text = (await AIService.ocr_image(png_bytes, vision_model)).strip()
            if text:
                recognized_by_digest[image_digest] = text
                results[payload.anchor_id] = text
            else:
                logger.info("[doc-parse] DOCX 内嵌图片 %s 未识别到文字", index)
        except Exception as exc:
            logger.warning("[doc-parse] DOCX 内嵌图片 %s OCR 失败: %s", index, exc)

    return results or None


class ParsedDocument:
    """解析结果载体。"""

    def __init__(self, source_type: str = "unknown"):
        self.text = ""
        self.tables = []          # [{"page": int, "markdown": str}]
        self.sections = []        # [{"title": str, "level": int, "page": int}]
        self.page_texts = []      # PDF 原生文本和表格内容，按页保存供 OCR 补回原位置
        self.page_count = 0
        self.has_images = False
        self.image_count = 0
        self.image_payloads = []
        self.is_scanned = False
        self.scanned_pages = []
        self.warnings = []
        self.source_type = source_type

    def to_dict(self) -> dict:
        return {
            "text": self.text,
            "tables": self.tables,
            "sections": self.sections,
            "page_count": self.page_count,
            "has_images": self.has_images,
            "image_count": self.image_count,
            "is_scanned": self.is_scanned,
            "scanned_pages": self.scanned_pages,
            "warnings": self.warnings,
            "source_type": self.source_type,
        }
