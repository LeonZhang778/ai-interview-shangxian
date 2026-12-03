"""面试后端可复现基准门禁。

默认运行 deterministic smoke benchmark：
- 四种简历格式的文本抽取覆盖率；
- LangGraph 四节点编排耗时；
- 报告服务的 mock provider 端到端服务耗时；
- 可选的 Redis Checkpoint 中断恢复率。

本脚本刻意不把 mock provider 的耗时冒充真实 LLM P95。
真实模型、PostgreSQL、Celery 和 HTTP API 指标需要在对应环境单独跑压测。
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DEFAULT_THRESHOLDS_PATH = ROOT / "evaluation" / "benchmark_thresholds.json"
RESUME_TEXT = (
    "Zhang San\n"
    "Target Position: Python Backend Engineer\n"
    "Skills: Python FastAPI PostgreSQL Redis Celery\n"
    "Project Experience: AI-Interview interview workflow and report generation\n"
    "Education: Computer Science\n"
)
TEXT_ANCHORS = ("zhang san", "python", "fastapi", "postgresql", "redis")


def percentile(values: list[float], percentile_value: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(
        len(ordered) - 1,
        max(0, int(len(ordered) * percentile_value / 100) - 1),
    )
    return ordered[index]


def timing_summary(values: list[float]) -> dict:
    return {
        "rounds": len(values),
        "p50_ms": round(percentile(values, 50), 3),
        "p95_ms": round(percentile(values, 95), 3),
        "p99_ms": round(percentile(values, 99), 3),
        "mean_ms": round(statistics.mean(values), 3) if values else 0.0,
    }


def _pdf_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def write_text_pdf(path: Path, text: str) -> None:
    """写入一个无第三方生成器依赖的单页文本 PDF fixture。"""
    lines = text.splitlines()
    stream = ["BT", "/F1 12 Tf", "72 720 Td"]
    for index, line in enumerate(lines):
        if index:
            stream.append("0 -18 Td")
        stream.append(f"({_pdf_escape(line)}) Tj")
    stream.append("ET")
    stream_text = "\n".join(stream) + "\n"
    stream_bytes = stream_text.encode("latin-1")
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            "/CropBox [0 0 612 792] "
            "/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>"
        ),
        f"<< /Length {len(stream_bytes)} >>\nstream\n{stream_text}endstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    chunks = [b"%PDF-1.4\n"]
    offsets = [0]
    for number, obj in enumerate(objects, start=1):
        offsets.append(sum(len(chunk) for chunk in chunks))
        chunks.append(f"{number} 0 obj\n{obj}\nendobj\n".encode("latin-1"))
    xref_offset = sum(len(chunk) for chunk in chunks)
    chunks.append(f"xref\n0 {len(objects) + 1}\n".encode("latin-1"))
    chunks.append(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        chunks.append(f"{offset:010d} 00000 n \n".encode("latin-1"))
    chunks.append(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF\n"
        ).encode("latin-1")
    )
    path.write_bytes(b"".join(chunks))


def benchmark_document_formats() -> dict:
    from docx import Document

    from app.services.client.document_parser import parse_document

    with tempfile.TemporaryDirectory(prefix="ai_interview_benchmark_") as raw_dir:
        directory = Path(raw_dir)
        files = {
            ".txt": directory / "resume.txt",
            ".md": directory / "resume.md",
            ".docx": directory / "resume.docx",
            ".pdf": directory / "resume.pdf",
        }
        files[".txt"].write_text(RESUME_TEXT, encoding="utf-8")
        files[".md"].write_text(f"# Resume\n\n{RESUME_TEXT}", encoding="utf-8")
        document = Document()
        for line in RESUME_TEXT.splitlines():
            document.add_paragraph(line)
        document.save(files[".docx"])
        write_text_pdf(files[".pdf"], RESUME_TEXT)

        rows = []
        for extension, path in files.items():
            started = time.perf_counter()
            parsed = parse_document(str(path), path.name)
            elapsed_ms = (time.perf_counter() - started) * 1000
            normalized = parsed.text.casefold()
            hits = sum(anchor in normalized for anchor in TEXT_ANCHORS)
            rows.append(
                {
                    "format": extension.lstrip("."),
                    "source_type": parsed.source_type,
                    "text_chars": len(parsed.text),
                    "anchor_coverage": round(hits / len(TEXT_ANCHORS), 3),
                    "elapsed_ms": round(elapsed_ms, 3),
                    "warnings": parsed.warnings,
                }
            )

    return {
        "format_support_rate": round(
            sum(bool(row["text_chars"]) for row in rows) / len(rows), 3
        ),
        "text_anchor_coverage": round(
            statistics.mean(row["anchor_coverage"] for row in rows), 3
        ),
        "formats": rows,
        "scope": "text extraction coverage only; not LLM structured-field accuracy",
    }


def _base_graph_state() -> dict:
    return {
        "interview_id": 1,
        "user_id": 1,
        "answer": "Redis can be used as cache and distributed lock.",
        "current_question": "What is Redis used for?",
        "parsed_resume": {"skills": ["Python", "Redis"]},
        "chat_history": [],
        "history_summary": None,
        "questions": [{"question": "What is Redis used for?"}],
        "current_index": 0,
        "target_position": "Python Backend Engineer",
        "resume_id": None,
        "experience_id": None,
        "evaluation": {},
        "score": 0.0,
        "feedback": "",
        "skip_type": None,
        "next_question": None,
        "is_finished": False,
        "overall_score": 0.0,
        "error": None,
        "result": {},
    }


async def benchmark_graph_orchestration(rounds: int) -> dict:
    from langgraph.checkpoint.memory import InMemorySaver

    import app.graphs.interview_graph as graph_module

    original = (
        graph_module.load_context_node,
        graph_module.evaluate_node,
        graph_module.determine_next_step_node,
        graph_module.persist_interview_turn_node,
    )

    async def fake_load(state, runtime=None):
        return {
            "current_question": state["current_question"],
            "questions": state["questions"],
            "current_index": 0,
            "parsed_resume": state["parsed_resume"],
            "chat_history": [],
            "target_position": state["target_position"],
        }

    async def fake_evaluate(state, runtime=None):
        return {
            "score": 8.0,
            "feedback": "deterministic benchmark",
            "evaluation": {"score": 8.0},
        }

    async def fake_determine_next_step(state, runtime=None):
        return {"is_finished": True, "next_question": None, "overall_score": 8.0}

    async def fake_persist_interview_turn(state, runtime=None):
        return {
            "result": {
                "score": state["score"],
                "feedback": state["feedback"],
                "question_index": 0,
                "is_finished": True,
                "overall_score": 8.0,
            }
        }

    graph_module.load_context_node = fake_load
    graph_module.evaluate_node = fake_evaluate
    graph_module.determine_next_step_node = fake_determine_next_step
    graph_module.persist_interview_turn_node = fake_persist_interview_turn
    try:
        graph = graph_module.build_interview_graph(checkpointer=InMemorySaver())
        timings = []
        for index in range(rounds):
            started = time.perf_counter()
            result = await graph.ainvoke(
                _base_graph_state(),
                context={"db": object(), "chunk_queue": None},
                config={"configurable": {"thread_id": f"benchmark-{index}"}},
            )
            elapsed_ms = (time.perf_counter() - started) * 1000
            if result.get("result", {}).get("is_finished") is not True:
                raise RuntimeError("LangGraph benchmark did not reach terminal state")
            timings.append(elapsed_ms)
    finally:
        (
            graph_module.load_context_node,
            graph_module.evaluate_node,
            graph_module.determine_next_step_node,
            graph_module.persist_interview_turn_node,
        ) = original

    return {
        **timing_summary(timings),
        "nodes": [
            "load_context",
            "evaluate",
            "determine_next_step",
            "persist_interview_turn",
        ],
        "scope": "LangGraph orchestration with deterministic node stubs",
    }


class _Rows:
    def __init__(self, rows):
        self.rows = list(rows)

    def scalars(self):
        return self

    def all(self):
        return list(self.rows)


class _BenchmarkDb:
    def __init__(self, interview, messages):
        self.interview = interview
        self.messages = messages
        self.commits = 0

    async def get(self, model, item_id):
        return self.interview

    async def execute(self, statement):
        return _Rows(self.messages)

    async def commit(self):
        self.commits += 1


def _build_benchmark_interview():
    from app.models.interview import Interview
    from app.models.interview_message import InterviewMessage

    questions = [{"question": f"Question {index}"} for index in range(7)]
    interview = Interview(
        id=1,
        user_id=1,
        target_position="Python Backend Engineer",
        status="completed",
        report_status="pending",
        report=None,
        questions_data=questions,
    )
    messages = [
        InterviewMessage(
            interview_id=1,
            role="candidate",
            content=f"Answer {index}",
            question_index=index,
            score=8.0,
            feedback="deterministic feedback",
        )
        for index in range(7)
    ]
    return interview, _BenchmarkDb(interview, messages)


async def benchmark_mock_report(rounds: int) -> dict:
    from app.services.client.ai_service import AIService
    from app.services.client.interview_report_service import InterviewReportService

    original_generate = AIService.generate_report
    original_side_effects = InterviewReportService._run_post_report_side_effects

    async def fake_generate_report(*args, **kwargs):
        return {
            "summary": "deterministic benchmark",
            "strengths": ["Python"],
            "weaknesses": ["Testing"],
            "suggestions": ["Add more tests"],
        }

    async def no_side_effects(*args, **kwargs):
        return None

    AIService.generate_report = staticmethod(fake_generate_report)
    InterviewReportService._run_post_report_side_effects = staticmethod(no_side_effects)
    try:
        timings = []
        for _ in range(rounds):
            interview, db = _build_benchmark_interview()
            started = time.perf_counter()
            result = await InterviewReportService.generate_for_interview(db, interview.id)
            elapsed_ms = (time.perf_counter() - started) * 1000
            if result.get("status") != "generated":
                raise RuntimeError("mock report benchmark did not generate a report")
            timings.append(elapsed_ms)
    finally:
        AIService.generate_report = original_generate
        InterviewReportService._run_post_report_side_effects = original_side_effects

    return {
        **timing_summary(timings),
        "questions": 7,
        "scope": "report service with deterministic mock provider; excludes LLM network latency",
    }


async def benchmark_checkpoint(rounds: int) -> dict:
    redis_url = os.getenv("REDIS_CHECKPOINT_TEST_URL")
    if not redis_url:
        return {"status": "skipped", "reason": "REDIS_CHECKPOINT_TEST_URL is not configured"}

    try:
        from langgraph.checkpoint.base import empty_checkpoint
        from langgraph.checkpoint.redis.aio import AsyncRedisSaver
    except ImportError as exc:
        return {"status": "skipped", "reason": str(exc)}

    prefix = f"benchmark_ai_interview_{os.getpid()}_{int(time.time())}"
    recovered = 0
    try:
        saver = AsyncRedisSaver(
            redis_url=redis_url,
            ttl={"default_ttl": 5, "refresh_on_read": True},
            checkpoint_prefix=prefix,
            checkpoint_write_prefix=f"{prefix}_write",
        )
        async with saver:
            await saver._redis.ft(saver.checkpoints_index.name).info()
            for index in range(rounds):
                thread_id = f"benchmark-recovery-{index}"
                config = {"configurable": {"thread_id": thread_id, "checkpoint_ns": ""}}
                checkpoint = empty_checkpoint()
                checkpoint["channel_values"] = {"step": index}
                checkpoint["channel_versions"] = {"step": 1}
                metadata = {
                    "source": "input",
                    "step": index,
                    "parents": {},
                    "run_id": f"benchmark-{index}",
                    "counters_since_delta_snapshot": {},
                }
                await saver.aput(config, checkpoint, metadata, {"step": 1})
                loaded = await saver.aget(config)
                if loaded and loaded.get("channel_values", {}).get("step") == index:
                    recovered += 1
                await saver.adelete_thread(thread_id)
        return {
            "status": "passed",
            "rounds": rounds,
            "recovered": recovered,
            "recovery_rate": round(recovered / rounds, 3) if rounds else 0.0,
        }
    except Exception as exc:
        error = str(exc)
        if "FT.INFO" in error or "unknown command" in error.lower():
            return {
                "status": "skipped",
                "reason": "Redis Stack/RediSearch is required for LangGraph Redis Checkpoint",
                "error": error,
                "rounds": rounds,
                "recovered": recovered,
            }
        return {"status": "failed", "error": error, "rounds": rounds, "recovered": recovered}


def load_thresholds(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


async def run(args) -> tuple[dict, list[str]]:
    thresholds = load_thresholds(args.thresholds)
    documents = benchmark_document_formats()
    graph = await benchmark_graph_orchestration(args.rounds)
    report = await benchmark_mock_report(args.rounds)
    checkpoint = (
        {"status": "skipped", "reason": "disabled by flag"}
        if args.skip_checkpoint
        else await benchmark_checkpoint(args.checkpoint_rounds)
    )
    result = {
        "benchmark": "ai-interview-backend",
        "mode": "deterministic-smoke",
        "thresholds": thresholds,
        "documents": documents,
        "graph_orchestration": graph,
        "mock_report": report,
        "checkpoint": checkpoint,
    }

    failures = []
    if documents["format_support_rate"] < thresholds["min_format_support_rate"]:
        failures.append("format_support_rate below threshold")
    if documents["text_anchor_coverage"] < thresholds["min_text_anchor_coverage"]:
        failures.append("text_anchor_coverage below threshold")
    if graph["p95_ms"] > thresholds["max_graph_orchestration_p95_ms"]:
        failures.append("graph orchestration p95 above threshold")
    if report["p95_ms"] > thresholds["max_mock_report_p95_ms"]:
        failures.append("mock report p95 above threshold")

    if checkpoint["status"] == "failed":
        failures.append("checkpoint benchmark failed")
    if args.strict_redis and (
        checkpoint["status"] != "passed"
        or checkpoint.get("recovery_rate", 0.0)
        < thresholds["min_checkpoint_recovery_rate"]
    ):
        failures.append("checkpoint recovery rate below threshold")
    return result, failures


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rounds", type=int, default=12)
    parser.add_argument("--checkpoint-rounds", type=int, default=20)
    parser.add_argument("--thresholds", type=Path, default=DEFAULT_THRESHOLDS_PATH)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--skip-checkpoint", action="store_true")
    parser.add_argument("--strict-redis", action="store_true")
    args = parser.parse_args()

    result, failures = asyncio.run(run(args))
    payload = json.dumps(result, ensure_ascii=False, indent=2)
    print(payload)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload + "\n", encoding="utf-8")
    if failures:
        print("Benchmark gate failed: " + "; ".join(failures))
        return 1
    print("Benchmark gate passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
