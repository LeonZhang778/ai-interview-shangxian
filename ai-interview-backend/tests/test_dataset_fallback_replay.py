"""降级回放评测（evaluation 标记）：fallback_cases.jsonl → AIService 生产降级逻辑。

由 scripts/dataset_replay.py 提供回放实现；本文件只做门禁断言。
统计口径与结果见 evaluation/datasets/reports/eval-replay-*.json（--report 产出）。
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.dataset_replay import run_fallback_replay  # noqa: E402

pytestmark = pytest.mark.evaluation


def test_fallback_replay_cases_pass():
    results = run_fallback_replay()
    executed = [r for r in results if not r["skipped"]]
    assert executed, "没有可执行的 fallback 回放用例（检查 replay_scope）"
    failed = [r for r in executed if not r["passed"]]
    assert not failed, f"降级回放失败 {len(failed)} 条: {failed[:3]}"


def test_fallback_replay_covers_both_levels():
    """Level 2（pre_score）与 Level 3（兜底）都必须有用例覆盖，防止评测漏路径。"""
    results = run_fallback_replay()
    levels = {
        r["expected"].get("fallback_level")
        for r in results
        if not r["skipped"] and r["domain"] == "fallback" and r["expected"].get("fallback_level")
    }
    assert 2 in levels, "缺少 Level 2（pre_score 降级）用例"
    assert 3 in levels, "缺少 Level 3（兜底分数）用例"
