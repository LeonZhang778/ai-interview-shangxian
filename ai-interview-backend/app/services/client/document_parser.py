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
import os
import re

logger = logging.getLogger(__name__)
MAX_DOCX_IMAGE_PIXELS = 20_000_000

# ---- 阈值常量（集中配置，便于调参）----
COLUMN_GAP_RATIO = 0.16        # 横向连续空白带宽度 > 页面宽度 16% 视为分栏分隔
LINE_TOL_RATIO = 0.6           # 行合并容差（相对字高）
HEADING_SIZE_RATIO = 1.22      # 字号 > 页面中位数 * 1.22 视为标题候选
HEADING_MAX_LEN = 30           # 标题最大字符数，超过则不当标题
SECTION_KEYWORDS = (
    "教育", "工作", "项目", "实习", "经历", "技能", "荣誉", "奖励", "证书",
    "自我", "评价", "社团", "校园", "研究", "竞赛", "语言", "兴趣", "求职",
    "意向", "获奖", "社会", "实践",
)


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
    if t.isupper() and 2 <= len(t) <= 18 and any(c.isalpha() for c in t):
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
    words = page.extract_words()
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
        parts = []
        for pi, page in enumerate(pdf.pages, start=1):
            page_has_images = bool(page.images)
            if page_has_images:
                doc.has_images = True
            page_text, headings = _extract_page_text(page)
            page_tables = _extract_page_tables(page)
            page_content = "\n".join([page_text, *page_tables]).strip()
            doc.page_texts.append(
                "\n".join(
                    [*(f"[表格 P{pi}]\n{table}" for table in page_tables), page_text]
                ).strip()
            )
            if page_has_images and len(page_content) < min_chars:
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


def parse_docx(file_path: str) -> "ParsedDocument":
    from docx import Document

    doc = ParsedDocument(source_type="docx")
    d = Document(file_path)
    doc.image_payloads = _extract_docx_images(d)
    doc.has_images = bool(doc.image_payloads)
    doc.image_count = len(doc.image_payloads)
    if doc.has_images:
        doc.warnings.append(
            f"DOCX 含 {doc.image_count} 张内嵌图片；图片文字仅在启用多模态 OCR 时提取"
        )
    parts = []
    for p in d.paragraphs:
        t = p.text.strip()
        if t:
            parts.append(t)
    doc.text = "\n".join(parts)

    for tbl in d.tables:
        rows = [[c.text.strip().replace("\n", " ") for c in r.cells] for r in tbl.rows]
        md = _table_to_markdown(rows)
        if md:
            doc.tables.append({"page": 0, "markdown": md})
            doc.text += f"\n[表格]\n{md}"
    doc.page_count = 1
    return doc


def _extract_docx_images(document) -> list[tuple[str, bytes]]:
    """Extract unique embedded raster images from the body, headers, and footers."""
    parts = [document.part]
    for section in document.sections:
        parts.extend(
            [
                section.header.part,
                section.first_page_header.part,
                section.even_page_header.part,
                section.footer.part,
                section.first_page_footer.part,
                section.even_page_footer.part,
            ]
        )

    images = []
    seen_parts = set()
    seen_images = set()
    while parts:
        part = parts.pop()
        if id(part) in seen_parts:
            continue
        seen_parts.add(id(part))
        for relationship in part.rels.values():
            if relationship.is_external:
                continue
            target = relationship.target_part
            if relationship.reltype.endswith("/image"):
                image_bytes = target.blob
                digest = hashlib.sha256(image_bytes).digest()
                if digest not in seen_images:
                    seen_images.add(digest)
                    images.append((target.content_type, image_bytes))
            elif hasattr(target, "rels"):
                parts.append(target)
    return images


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


def _render_pdf_pages(file_path: str, page_numbers: list[int] | None = None) -> list[bytes]:
    """
    把指定 PDF 页面渲染为 PNG 字节。优先 PyMuPDF(fitz)，其次 pdf2image。
    page_numbers 使用从 1 开始的页码；未指定时渲染全部页面。
    """
    selected_pages = sorted(set(page_numbers)) if page_numbers is not None else None
    if selected_pages == []:
        return []

    try:
        import fitz  # PyMuPDF
        with fitz.open(file_path) as pdf:
            indexes = range(len(pdf)) if selected_pages is None else (page - 1 for page in selected_pages)
            return [pdf[index].get_pixmap(dpi=150).tobytes("png") for index in indexes]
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
            images = convert_from_path(file_path, dpi=150)
        else:
            images = []
            for page_number in selected_pages:
                page_images = convert_from_path(
                    file_path,
                    dpi=150,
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

    from app.services.client.ai_service import AIService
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
    image_payloads: list[tuple[str, bytes]], vision_model: str | None = None
) -> str | None:
    """OCR unique embedded DOCX images and return only images with recognized text."""
    if not vision_model or not image_payloads:
        return None

    try:
        from PIL import Image
    except ImportError:
        logger.warning("[doc-parse] 未安装 Pillow，无法 OCR DOCX 内嵌图片")
        return None

    from app.services.client.ai_service import AIService

    results = []
    for index, (content_type, image_bytes) in enumerate(image_payloads, start=1):
        try:
            with Image.open(io.BytesIO(image_bytes)) as image:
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
                results.append(f"[DOCX 图片 OCR 补充 {index}，{content_type}]\n{text}")
            else:
                logger.info("[doc-parse] DOCX 内嵌图片 %s 未识别到文字", index)
        except Exception as exc:
            logger.warning("[doc-parse] DOCX 内嵌图片 %s OCR 失败: %s", index, exc)

    return "\n\n".join(results) if results else None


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
