"""SSE 终态回放评测（evaluation 标记）：expected_events.jsonl → interview_graph_stream。

由 scripts/dataset_replay.py 提供回放实现；本文件只做门禁断言。
客户端断连/重连（behavior=deferred）不在服务端回放范围，见报告 limits。
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.dataset_replay import run_sse_replay  # noqa: E402

pytestmark = pytest.mark.evaluation


def test_sse_replay_cases_pass():
    results = run_sse_replay()
    executed = [r for r in results if not r["skipped"]]
    assert executed, "没有可执行的 SSE 回放用例"
    failed = [r for r in executed if not r["passed"]]
    assert not failed, f"SSE 回放失败 {len(failed)} 条: {failed[:3]}"


def test_sse_replay_guarantees_single_terminal_event():
    """每个可执行场景必须恰好一个终态事件且位于事件流末尾（防卡思考态）。"""
    results = run_sse_replay()
    for r in results:
        if r["skipped"]:
            continue
        assert r["actual"]["terminal_count"] == 1, f"{r['case_id']} 终态事件数异常"
        assert r["actual"]["terminal_is_last"], f"{r['case_id']} 终态事件不在末尾"
