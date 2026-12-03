#!/usr/bin/env python
"""数据集回放评测（主规范 §5.3 / §6.1 / §7.3 的确定性部分）。

直调生产代码、stub 模型层，对 evaluation/datasets 的合成样本做「期望 vs 实际」比对：
- fallback：AIService._chat 主备切换 + evaluate_answer_with_fallback 三级容错（Level 2/3）
- sse：interview_graph_stream 终态保证（chunk/done/error 顺序与结构）

用法（在 ai-interview-backend/ 下执行）：
    .venv/Scripts/python.exe scripts/dataset_replay.py            # 仅回放
    .venv/Scripts/python.exe scripts/dataset_replay.py --report   # 另存 reports/eval-replay-<UTC>.{json,md}

不覆盖（见报告 limits）：恢复率（需与部署同类型 Redis Checkpoint）、幂等并发（需测试 PG）、
generate_question/report 降级语义（接口层回放未建）、负载/P95/QPS（压测工具未装）。
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DATASETS = ROOT / "evaluation" / "datasets"
REPORTS = DATASETS / "reports"

LIMITS = [
    "恢复率未测：主规范 §5.3 要求与目标部署同类型 Redis Checkpoint，本机 Redis 不可用",
    "幂等并发未测：需测试 PostgreSQL + 唯一约束并发夹具（duplicate_cases 已备数据）",
    "generate_question / report 降级语义未测：接口层回放未建（fallback_cases 中 replay_scope=deferred）",
    "负载 / P95 / QPS 未测：压测工具未安装（选型 k6，见 datasets/README.md，未经批准不加依赖）",
    "client_disconnect_reconnect 场景为客户端侧行为，服务端回放不覆盖（expected_events 中 behavior=deferred）",
]


# ---------------------------------------------------------------------------
# 回放结果工具
# ---------------------------------------------------------------------------

def _case_result(case_id: str, domain: str, passed: bool, expected, actual,
                 skipped: bool = False, reason: str | None = None) -> dict:
    return {
        "case_id": case_id,
        "domain": domain,
        "passed": bool(passed),
        "skipped": bool(skipped),
        "reason": reason,
        "expected": expected,
        "actual": actual,
    }


# ---------------------------------------------------------------------------
# Fallback 回放：直调 AIService 生产逻辑
# ---------------------------------------------------------------------------

def _replay_backup_case(case: dict) -> dict:
    """模型级降级：_call_model 首调抛错 → _chat 必须切 AI_MODEL_FALLBACK 且对用户透明。"""
    from app.services.client import ai_service as ai_mod
    from app.services.client.ai_service import AIService

    calls: list[str] = []

    async def fake_call_model(messages, temperature=0.7, model=None, provider=None):
        calls.append(model)
        if len(calls) == 1:
            raise RuntimeError(f"simulated:{case['fault_type']}")
        return "BACKUP_OK"

    async def fake_get_active_provider(_provider_type="text"):
        return {"selected_model": "primary-model"}

    async def run():
        with mock.patch.object(AIService, "_call_model", fake_call_model), \
                mock.patch.object(ai_mod, "_get_active_provider", fake_get_active_provider), \
                mock.patch.object(ai_mod, "settings", SimpleNamespace(AI_MODEL_FALLBACK="backup-model")):
            return await AIService._chat([{"role": "user", "content": "hi"}])

    try:
        result = asyncio.run(run())
    except Exception as exc:  # noqa: BLE001
        return _case_result(case["case_id"], "fallback", False,
                            case["expected_detail"], {"error": repr(exc)})
    actual = {"result": result, "call_models": calls}
    passed = result == "BACKUP_OK" and calls == ["primary-model", "backup-model"]
    return _case_result(case["case_id"], "fallback", passed, case["expected_detail"], actual)


def _replay_rule_case(case: dict) -> dict:
    """三级容错：evaluate_answer 整体失败 → _fallback_evaluate（Level 2 pre_score / Level 3 兜底）。"""
    from app.services.client.ai_service import AIService

    async def boom(*_args, **_kwargs):
        raise RuntimeError(f"simulated:{case['fault_type']}")

    async def run():
        with mock.patch.object(AIService, "evaluate_answer", boom):
            return await AIService.evaluate_answer_with_fallback(
                question="回放问题", answer=case.get("probe_answer", ""),
                resume_context={}, chat_history=[],
            )

    try:
        result = asyncio.run(run())
    except Exception as exc:  # noqa: BLE001
        return _case_result(case["case_id"], "fallback", False,
                            case["expected_detail"], {"error": repr(exc)})
    exp = case["expected_detail"]
    actual = {
        "fallback_level": result.get("fallback_level"),
        "skip_type": result.get("skip_type"),
        "feedback": result.get("feedback"),
    }
    passed = (
        actual["fallback_level"] == exp["fallback_level"]
        and actual["feedback"] == exp["feedback"]
        and actual["skip_type"] == exp.get("skip_type")
    )
    return _case_result(case["case_id"], "fallback", passed, exp, actual)


def run_fallback_replay() -> list[dict]:
    rows, _ = _load_jsonl(DATASETS / "model_fallback_idempotency" / "fallback_cases.jsonl")
    results = []
    for case in rows:
        if case.get("replay_scope") != "replay_fallback":
            results.append(_case_result(
                case["case_id"], "fallback", True, case.get("expected_detail"), {},
                skipped=True, reason=f"replay_scope={case.get('replay_scope')}（本轮不回放）",
            ))
            continue
        if case.get("expected_fallback_level") == "backup":
            results.append(_replay_backup_case(case))
        else:
            results.append(_replay_rule_case(case))
    return results


# ---------------------------------------------------------------------------
# SSE 终态回放：直调 interview_graph_stream（stub 图执行）
# ---------------------------------------------------------------------------

class _FakeGraph:
    def __init__(self, behavior: str, chunk_count: int, has_empty: bool, result_extra: dict | None = None):
        self.behavior = behavior
        self.chunk_count = chunk_count
        self.has_empty = has_empty
        self.result_extra = result_extra or {}

    async def ainvoke(self, input_data, context=None, config=None):
        queue = (context or {}).get("chunk_queue")
        for i in range(self.chunk_count):
            token = "" if (self.has_empty and i == 0) else f"token-{i}"
            if queue is not None:
                queue.put_nowait(token)
        if self.behavior == "graph_raise":
            raise RuntimeError("simulated:graph_crash")
        if self.behavior == "result_error":
            return {"result": {"error": "simulated:evaluation_failed"}}
        return {"result": {"score": 7.5, "feedback": "ok", **self.result_extra}}


def _replay_sse_case(case: dict) -> dict:
    import app.graphs.interview_graph as ig

    params = case.get("params") or {}
    behavior = params.get("behavior", "success")
    if behavior == "deferred":
        return _case_result(
            case["case_id"], "sse", True, {"terminal": case["expected_terminal_state"]}, {},
            skipped=True, reason="客户端断连/重连场景，服务端回放不覆盖",
        )

    expected = {
        "terminal": "done" if behavior in ("success", "success_report_pending") else "error",
        "chunk_count": params.get("chunk_count", 0),
        "has_empty_fragment": params.get("has_empty_fragment", False),
    }
    fake = _FakeGraph(behavior, expected["chunk_count"], expected["has_empty_fragment"])
    if behavior == "success_report_pending":
        fake.result_extra = {"report_status": "pending"}

    async def run():
        events = []
        with mock.patch.object(ig, "interview_graph", fake):
            async for ev in ig.interview_graph_stream({}, thread_id="replay", context={}):
                events.append(ev)
        return events

    try:
        events = asyncio.run(run())
    except Exception as exc:  # noqa: BLE001
        return _case_result(case["case_id"], "sse", False, expected, {"error": repr(exc)})

    terminal_types = [e["type"] for e in events if e["type"] in ("done", "error")]
    chunks = [e for e in events if e["type"] == "chunk"]
    actual = {
        "event_types": [e["type"] for e in events],
        "terminal_count": len(terminal_types),
        "terminal_is_last": bool(events) and events[-1]["type"] in ("done", "error"),
        "chunk_count": len(chunks),
        "has_empty_fragment": any(e.get("content") == "" for e in chunks),
    }
    passed = (
        actual["terminal_count"] == 1
        and actual["terminal_is_last"]
        and terminal_types == [expected["terminal"]]
        and actual["chunk_count"] == expected["chunk_count"]
        and actual["has_empty_fragment"] == expected["has_empty_fragment"]
        and all(isinstance(e.get("content"), str) for e in events if e["type"] in ("chunk", "error"))
    )
    if behavior == "success_report_pending":
        passed = passed and events[-1].get("report_status") == "pending"
    return _case_result(case["case_id"], "sse", passed, expected, actual)


def run_sse_replay() -> list[dict]:
    rows, _ = _load_jsonl(DATASETS / "async_sse" / "expected_events.jsonl")
    return [_replay_sse_case(case) for case in rows]


# ---------------------------------------------------------------------------
# 报告
# ---------------------------------------------------------------------------

def _load_jsonl(path: Path) -> tuple[list[dict], list[str]]:
    rows, errors = [], []
    if not path.exists():
        return rows, [f"missing: {path}"]
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows, errors


def _source_identity() -> dict[str, str | bool]:
    paths = [
        "ai-interview-backend/app",
        "ai-interview-backend/scripts",
        "ai-interview-backend/tests",
        "ai-interview-backend/evaluation/datasets",
        "ai-interview-backend/requirements.txt",
        "ai-interview-backend/pytest.ini",
    ]
    excluded = ":(exclude)ai-interview-backend/evaluation/datasets/reports/**"
    try:
        head = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=str(ROOT.parent),
            capture_output=True, text=True, timeout=10,
        ).stdout.strip() or "unknown"
        status = subprocess.run(
            ["git", "status", "--porcelain", "--untracked-files=all", "--", *paths, excluded],
            cwd=str(ROOT.parent), capture_output=True, timeout=10,
        ).stdout
        diff = subprocess.run(
            ["git", "diff", "HEAD", "--binary", "--", *paths, excluded],
            cwd=str(ROOT.parent), capture_output=True, timeout=10,
        ).stdout
        untracked = subprocess.run(
            ["git", "ls-files", "--others", "--exclude-standard", "-z", "--", *paths, excluded],
            cwd=str(ROOT.parent), capture_output=True, timeout=10,
        ).stdout
        digest = hashlib.sha256()
        digest.update(head.encode("ascii", errors="replace"))
        digest.update(status)
        digest.update(diff)
        for relative_path in sorted(p for p in untracked.decode(errors="surrogateescape").split("\0") if p):
            path = ROOT.parent / relative_path
            digest.update(relative_path.encode(errors="surrogateescape"))
            digest.update(path.read_bytes())
        return {
            "code_sha": head,
            "worktree_clean": not bool(status.strip()),
            "worktree_sha256": digest.hexdigest(),
        }
    except Exception:  # noqa: BLE001
        return {"code_sha": "unknown", "worktree_clean": False, "worktree_sha256": "unknown"}


def write_report(results: list[dict], out_dir: Path) -> tuple[Path, Path]:
    from scripts.dataset_validate import utc_now  # 复用时间格式

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dataset_version = "0.1.1-synthetic"
    manifest_path = DATASETS / "manifest.json"
    if manifest_path.exists():
        dataset_version = json.loads(manifest_path.read_text(encoding="utf-8")).get(
            "dataset_version", dataset_version,
        )

    executed = [r for r in results if not r["skipped"]]
    skipped = [r for r in results if r["skipped"]]
    failed = [r for r in executed if not r["passed"]]
    source = _source_identity()
    report = {
        "generated_at": utc_now(),
        "dataset_version": dataset_version,
        **source,
        "command": "python scripts/dataset_replay.py --report",
        "env": {"python": sys.version.split()[0], "platform": sys.platform},
        "scope": "fallback（_chat 主备切换 + 三级容错）+ SSE 终态（interview_graph_stream）",
        "counts": {
            "total": len(results),
            "executed": len(executed),
            "skipped": len(skipped),
            "passed": len(executed) - len(failed),
            "failed": len(failed),
        },
        "failure_case_ids": [r["case_id"] for r in failed],
        "skipped_case_ids": [{"case_id": r["case_id"], "reason": r["reason"]} for r in skipped],
        "limits": LIMITS,
        "results": results,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / f"eval-replay-{stamp}.json"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    md_lines = [
        "# 数据集回放评测报告",
        "",
        f"- 时间：{report['generated_at']}　数据版本：{dataset_version}　代码 SHA：{report['code_sha'][:12]}",
        f"- 工作区：{'clean' if report['worktree_clean'] else 'dirty'}　源码/数据 SHA-256：{report['worktree_sha256']}",
        f"- 命令：`{report['command']}`　环境：Python {report['env']['python']} / {report['env']['platform']}",
        f"- 口径：{report['scope']}（stub 模型层，确定性故障注入）",
        f"- 结果：执行 {report['counts']['executed']} / 跳过 {report['counts']['skipped']} / "
        f"通过 {report['counts']['passed']} / 失败 {report['counts']['failed']}",
    ]
    if failed:
        md_lines.append(f"- 失败用例：{', '.join(report['failure_case_ids'])}")
    md_lines.append("- 限制：")
    md_lines.extend(f"  - {x}" for x in LIMITS)
    md_lines.append("")
    md_path = out_dir / f"eval-replay-{stamp}.md"
    md_path.write_text("\n".join(md_lines), encoding="utf-8")
    return json_path, md_path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", action="store_true", help="输出 reports/eval-replay-<UTC>.{json,md}")
    args = parser.parse_args()

    results = run_fallback_replay() + run_sse_replay()
    executed = [r for r in results if not r["skipped"]]
    failed = [r for r in executed if not r["passed"]]
    print(f"[{'FAIL' if failed else 'OK'}] 回放完成：执行 {len(executed)} / 跳过 "
          f"{len(results) - len(executed)} / 通过 {len(executed) - len(failed)} / 失败 {len(failed)}")
    for r in failed[:20]:
        print(f"  ! {r['case_id']} expected={r['expected']} actual={r['actual']}")
    if args.report:
        json_path, md_path = write_report(results, REPORTS)
        print(f"  报告: {json_path}")
        print(f"  摘要: {md_path}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
