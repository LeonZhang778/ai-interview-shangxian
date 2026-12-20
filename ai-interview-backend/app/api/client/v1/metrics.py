"""Prometheus 格式指标导出端点。"""

from fastapi import APIRouter
from fastapi.responses import PlainTextResponse

from app.modules.interview.metrics import interview_metrics

router = APIRouter()


@router.get("/metrics", response_class=PlainTextResponse)
async def prometheus_metrics() -> PlainTextResponse:
    """返回当前 API/Worker 进程内的计数器快照。"""
    snapshot = interview_metrics.snapshot()
    lines: list[str] = []
    for name, value in snapshot.get("counters", {}).items():
        prom_name = name.replace(":", "_").replace("-", "_")
        lines.extend(
            (
                f"# HELP {prom_name} Metric exported from AI Interview System",
                f"# TYPE {prom_name} counter",
                f"{prom_name} {value}",
            )
        )
    lines.extend(
        (
            "# HELP ai_interview_system_info AI Interview System Info",
            "# TYPE ai_interview_system_info gauge",
            "ai_interview_system_info 1",
            "",
        )
    )
    return PlainTextResponse(
        "\n".join(lines),
        media_type="text/plain; version=0.0.4",
    )


@router.get("/health")
async def health_check() -> dict[str, str]:
    """指标端点健康检查。"""
    return {"status": "healthy", "service": "ai-interview-metrics"}
