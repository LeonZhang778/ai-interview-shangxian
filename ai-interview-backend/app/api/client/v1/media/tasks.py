"""
媒体任务 API：创建转换任务、查询、取消、重试、下载

复用 get_current_user、ApiResponse、APIException 和 setting_service。
"""

import logging
import math
import re
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Query, Body
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.database.session import get_db
from app.api.client.deps import get_current_user
from app.workers.celery_app import celery_app
from app.models.user import User
from app.schemas.response import ApiResponse
from app.shared.exceptions.http import APIException, NotFoundError
from app.infrastructure.database.settings import get_setting_bool
from app.modules.media import (
    MediaFileRepository,
    MediaTaskRepository,
    MediaEventRepository,
    format_config,
)
from app.modules.media.observability import log_media_event, log_media_metric
from app.modules.media.task_service import media_task_service

logger = logging.getLogger(__name__)

router = APIRouter()


_NUMBER_FIELDS = ("frame_rate", "sample_rate", "channels", "start_time", "duration")
_BITRATE_RE = re.compile(r"^[1-9][0-9]{0,5}(k|M)$", re.IGNORECASE)
_RESOLUTION_RE = re.compile(r"^[1-9][0-9]{1,4}x[1-9][0-9]{1,4}$")
_SAFE_COLOR_RE = re.compile(r"^(#[0-9A-Fa-f]{3}|#[0-9A-Fa-f]{6}|[A-Za-z][A-Za-z0-9_]*)$")


def _validate_options(data: dict, target_format: str) -> None:
    video_codec = data.get("video_codec") or ""
    audio_codec = data.get("audio_codec") or ""
    if video_codec and not format_config.is_valid_codec(target_format, video_codec, "video"):
        raise APIException(code=10401, message=f"目标格式不支持视频编码器: {video_codec}", status_code=400)
    if audio_codec and not format_config.is_valid_codec(target_format, audio_codec, "audio"):
        raise APIException(code=10401, message=f"目标格式不支持音频编码器: {audio_codec}", status_code=400)

    resolution = data.get("resolution") or ""
    if resolution and resolution not in format_config.RESOLUTION_PRESETS and not _RESOLUTION_RE.fullmatch(resolution):
        raise APIException(code=10401, message="分辨率格式无效", status_code=400)

    for field in _NUMBER_FIELDS:
        value = data.get(field, 0)
        if isinstance(value, bool):
            raise APIException(code=10401, message=f"参数 {field} 必须为数字", status_code=400)
        try:
            numeric = float(value or 0)
        except (TypeError, ValueError):
            raise APIException(code=10401, message=f"参数 {field} 必须为数字", status_code=400)
        if not math.isfinite(numeric) or numeric < 0:
            raise APIException(code=10401, message=f"参数 {field} 必须为非负有限数字", status_code=400)

    if float(data.get("frame_rate", 0) or 0) > 240:
        raise APIException(code=10401, message="帧率不能超过 240", status_code=400)
    if int(float(data.get("channels", 0) or 0)) > 32:
        raise APIException(code=10401, message="声道数不能超过 32", status_code=400)
    for field in ("video_bitrate", "audio_bitrate"):
        bitrate = data.get(field) or ""
        if bitrate and not _BITRATE_RE.fullmatch(str(bitrate)):
            raise APIException(code=10401, message=f"参数 {field} 格式无效", status_code=400)


def _coerce_int_option(data: dict, field: str, default: int = 0) -> int:
    value = data.get(field, default)
    if isinstance(value, bool):
        raise APIException(code=10401, message=f"参数 {field} 必须为整数", status_code=400)
    try:
        numeric = float(value if value is not None else default)
    except (TypeError, ValueError):
        raise APIException(code=10401, message=f"参数 {field} 必须为整数", status_code=400)
    if not math.isfinite(numeric) or numeric != int(numeric):
        raise APIException(code=10401, message=f"参数 {field} 必须为整数", status_code=400)
    return int(numeric)


def _validate_special_options(data: dict, tool_code: str) -> None:
    if tool_code == "merge":
        file_ids = data.get("file_ids")
        if not isinstance(file_ids, list) or len(file_ids) < 2 or len(file_ids) > 10:
            raise APIException(code=10401, message="视频合并至少需要 2 个、最多 10 个文件", status_code=400)
        if any(isinstance(file_id, bool) or not isinstance(file_id, int) or file_id <= 0 for file_id in file_ids):
            raise APIException(code=10401, message="文件 ID 无效", status_code=400)
    if tool_code == "gif":
        try:
            start = float(data.get("start_time", 0) or 0)
            duration = float(data.get("duration", 0) or 0)
            frame_rate = float(data.get("frame_rate", 0) or 0)
            width = float(data.get("width", 0) or 0)
        except (TypeError, ValueError):
            raise APIException(code=10401, message="GIF 时间参数必须为数字", status_code=400)
        if not math.isfinite(start) or not math.isfinite(duration) or not math.isfinite(frame_rate) or not math.isfinite(width):
            raise APIException(code=10401, message="GIF 时间参数必须为数字", status_code=400)
        if duration <= 0 or duration > 60:
            raise APIException(code=10401, message="GIF 时长必须大于 0 且不超过 60 秒", status_code=400)
        if start < 0:
            raise APIException(code=10401, message="GIF 开始时间不能为负数", status_code=400)
        if frame_rate and not 1 <= frame_rate <= 60:
            raise APIException(code=10401, message="GIF 帧率必须在 1 到 60 之间", status_code=400)
        if width and (width < 16 or width > 1920 or width != int(width)):
            raise APIException(code=10401, message="GIF 宽度必须在 16 到 1920 像素之间", status_code=400)
        if data.get("quality", "medium") not in format_config.GIF_QUALITY:
            raise APIException(code=10401, message="GIF 质量参数无效", status_code=400)
    if tool_code == "watermark":
        watermark_type = data.get("watermark_type", "image")
        if watermark_type not in {"image", "text"}:
            raise APIException(code=10401, message="水印类型无效，仅支持 image 或 text", status_code=400)
        if watermark_type == "image":
            watermark_file_id = data.get("watermark_file_id")
            if watermark_file_id is None:
                raise APIException(code=10401, message="缺少 watermark_file_id", status_code=400)
            if isinstance(watermark_file_id, bool) or not isinstance(watermark_file_id, int) or watermark_file_id <= 0:
                raise APIException(code=10401, message="水印文件 ID 无效", status_code=400)
        else:  # text
            watermark_text = data.get("watermark_text", "").strip()
            if not watermark_text:
                raise APIException(code=10401, message="文字水印内容不能为空", status_code=400)
            if len(watermark_text) > 100:
                raise APIException(code=10401, message="文字水印内容不能超过 100 个字符", status_code=400)
            watermark_font_size = data.get("watermark_font_size", 36)
            if not isinstance(watermark_font_size, int) or watermark_font_size < 8:
                raise APIException(code=10401, message="文字水印字号必须大于等于 8", status_code=400)
            watermark_font_color = data.get("watermark_font_color", "white")
            if not isinstance(watermark_font_color, str) or not _SAFE_COLOR_RE.fullmatch(watermark_font_color.strip()):
                raise APIException(code=10401, message="文字水印颜色格式无效", status_code=400)
        position = data.get("position", "bottom-right")
        if position not in {"top-left", "top-right", "bottom-left", "bottom-right", "center", "custom"}:
            raise APIException(code=10401, message="水印位置无效", status_code=400)
        if position == "custom":
            custom_x = _coerce_int_option(data, "custom_x")
            custom_y = _coerce_int_option(data, "custom_y")
            if custom_x < 0 or custom_y < 0:
                raise APIException(code=10401, message="水印自定义坐标不能为负数", status_code=400)
            if custom_x > 9999 or custom_y > 9999:
                raise APIException(code=10401, message="水印自定义坐标不能超过 9999 像素", status_code=400)
        try:
            opacity = float(data.get("opacity", 1) or 0)
            width = int(data.get("watermark_width", 0) or 0)
        except (TypeError, ValueError):
            raise APIException(code=10401, message="水印透明度和宽度参数无效", status_code=400)
        if not 0 < opacity <= 1:
            raise APIException(code=10401, message="水印透明度必须在 0 到 1 之间", status_code=400)
        if width and width < 16:
            raise APIException(code=10401, message="水印宽度必须为 0 或大于等于 16 像素", status_code=400)
    if tool_code == "redact":
        redact_type = data.get("redact_type", "blur")
        if redact_type not in {"blur", "pixelate", "solid"}:
            raise APIException(code=10401, message="遮挡类型无效，仅支持 blur、pixelate 或 solid", status_code=400)
        rx = _coerce_int_option(data, "region_x")
        ry = _coerce_int_option(data, "region_y")
        rw = _coerce_int_option(data, "region_width")
        rh = _coerce_int_option(data, "region_height")
        if rw <= 0 or rh <= 0:
            raise APIException(code=10401, message="遮挡区域宽度和高度必须大于 0", status_code=400)
        if rx < 0 or ry < 0:
            raise APIException(code=10401, message="遮挡区域坐标不能为负数", status_code=400)
        if rw > 9999 or rh > 9999:
            raise APIException(code=10401, message="遮挡区域尺寸不能超过 9999 像素", status_code=400)
        if redact_type == "solid":
            solid_color = data.get("solid_color", "black").strip()
            if not solid_color or len(solid_color) > 20:
                raise APIException(code=10401, message="遮挡颜色参数无效", status_code=400)


async def _create_special_task(data: dict, tool_code: str, current_user: User, db: AsyncSession):
    enabled = await get_setting_bool("media_tools_enabled", True)
    if not enabled:
        raise APIException(code=10400, message="媒体工具功能已关闭", status_code=403)
    _validate_special_options(data, tool_code)
    file_ids = data.get("file_ids") or [data.get("file_id")]
    if not isinstance(file_ids, list) or any(isinstance(file_id, bool) or not isinstance(file_id, int) or file_id <= 0 for file_id in file_ids):
        raise APIException(code=10401, message="文件 ID 无效", status_code=400)
    records = []
    for file_id in file_ids:
        record = await MediaFileRepository.get_by_id(db, file_id, current_user.id)
        if not record:
            raise NotFoundError(message="文件不存在")
        records.append(record)
    primary_file = records[0]
    if tool_code in {"gif", "watermark", "redact"} and primary_file.media_type != "video":
        raise APIException(code=10401, message="该工具仅支持视频文件", status_code=400)
    if tool_code == "merge" and any(record.media_type != "video" for record in records):
        raise APIException(code=10401, message="视频合并仅支持视频文件", status_code=400)
    if tool_code == "watermark":
        watermark_type = data.get("watermark_type", "image")
        if watermark_type == "image":
            watermark = await MediaFileRepository.get_by_id(db, data["watermark_file_id"], current_user.id)
            if not watermark or watermark.media_type != "image":
                raise APIException(code=10401, message="水印文件必须是图片", status_code=400)
            if watermark.size_bytes > 10 * 1024 * 1024:
                raise APIException(code=10402, message="水印文件不能超过 10MB", status_code=413)
            file_ids = [file_ids[0], watermark.id]
        else:
            # 文字水印，不需要额外文件
            file_ids = file_ids[:1]
    target_format = "gif" if tool_code == "gif" else data.get("target_format", "mp4").lower()
    if not format_config.is_valid_format(target_format):
        raise APIException(code=10401, message=f"不支持的目标格式: {target_format}", status_code=400)
    options = dict(data)
    options.update({"target_format": target_format, "tool_code": tool_code})
    # 保留 output_name 用于自定义输出文件名
    if "output_name" in data:
        output_name = str(data["output_name"]).strip()
        if output_name:
            # 去掉不安全字符
            safe_name = "".join(c for c in output_name if c.isalnum() or c in "._- ").strip()
            if safe_name:
                options["output_name"] = safe_name
    from app.modules.media.tasks import process_media_task
    result = await media_task_service.create_task(db, current_user.id, tool_code, file_ids, options, process_media_task)
    return ApiResponse.success(data={"task_id": result["task_id"], "tool_code": result["tool_code"], "status": result["status"], "progress": result["progress"]}, message="任务已创建", http_code=202)


@router.post("/tasks/gif", status_code=202)
async def create_gif_task(data: dict = Body(...), current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await _create_special_task(data, "gif", current_user, db)


@router.post("/tasks/merge", status_code=202)
async def create_merge_task(data: dict = Body(...), current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await _create_special_task(data, "merge", current_user, db)


@router.post("/tasks/watermark", status_code=202)
async def create_watermark_task(data: dict = Body(...), current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await _create_special_task(data, "watermark", current_user, db)


@router.post("/tasks/redact", status_code=202)
async def create_redact_task(data: dict = Body(...), current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await _create_special_task(data, "redact", current_user, db)


@router.post("/tasks/convert", status_code=202)
async def create_convert_task(
    data: dict = Body(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    创建媒体转换/压缩/截取/提取音频任务。

    请求体：
    {
        "file_id": 1,
        "target_format": "mp4",
        "tool_code": "convert",     # convert / compress / trim / extract_audio / audio_convert
        "video_codec": "",          # 可选
        "audio_codec": "",          # 可选
        "video_bitrate": "",        # 可选
        "audio_bitrate": "",        # 可选
        "resolution": "",           # 可选，如 "720p" 或 "1280x720"
        "frame_rate": 0,            # 可选
        "sample_rate": 0,           # 可选
        "channels": 0,              # 可选
        "start_time": 0,            # 可选，截取起始时间(秒)
        "duration": 0,              # 可选，截取时长(秒)
        "quality": "medium"         # 可选，压缩质量
    }
    """
    # 1. 功能开关检查
    enabled = await get_setting_bool("media_tools_enabled", True)
    if not enabled:
        raise APIException(code=10400, message="媒体工具功能已关闭", status_code=403)

    # 2. 参数校验
    file_id = data.get("file_id")
    target_format = data.get("target_format", "").lower()
    tool_code = data.get("tool_code", "convert")

    if not file_id:
        raise APIException(code=10401, message="缺少 file_id", status_code=400)
    if not target_format or not format_config.is_valid_format(target_format):
        raise APIException(code=10401, message=f"不支持的目标格式: {target_format}", status_code=400)
    if not format_config.is_valid_tool_code(tool_code):
        raise APIException(code=10401, message=f"不支持的工具代码: {tool_code}", status_code=400)
    _validate_options(data, target_format)

    # 3. 检查文件
    file_record = await MediaFileRepository.get_by_id(db, file_id, current_user.id)
    if not file_record:
        raise NotFoundError(message="文件不存在")

    # 4. 检查重复任务
    input_file_ids = [file_id]
    options = {
        "target_format": target_format,
        "tool_code": tool_code,
        "video_codec": data.get("video_codec", ""),
        "audio_codec": data.get("audio_codec", ""),
        "video_bitrate": data.get("video_bitrate", ""),
        "audio_bitrate": data.get("audio_bitrate", ""),
        "resolution": data.get("resolution", ""),
        "frame_rate": data.get("frame_rate", 0),
        "sample_rate": data.get("sample_rate", 0),
        "channels": data.get("channels", 0),
        "start_time": data.get("start_time", 0),
        "duration": data.get("duration", 0),
        "quality": data.get("quality", "medium"),
    }
    # 保留 output_name 用于自定义输出文件名
    output_name = data.get("output_name", "").strip()
    if output_name:
        safe_name = "".join(c for c in output_name if c.isalnum() or c in "._- ").strip()
        if safe_name:
            options["output_name"] = safe_name

    from app.modules.media.tasks import process_media_task
    result = await media_task_service.create_task(db, current_user.id, tool_code, input_file_ids, options, process_media_task, target_format=target_format, record_submit_failure=True)
    return ApiResponse.success(data=result, message="任务已创建", http_code=202)


@router.get("/tasks/{task_id}")
async def get_media_task(task_id: int, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return ApiResponse.success(data=await media_task_service.get_task(db, task_id, current_user.id))


@router.post("/tasks/{task_id}/cancel")
async def cancel_media_task(task_id: int, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    await media_task_service.cancel(db, task_id, current_user.id, celery_app)
    return ApiResponse.success(message="任务已取消")


@router.delete("/tasks/{task_id}")
async def delete_media_task(task_id: int, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    await media_task_service.delete(db, task_id, current_user.id)
    return ApiResponse.success(message="任务已删除")


@router.post("/tasks/delete-batch")
async def delete_media_tasks_batch(task_ids: list[int] = Body(..., embed=True), current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    count = await media_task_service.delete_batch(db, task_ids, current_user.id)
    return ApiResponse.success(data={"deleted_count": count}, message=f"已删除 {count} 个任务")


@router.post("/tasks/{task_id}/retry")
async def retry_media_task(task_id: int, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    from app.modules.media.tasks import process_media_task
    await media_task_service.retry(db, task_id, current_user.id, process_media_task)
    return ApiResponse.success(message="任务已重新提交")


@router.post("/tasks/retry-batch")
async def retry_media_tasks_batch(task_ids: list[int] = Body(..., embed=True), current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    from app.modules.media.tasks import process_media_task
    result = await media_task_service.retry_batch(db, task_ids, current_user.id, process_media_task)
    return ApiResponse.success(data=result, message=f"成功重试 {len(result['succeeded'])} 个任务，{len(result['failed'])} 个失败")


@router.get("/tasks/{task_id}/download")
async def download_media_task(task_id: int, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return ApiResponse.success(data=await media_task_service.download_info(db, task_id, current_user.id))


@router.get("/tasks")
async def list_media_tasks(page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=50), status: Optional[str] = Query(None), tool_code: Optional[str] = Query(None), current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    data = await media_task_service.list_tasks(db, current_user.id, page=page, size=size, status=status, tool_code=tool_code)
    return ApiResponse.success(data=data)

