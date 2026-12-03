#!/usr/bin/env python
"""可靠性回放：恢复率（Redis Checkpoint）+ 幂等并发（PG 唯一约束）。

前置（一次性）：
    docker start ai-eval-redis ai-eval-pg
    # redis-stack-server:7.4.0-v1 @127.0.0.1:6391（AsyncRedisSaver 需 RediSearch）
    # postgres:16 @127.0.0.1:5434（库 ai_eval，用户/密码 eval/eval）
    POSTGRES_HOST=127.0.0.1 POSTGRES_PORT=5434 POSTGRES_USER=eval \
      POSTGRES_PASSWORD=eval POSTGRES_DB=ai_eval \
      .venv/Scripts/python.exe -m alembic upgrade head

用法（在 ai-interview-backend/ 下）：
    .venv/Scripts/python.exe scripts/dataset_reliability_replay.py --report

覆盖 interruption_cases（恢复率）与 duplicate_cases（幂等并发），直调生产链路：
InterviewService.submit_answer_stream → LangGraph 四节点 → persist_interview_turn 唯一约束。
stub 模型层：evaluate_answer_stream 恒计数并抛超时（评分走三级容错，确定性），
通知与报告投递恒 stub。

恢复语义基线（2026-11-05 探针实测）：带输入同 thread_id 重进 = 整图重跑，
安全由幂等重放 + uq_interview_message_question 唯一约束保证，不是断点续跑。
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# 测试容器默认值（仅当环境未显式设置时生效）
os.environ.setdefault("REDIS_HOST", "127.0.0.1")
os.environ.setdefault("REDIS_PORT", "6391")
os.environ.setdefault("POSTGRES_HOST", "127.0.0.1")
os.environ.setdefault("POSTGRES_PORT", "5434")
os.environ.setdefault("POSTGRES_USER", "eval")
os.environ.setdefault("POSTGRES_PASSWORD", "eval")
os.environ.setdefault("POSTGRES_DB", "ai_eval")

DATASETS = ROOT / "evaluation" / "datasets"
REPORTS = DATASETS / "reports"

ANSWER = "这是回放用的候选回答内容，长度超过四十个字符以走正常评分与三级容错路径，不触发关键词预判。"
QUESTIONS = [
    {"question": "请介绍一下你最有挑战的项目。"},
    {"question": "数据库慢查询怎么排查？"},
    {"question": "接口幂等如何保证？"},
]

LIMITS = [
    "恢复语义 = 整图重跑（带输入同 thread_id 重进），安全由幂等重放 + 唯一约束保证，非断点续跑（探针实测）",
    "stub 模型层恒超时，评分统一走三级容错 Level 2/3；本回放测可靠性语义，不测评分质量",
    "checkpoint_version_incompatible / corrupt_checkpoint_json / partial_checkpoint_write 等边类 deferred（无忠实模拟）",
    "redis_unavailable 以节点级模拟注入近似（真实故障发生在 checkpoint 层）",
    "并发重复提交的模型调用去重为独立观测维度（主规范 §6.2 期望 1 次），实测见 model_dedup 列",
]


class SimulatedWorkerDeath(BaseException):
    """模拟 worker 进程死亡：BaseException 可穿透 evaluate/persist_interview_turn 的 except Exception。"""


MODEL_CALLS = {"n": 0}


def fake_evaluate_stream(**_kwargs):
    MODEL_CALLS["n"] += 1
    raise TimeoutError("simulated:model_timeout")


async def fake_summarize_history(_older):  # pragma: no cover - 防真实 LLM
    return ""


async def fake_dispatch(_db, _iid):  # pragma: no cover - 报告投递恒成功
    return None


async def fake_notify(**_kwargs):  # pragma: no cover
    return None


def install_stubs() -> None:
    from app.graphs.nodes import interview_nodes
    from app.services.client.ai_service import AIService

    AIService.evaluate_answer_stream = fake_evaluate_stream
    AIService.summarize_history = staticmethod(fake_summarize_history)
    interview_nodes.interview_report_service = SimpleNamespace(dispatch=fake_dispatch)
    import app.services.client.notification_service as ns
    ns.notification_service = SimpleNamespace(enqueue_notification=fake_notify)


class FaultState:
    """一次尝试内的故障注入计划（wrapper 与 commit 代理共享）。"""

    def __init__(self):
        self.arm: dict | None = None

    def plan(self, node: str, phase: str, kind: str) -> None:
        self.arm = {"node": node, "phase": phase, "kind": kind, "fired": False}

    def fire_if(self, node: str, phase: str) -> bool:
        arm = self.arm
        if arm and not arm["fired"] and arm["node"] == node and arm["phase"] == phase:
            if arm["kind"] == "db_commit_fail":
                return False  # 由 commit 代理触发
            arm["fired"] = True
            return True
        return False

    def fire_commit(self) -> bool:
        arm = self.arm
        if arm and not arm["fired"] and arm["kind"] == "db_commit_fail":
            arm["fired"] = True
            return True
        return False


class CommitFailOnceProxy:
    """AsyncSession 代理：首次 commit 抛错（模拟数据库提交失败），其余委托真实会话。"""

    def __init__(self, real, fault: FaultState):
        self._real = real
        self._fault = fault

    def __getattr__(self, name):
        return getattr(self._real, name)

    async def commit(self):
        if self._fault.fire_commit():
            raise RuntimeError("simulated:db_commit_fail")
        return await self._real.commit()


def make_node(orig, name: str, fault: FaultState, recorder: list):
    async def wrapper(state, runtime=None):
        recorder.append(name)
        if fault.fire_if(name, "before_node"):
            raise SimulatedWorkerDeath(f"simulated:death_before_{name}")
        result = await orig(state, runtime)
        if fault.fire_if(name, "after_node"):
            raise SimulatedWorkerDeath(f"simulated:death_after_{name}")
        return result

    return wrapper


async def consume_submit(db, user_id: int, interview_id: int, answer: str) -> list[dict]:
    """消费 submit_answer_stream SSE 行，返回事件列表；BaseException 向上抛。"""
    from app.services.client.interview_service import InterviewService

    events = []
    async for line in InterviewService.submit_answer_stream(db, user_id, interview_id, answer):
        if isinstance(line, str) and line.startswith("data: "):
            try:
                events.append(json.loads(line[6:]))
            except json.JSONDecodeError:
                pass
    return events


def terminal_of(events: list[dict]) -> str | None:
    for ev in reversed(events):
        if ev.get("type") in ("done", "error"):
            return ev["type"]
    return None


# ---------------------------------------------------------------------------
# 数据库
# ---------------------------------------------------------------------------

def make_engine():
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from app.core.config import settings

    url = (f"postgresql+asyncpg://{settings.POSTGRES_USER}:{settings.POSTGRES_PASSWORD}"
           f"@{settings.POSTGRES_HOST}:{settings.POSTGRES_PORT}/{settings.POSTGRES_DB}")
    engine = create_async_engine(url, pool_size=10, max_overflow=10)
    return engine, async_sessionmaker(engine, expire_on_commit=False)


async def seed_interview(db, n_questions: int = 3, current_index: int = 0,
                         questions_data=None, tag: str = "eval") -> tuple[int, int]:
    from app.models.interview import Interview
    from app.models.user import User

    user = User(email=None, hashed_password="x", is_guest=False, is_active=True)
    db.add(user)
    await db.flush()
    interview = Interview(
        user_id=user.id,
        target_position="回放测试岗位",
        status="in_progress",
        current_question_index=current_index,
        questions_data=questions_data if questions_data is not None else QUESTIONS[:n_questions],
        total_questions=n_questions,
    )
    db.add(interview)
    await db.commit()
    return user.id, interview.id


async def count_candidate_rows(db, interview_id: int, question_index: int) -> int:
    from sqlalchemy import func, select
    from app.models.interview_message import InterviewMessage

    q = select(func.count()).select_from(InterviewMessage).where(
        InterviewMessage.interview_id == interview_id,
        InterviewMessage.role == "candidate",
        InterviewMessage.question_index == question_index,
    )
    return int((await db.execute(q)).scalar_one())


# ---------------------------------------------------------------------------
# 恢复率回放（interruption_cases）
# ---------------------------------------------------------------------------

# 故障武装表：哪些故障类型注入「节点级死亡」，哪些注入「提交失败」，哪些靠特殊 seed
DEATH_FAULTS = {"worker_restart", "redis_unavailable", "client_disconnect_reconnect",
                "checkpoint_missing", "checkpoint_expired", "history_empty", "task_id_missing",
                "double_resume"}
COMMIT_FAULTS = {"db_commit_fail", "persist_interview_turn_partial_commit"}


async def run_recovery_replay(session_factory, records: list) -> list[dict]:
    import app.graphs.interview_graph as ig
    from app.graphs.checkpoint import redis_checkpoint_manager
    from app.graphs.nodes.interview_nodes import (
        evaluate_node, determine_next_step_node, load_context_node, persist_interview_turn_node,
    )

    fault = FaultState()
    saver = await redis_checkpoint_manager.start()
    ig.load_context_node = make_node(load_context_node, "load_context", fault, records)
    ig.evaluate_node = make_node(evaluate_node, "evaluate", fault, records)
    ig.determine_next_step_node = make_node(determine_next_step_node, "determine_next_step", fault, records)
    ig.persist_interview_turn_node = make_node(persist_interview_turn_node, "persist_interview_turn", fault, records)
    ig.interview_graph = ig.build_interview_graph(checkpointer=saver)

    rows, _ = _load_jsonl(DATASETS / "interview_workflow" / "interruption_cases.jsonl")
    results = []

    for case in rows:
        if case.get("recovery_mode") == "deferred":
            results.append(_result(case["case_id"], "recovery", True, {}, {}, skipped=True,
                                   reason="无忠实模拟（见 limits）"))
            continue

        mode = case["recovery_mode"]
        fault_kind = case["fault_injection"]["type"]
        fault_node = case["fault_injection"]["node"]
        phase = case["fault_injection"].get("checkpoint_phase", "before_node")
        ctx = case.get("context", "mid_interview")
        q_index = {"first_question": 0, "mid_interview": 1, "last_question": len(QUESTIONS) - 1}[ctx]

        seed_kwargs = {"n_questions": len(QUESTIONS), "current_index": q_index, "tag": case["case_id"]}
        if fault_kind == "question_index_overflow":
            seed_kwargs["current_index"] = 99
        if fault_kind == "field_missing":
            seed_kwargs["questions_data"] = []
        async with session_factory() as db:
            user_id, interview_id = await seed_interview(db, **seed_kwargs)

        attempts: list[dict] = []
        fault.arm = None

        async def attempt(label: str, clear: bool = True) -> dict:
            async with session_factory() as db2:
                proxy = CommitFailOnceProxy(db2, fault)
                try:
                    events = await consume_submit(proxy, user_id, interview_id, ANSWER)
                    attempts.append({"label": label, "terminal": terminal_of(events),
                                     "nodes": list(records), "crashed": False})
                except BaseException as exc:  # noqa: BLE001 - 模拟 worker 死亡必须穿透
                    attempts.append({"label": label, "terminal": "crash",
                                     "nodes": list(records), "crashed": True,
                                     "error": type(exc).__name__})
                if clear:
                    records.clear()

        if fault_kind in DEATH_FAULTS:
            fault.plan(fault_node, phase, "worker_death")
        elif fault_kind in COMMIT_FAULTS:
            fault.plan(fault_node, phase, "db_commit_fail")

        if mode == "absorbed":
            await attempt("run1")
        elif mode == "short_circuit":
            fault.arm = None
            await attempt("run1")          # 原始成功跑
            await attempt("rerun")         # 同答案重进 → 服务层幂等短路
        elif fault_kind == "message_dedup_conflict":
            # 并发重复提交：两请求同时进（绕过服务层预检），由唯一约束收敛
            fault.arm = None
            records.clear()

            async def one(tag):
                async with session_factory() as db2:
                    try:
                        events = await consume_submit(db2, user_id, interview_id, ANSWER)
                        attempts.append({"label": tag, "terminal": terminal_of(events),
                                         "nodes": [], "crashed": False})
                    except BaseException as exc:  # noqa: BLE001
                        attempts.append({"label": tag, "terminal": "crash",
                                         "nodes": [], "crashed": True,
                                         "error": type(exc).__name__})

            await asyncio.gather(one("dup1"), one("dup2"))
        else:  # full_rerun
            await attempt("run1")
            fault.arm = None
            await attempt("recovery1")
            if fault_kind == "double_resume":
                await attempt("recovery2")

        async with session_factory() as db3:
            rows_count = await count_candidate_rows(db3, interview_id, q_index)

        expected = {
            "terminal": case["expected_terminal_status"],
            "reexec": case["expected_reexecuted_nodes"],
            "max_rows": 0 if case["expected_terminal_status"] == "controlled_error" else 1,
        }
        # 恢复重执行观测：按模式指定「哪次尝试是恢复尝试」
        if fault_kind == "message_dedup_conflict":
            reexec_observed = sorted({n for a in attempts for n in a.get("nodes", [])} | set(records))
        elif mode == "absorbed":
            reexec_observed = []
        elif mode == "short_circuit":
            reexec_observed = attempts[1]["nodes"] if len(attempts) > 1 else []
        elif case["expected_terminal_status"] == "controlled_error":
            reexec_observed = attempts[0]["nodes"] if attempts else []
        else:
            reexec_observed = attempts[1]["nodes"] if len(attempts) > 1 else []

        observed = {
            "attempts": [{k: v for k, v in a.items() if k != "nodes"} for a in attempts],
            "reexec_nodes": reexec_observed,
            "candidate_rows": rows_count,
            "terminal": attempts[-1]["terminal"] if attempts else None,
        }

        if fault_kind == "message_dedup_conflict":
            terminals_ok = any(a["terminal"] == "done" for a in attempts)
            reexec_ok = set(case["expected_reexecuted_nodes"]) <= set(reexec_observed)
        else:
            terminals_ok = _terminal_ok(mode, attempts, case["expected_terminal_status"])
            reexec_ok = (reexec_observed == case["expected_reexecuted_nodes"]) if mode != "absorbed" \
                else not case["expected_reexecuted_nodes"]
        rows_ok = rows_count <= expected["max_rows"] and (
            rows_count == 1 if case["expected_terminal_status"] in
            ("recovered_completed", "idempotent_rerun", "completed_with_fallback") else rows_count == 0
        )
        passed = terminals_ok and reexec_ok and rows_ok
        results.append(_result(case["case_id"], "recovery", passed, expected, observed))
        del attempts[:]

    return results


def _terminal_ok(mode: str, attempts: list[dict], expected_terminal: str) -> bool:
    if not attempts:
        return False
    last = attempts[-1]["terminal"]
    first = attempts[0]["terminal"]
    if expected_terminal == "completed_with_fallback":
        return first == "done"
    if expected_terminal == "recovered_completed":
        return first in ("crash", "error") and last == "done"
    if expected_terminal == "idempotent_rerun":
        return last == "done" and (mode != "short_circuit" or len(attempts) >= 2)
    if expected_terminal == "controlled_error":
        return last == "error" and all(a["terminal"] != "crash" for a in attempts)
    return last == "done"


# ---------------------------------------------------------------------------
# 幂等并发回放（duplicate_cases）
# ---------------------------------------------------------------------------

async def run_idempotency_replay(session_factory, records: list) -> list[dict]:
    rows, _ = _load_jsonl(DATASETS / "model_fallback_idempotency" / "duplicate_cases.jsonl")
    results = []

    for case in rows:
        seq = case["request_sequence"]
        mode = seq[0].get("mode", "serial_retry") if seq else "serial_retry"
        MODEL_CALLS["n"] = 0
        records.clear()

        async with session_factory() as db:
            if case["is_negative"]:
                key_map = {}
                for item in seq:
                    iid_key = item.get("interview_id") or case["interview_id"]
                    if iid_key not in key_map:
                        uid, iid = await seed_interview(db, current_index=item.get("question_index", 0),
                                                        tag=case["case_id"])
                        key_map[iid_key] = (uid, iid)
                bindings = [(key_map[item.get("interview_id") or case["interview_id"]],
                             item.get("question_index", 0), item["answer"]) for item in seq]
            else:
                uid, iid = await seed_interview(db, current_index=case["question_index"],
                                                tag=case["case_id"])
                bindings = [((uid, iid), item.get("question_index", case["question_index"]),
                             item["answer"]) for item in seq]

        async def fire(binding):
            (u, i), _qi, ans = binding
            async with session_factory() as db2:
                try:
                    events = await consume_submit(db2, u, i, ans)
                    return terminal_of(events), events
                except BaseException as exc:  # noqa: BLE001
                    return f"crash:{type(exc).__name__}", []

        if mode == "concurrent_race":
            outcomes = await asyncio.gather(*[fire(b) for b in bindings])
        else:
            outcomes = []
            for b in bindings:
                outcomes.append(await fire(b))
                await asyncio.sleep(0.01)

        if case["is_negative"]:
            uniq = 0
            for item in seq:
                u, i = key_map[item.get("interview_id") or case["interview_id"]]
                async with session_factory() as db3:
                    uniq += await count_candidate_rows(db3, i, item.get("question_index", 0))
        else:
            async with session_factory() as db3:
                uniq = await count_candidate_rows(db3, bindings[0][0][1], case["question_index"])

        observed = {
            "model_calls": MODEL_CALLS["n"],
            "unique_records": uniq,
            "outcomes": [o[0] for o in outcomes],
            "idempotent_hits": sum(
                1 for o in outcomes
                if any(ev.get("idempotent") for ev in o[1] if isinstance(ev, dict))
            ),
        }
        expected = {
            "unique_records": case["expected_unique_records"],
            "model_calls": case["expected_model_calls"],
        }
        uniq_ok = uniq == case["expected_unique_records"]
        model_ok = MODEL_CALLS["n"] == case["expected_model_calls"]
        passed = uniq_ok and model_ok
        results.append(_result(case["case_id"], "idempotency", passed, expected, observed,
                               extra_flags={"model_dedup_ok": model_ok}))

    return results


# ---------------------------------------------------------------------------
# 工具与报告
# ---------------------------------------------------------------------------

def _load_jsonl(path: Path) -> tuple[list[dict], list[str]]:
    rows, errors = [], []
    if not path.exists():
        return rows, [f"missing: {path}"]
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows, errors


def _result(case_id: str, domain: str, passed: bool, expected, actual,
            skipped: bool = False, reason: str | None = None, extra_flags: dict | None = None) -> dict:
    row = {
        "case_id": case_id, "domain": domain, "passed": bool(passed),
        "skipped": bool(skipped), "reason": reason,
        "expected": expected, "actual": actual,
    }
    if extra_flags:
        row.update(extra_flags)
    return row


def write_report(results: list[dict], out_dir: Path) -> tuple[Path, Path]:
    from scripts.dataset_replay import _source_identity  # 复用

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dataset_version = "0.1.2-synthetic"
    manifest_path = DATASETS / "manifest.json"
    if manifest_path.exists():
        dataset_version = json.loads(manifest_path.read_text(encoding="utf-8")).get(
            "dataset_version", dataset_version)

    executed = [r for r in results if not r["skipped"]]
    skipped = [r for r in results if r["skipped"]]
    failed = [r for r in executed if not r["passed"]]
    recovery_exec = [r for r in executed if r["domain"] == "recovery"]
    recovered = [r for r in recovery_exec if r["passed"]]
    idem_exec = [r for r in executed if r["domain"] == "idempotency"]
    model_gap = [r["case_id"] for r in idem_exec if r.get("model_dedup_ok") is False]

    source = _source_identity()
    report = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "dataset_version": dataset_version,
        **source,
        "command": "python scripts/dataset_reliability_replay.py --report",
        "env": {"python": sys.version.split()[0], "platform": sys.platform,
                "redis": f"{os.environ['REDIS_HOST']}:{os.environ['REDIS_PORT']}",
                "postgres": f"{os.environ['POSTGRES_HOST']}:{os.environ['POSTGRES_PORT']}"},
        "recovery_rate": {
            "definition": "满足全部终态断言的恢复案例数 / 实际执行的恢复案例数（deferred/absorbed 另计）",
            "recovered": len(recovered),
            "executed_recovery_cases": len(recovery_exec),
            "rate": round(len(recovered) / len(recovery_exec), 4) if recovery_exec else None,
        },
        "idempotency": {
            "cases": len(idem_exec),
            "unique_record_violations": [r["case_id"] for r in idem_exec if not r["passed"]],
            "model_dedup_gap_cases": model_gap,
            "note": "主规范 §6.2：重复请求不重复调用模型。2026-11-05 修复前并发竞争行存在重复调用（2~10 次）；"
                    "修复（同题 Redis 锁 + 拿锁后复核）后 model_dedup_gap_cases 归零，等待方按幂等返回。",
        },
        "counts": {"total": len(results), "executed": len(executed), "skipped": len(skipped),
                   "passed": len(executed) - len(failed), "failed": len(failed)},
        "failure_case_ids": [r["case_id"] for r in failed],
        "skipped_case_ids": [{"case_id": r["case_id"], "reason": r["reason"]} for r in skipped],
        "limits": LIMITS,
        "results": results,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / f"eval-reliability-{stamp}.json"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    rr = report["recovery_rate"]
    md = [
        "# 可靠性回放报告（恢复率 + 幂等并发）",
        "",
        f"- 时间：{report['generated_at']}　数据版本：{dataset_version}　代码 SHA：{report['code_sha'][:12]}",
        f"- 工作区：{'clean' if report['worktree_clean'] else 'dirty'}　源码/数据 SHA-256：{report['worktree_sha256']}",
        f"- 环境：Redis {report['env']['redis']}（redis-stack/AsyncRedisSaver）+ PG {report['env']['postgres']}",
        f"- **恢复率：{rr['recovered']}/{rr['executed_recovery_cases']} = {rr['rate']}**"
        f"（口径：{rr['definition']}）",
        f"- 幂等：{report['idempotency']['cases']} 例，唯一记录违规 "
        f"{len(report['idempotency']['unique_record_violations'])} 例；"
        f"模型去重 gap {len(model_gap)} 例（{', '.join(model_gap[:6])}{'...' if len(model_gap) > 6 else ''}）",
        f"- 总体：执行 {report['counts']['executed']} / 跳过 {report['counts']['skipped']} / "
        f"通过 {report['counts']['passed']} / 失败 {report['counts']['failed']}",
    ]
    if failed:
        md.append(f"- 失败用例：{', '.join(report['failure_case_ids'])}")
    md.append("- 限制：")
    md.extend(f"  - {x}" for x in LIMITS)
    md.append("")
    md_path = out_dir / f"eval-reliability-{stamp}.md"
    md_path.write_text("\n".join(md), encoding="utf-8")
    return json_path, md_path


async def _amain(run_recovery: bool, run_idem: bool) -> list[dict]:
    from app.core.config import settings  # noqa: F401  确保配置已加载

    install_stubs()
    engine, session_factory = make_engine()
    records: list = []
    results: list[dict] = []
    try:
        if run_recovery:
            results += await run_recovery_replay(session_factory, records)
        if run_idem:
            results += await run_idempotency_replay(session_factory, records)
    finally:
        from app.graphs.checkpoint import redis_checkpoint_manager
        await redis_checkpoint_manager.stop()
        await engine.dispose()
    return results


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", action="store_true")
    parser.add_argument("--skip-recovery", action="store_true")
    parser.add_argument("--skip-idempotency", action="store_true")
    args = parser.parse_args()

    results = asyncio.run(_amain(not args.skip_recovery, not args.skip_idempotency))
    executed = [r for r in results if not r["skipped"]]
    failed = [r for r in executed if not r["passed"]]
    recovery_exec = [r for r in executed if r["domain"] == "recovery"]
    recovered = [r for r in recovery_exec if r["passed"]]
    print(f"[{'FAIL' if failed else 'OK'}] 可靠性回放：执行 {len(executed)} / 跳过 "
          f"{len(results) - len(executed)} / 通过 {len(executed) - len(failed)} / 失败 {len(failed)}")
    if recovery_exec:
        print(f"  恢复率: {len(recovered)}/{len(recovery_exec)} = {len(recovered)/len(recovery_exec):.4f}")
    for r in failed[:20]:
        print(f"  ! {r['case_id']} expected={r['expected']} actual={r['actual']}")
    if args.report:
        json_path, md_path = write_report(results, REPORTS)
        print(f"  报告: {json_path}")
        print(f"  摘要: {md_path}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
