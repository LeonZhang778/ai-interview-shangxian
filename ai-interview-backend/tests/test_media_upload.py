"""Exercise upload quota enforcement through the media service and file cleanup."""
import asyncio
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import UploadFile

from app.api.client.v1.media import files
from app.modules.media.repository import MediaFileRepository
from app.shared.exceptions.http import APIException


@pytest.mark.parametrize("overflow", [0, 1], ids=["exact-quota", "one-byte-over"])
def test_upload_quota_boundary(monkeypatch, tmp_path, overflow):
    payload = b"ID3" + bytes(32)
    db = object()
    upload = UploadFile(file=BytesIO(payload), filename="sample.mp3")
    usage = AsyncMock(return_value=1024 * 1024 - len(payload) + overflow)
    probe = AsyncMock(return_value=SimpleNamespace(duration_seconds=1, probe_summary={}))
    create = AsyncMock(return_value=SimpleNamespace(
        id=1, original_name=upload.filename, media_type="audio", source_format="mp3",
        size_bytes=len(payload), duration_ms=1000, created_at=None,
    ))
    monkeypatch.setattr(files.settings, "MEDIA_UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(files, "get_setting_bool", AsyncMock(return_value=True))
    monkeypatch.setattr(files, "get_setting", AsyncMock(return_value="1"))
    monkeypatch.setattr(files, "check_media_upload_rate_limit", AsyncMock())
    monkeypatch.setattr(MediaFileRepository, "sum_user_usage", usage)
    monkeypatch.setattr(files.ffprobe_service, "probe", probe)
    monkeypatch.setattr(files.media_file_service, "create_upload", create)

    request = files.upload_media_file(file=upload, current_user=SimpleNamespace(id=7), db=db)
    if overflow:
        with pytest.raises(APIException) as error:
            asyncio.run(request)
        assert (error.value.status_code, error.value.code) == (400, 10402)
        assert not list((tmp_path / "7").iterdir())
        probe.assert_not_awaited()
        create.assert_not_awaited()
    else:
        assert asyncio.run(request).status_code == 201
        probe.assert_awaited_once()
        create.assert_awaited_once()
        assert next((tmp_path / "7").iterdir()).read_bytes() == payload
    usage.assert_awaited_once_with(db, 7)
