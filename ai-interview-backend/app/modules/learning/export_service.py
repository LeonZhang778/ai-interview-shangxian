import io
import zipfile
from urllib.parse import quote

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.learning.repository import learning_export_repository
from app.modules.report.document_export import document_export_service


def _note_markdown(note) -> str:
    updated_at = note.updated_at.strftime("%Y-%m-%d %H:%M") if note.updated_at else "N/A"
    parts = [f"# {note.title}", ""]
    if note.tags:
        parts.extend([f"> 标签: {note.tags}", ""])
    parts.extend([f"> 更新时间: {updated_at}", "", "---", "", note.content or ""])
    return "\n".join(parts)


def _archive_name(value: str, fallback: str) -> str:
    return "".join(c for c in (value or "") if c not in '\\/:*?"<>|' and ord(c) >= 32 and ord(c) != 127).strip() or fallback


def content_disposition(filename: str) -> str:
    ascii_name = "".join(c if ord(c) < 128 else "_" for c in filename).replace("\"", "'") or "download"
    return f'attachment; filename="{ascii_name}"; filename*=UTF-8\'\'{quote(filename)}'


class LearningExportService:
    async def single_markdown(self, db: AsyncSession, note_id: int, user_id: int):
        note = await learning_export_repository.get_note_for_user(db, note_id, user_id)
        if note is None:
            return None
        filename = f"{_archive_name(note.title, f'note_{note_id}')}.md"
        return filename, _note_markdown(note).encode("utf-8")

    async def single_docx(self, db: AsyncSession, note_id: int, user_id: int):
        row = await learning_export_repository.get_note_with_notebook(db, note_id, user_id)
        if row is None:
            return None
        note, notebook_name = row
        filename = f"{_archive_name(note.title, f'note_{note_id}')}.docx"
        return filename, document_export_service.build_note_docx(note, notebook_name)

    async def _notebook_ids(self, db: AsyncSession, notebook_id: int, user_id: int):
        root = await learning_export_repository.get_owned_notebook(db, notebook_id, user_id)
        if root is None:
            return None, []
        ids, pending = [notebook_id], [notebook_id]
        visited = {notebook_id}
        while pending:
            children = [item for item in await learning_export_repository.list_child_ids(db, pending, user_id) if item not in visited]
            visited.update(children)
            ids.extend(children)
            pending = children
        return root, ids

    async def _zip(self, db: AsyncSession, user_id: int, notebook_ids: list[int] | None, *, docx: bool):
        rows = await learning_export_repository.list_export_rows(db, user_id, notebook_ids)
        if not rows:
            return None, ("该笔记本下没有可导出的笔记" if notebook_ids is not None else "没有可导出的笔记")
        if docx:
            return document_export_service.build_notes_docx_zip(rows), None
        buffer = io.BytesIO()
        used: set[str] = set()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            for note, notebook_name in rows:
                folder = _archive_name(notebook_name or "未分类", "未分类")
                title = _archive_name(note.title, f"note_{note.id}")
                name = f"{folder}/{title}.md"
                suffix = 1
                while name in used:
                    name = f"{folder}/{title}_{suffix}.md"
                    suffix += 1
                used.add(name)
                archive.writestr(name, _note_markdown(note))
        return buffer.getvalue(), None

    async def notebook_zip(self, db: AsyncSession, notebook_id: int, user_id: int, *, docx: bool = False):
        root, ids = await self._notebook_ids(db, notebook_id, user_id)
        if root is None:
            return None, None, "not_found"
        content, error = await self._zip(db, user_id, ids, docx=docx)
        if error:
            return root.name, None, error
        suffix = "_docx" if docx else ""
        return f"{_archive_name(root.name, f'notebook_{notebook_id}')}{suffix}.zip", content, None

    async def all_zip(self, db: AsyncSession, user_id: int, *, docx: bool = False):
        content, error = await self._zip(db, user_id, None, docx=docx)
        if error:
            return None, error
        return ("all_notes_docx.zip" if docx else "all_notes.zip"), content


learning_export_service = LearningExportService()
