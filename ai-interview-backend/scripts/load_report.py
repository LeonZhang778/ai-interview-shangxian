#!/usr/bin/env python
"""k6 冒烟压测汇总：聚合 summary-l{qps}-r{round}.json → reports/eval-load-<UTC>.{json,md}。

用法（在 ai-interview-backend/ 下）：
    .venv/Scripts/python.exe scripts/load_report.py --summaries <目录> [--out <报告目录>]

口径（如实）：每轮 60s × 3 轮/档，冒烟级；不是主规范 §7.2 的「15 分钟 × 3 轮」全量口径，
不构成 QPS 支撑声明。P50/P95/P99 来自 --summary-trend-stats 导出。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DEFAULT_OUT = ROOT / "evaluation" / "datasets" / "reports"

SCOPE_NOTE = (
    "冒烟口径：每轮 60s、每档 3 轮（恒定到达率）；非主规范 §7.2 全量口径（15 分钟 × 3 轮）。"
    "结果用于链路承载参考与回归对比，不构成「支持 N QPS」声明。"
)


def _trend(metrics: dict, name: str) -> dict:
    m = metrics.get(name) or {}
    return {
        "count": m.get("count"),
        "avg": m.get("avg"), "min": m.get("min"), "med": m.get("med"), "max": m.get("max"),
        "p90": m.get("p(90)"), "p95": m.get("p(95)"), "p99": m.get("p(99)"),
    }


def load_rounds(summaries: Path) -> list[dict]:
    rounds = []
    for path in sorted(summaries.glob("summary-l*-r*.json")):
        m = re.match(r"summary-l(\d+)-r(\d+)\.json", path.name)
        if not m:
            continue
        qps, rnd = int(m.group(1)), int(m.group(2))
        data = json.loads(path.read_text(encoding="utf-8"))
        metrics = data.get("metrics", {})
        iterations = metrics.get("iterations", {})
        # 达成速率按计数窗口（60s）算：k6 的 iterations.rate 把 setup 时间也算进分母，会低估
        count = iterations.get("count", 0)
        rounds.append({
            "target_qps": qps,
            "round": rnd,
            "iterations": count,
            "achieved_qps": round(count / 60, 2),
            "dropped_iterations": (metrics.get("dropped_iterations") or {}).get("count", 0),
            "submit_ms": _trend(metrics, "submit_duration_ms"),
            "submit_waiting_ms": _trend(metrics, "submit_waiting_ms"),
            "login_ms": _trend(metrics, "login_duration_ms"),
            "errors_rate": (metrics.get("errors") or {}).get("value"),
            "http_req_failed_rate": (metrics.get("http_req_failed") or {}).get("value"),
            "checks_rate": (metrics.get("checks") or {}).get("value"),
        })
    return rounds


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--summaries", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()

    rounds = load_rounds(args.summaries)
    if not rounds:
        print("[FAIL] 未找到 summary-l*-r*.json")
        return 1

    levels = {}
    for r in rounds:
        levels.setdefault(r["target_qps"], []).append(r)
    level_blocks = []
    for qps in sorted(levels):
        rs = sorted(levels[qps], key=lambda x: x["round"])
        med_p95 = sorted(x["submit_ms"]["p95"] or 0 for x in rs)
        level_blocks.append({
            "target_qps": qps,
            "rounds": rs,
            "aggregate": {
                "achieved_qps_median": sorted(x["achieved_qps"] for x in rs)[len(rs) // 2],
                "submit_p50_median_of_rounds": sorted(x["submit_ms"]["med"] or 0 for x in rs)[len(rs) // 2],
                "submit_p95_median_of_rounds": med_p95[len(rs) // 2],
                "submit_p99_median_of_rounds": (
                    sorted(x["submit_ms"]["p99"] for x in rs if x["submit_ms"]["p99"] is not None)
                    [len([x for x in rs if x["submit_ms"]["p99"] is not None]) // 2]
                    if any(x["submit_ms"]["p99"] is not None for x in rs) else None
                ),
                "max_errors_rate": max(x["errors_rate"] or 0 for x in rs),
            },
        })

    from scripts.dataset_replay import _source_identity

    source = _source_identity()
    login_tested = any(r["login_ms"].get("p95") is not None for r in rounds)
    report = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        **source,
        "scenario": ("逐迭代登录 → 开始面试 → SSE 提交回答 → 删除面试" if login_tested else
                     "setup 阶段登录 → 开始面试 → SSE 提交回答 → 删除面试") +
                    "；mock 模型（mock_llm_server.py），评分走三级容错；测试容器 PG:5434 + Redis:6391；单 uvicorn worker",
        "scope_note": SCOPE_NOTE,
        "env": {"python": sys.version.split()[0], "platform": sys.platform},
        "known_findings": [
            "用户和 refresh token 的 bcrypt 校验/哈希已使用 asyncio.to_thread；本报告是否测到登录由 login_ms 指标是否存在标识。",
            "setup 阶段登录的结果不包含测量窗口内的登录与 bcrypt 耗时；逐迭代登录结果才用于观察该路径。",
            "若 summary 缺少 p(99)，报告将明确显示 P99 为 —；不得用其他统计量代填。",
        ],
        "login_in_load_window": login_tested,
        "levels": level_blocks,
    }

    args.out.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    json_path = args.out / f"eval-load-{stamp}.json"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    md = [
        "# k6 冒烟压测报告（5/10/20 QPS × 3 轮）",
        "",
        f"- 时间：{report['generated_at']}　代码 SHA：{report['code_sha'][:12]}",
        f"- 工作区：{'clean' if report['worktree_clean'] else 'dirty'}　源码/数据 SHA-256：{report['worktree_sha256']}",
        f"- 测量窗口包含逐迭代登录：{'是' if login_tested else '否'}",
        f"- 场景：{report['scenario']}",
        f"- 口径：{SCOPE_NOTE}",
    ]
    for block in level_blocks:
        agg = block["aggregate"]
        md.append(f"\n## {block['target_qps']} QPS 档")
        md.append("")
        md.append("| 轮次 | 达成 QPS | 丢弃迭代 | 登录 P95 | 提交 P50 | 提交 P95 | 提交 P99 | 首事件 P95 | 错误率 |")
        md.append("|---|---|---|---|---|---|---|---|---|")
        for r in block["rounds"]:
            s, w, login = r["submit_ms"], r["submit_waiting_ms"], r["login_ms"]
            md.append(
                f"| r{r['round']} | {r['achieved_qps']} | {r['dropped_iterations']} | {_ms(login['p95'])} | "
                f"{_ms(s['med'])} | {_ms(s['p95'])} | {_ms(s['p99'])} | {_ms(w['p95'])} | {_pct(r['errors_rate'])} |"
            )
        md.append(
            f"\n档位中位：达成 {agg['achieved_qps_median']} QPS，提交 P50 {_ms(agg['submit_p50_median_of_rounds'])}，"
            f"P95 {_ms(agg['submit_p95_median_of_rounds'])}，P99 {_ms(agg['submit_p99_median_of_rounds'])}，"
            f"最大错误率 {_pct(agg['max_errors_rate'])}"
        )
    md.append("\n## 已知发现")
    md.extend(f"- {x}" for x in report["known_findings"])
    md.append("")
    md_path = args.out / f"eval-load-{stamp}.md"
    md_path.write_text("\n".join(md), encoding="utf-8")

    print(f"[OK] 压测汇总：{len(rounds)} 轮 / {len(level_blocks)} 档")
    for block in level_blocks:
        agg = block["aggregate"]
        print(f"  - {block['target_qps']} QPS: 达成中位 {agg['achieved_qps_median']}，"
              f"提交 P50 {_ms(agg['submit_p50_median_of_rounds'])} / P95 {_ms(agg['submit_p95_median_of_rounds'])} / "
              f"P99 {_ms(agg['submit_p99_median_of_rounds'])}")
    print(f"  报告: {json_path}")
    print(f"  摘要: {md_path}")
    return 0


def _ms(v) -> str:
    return "—" if v is None else f"{v / 1000:.2f}s" if v > 1000 else f"{v:.0f}ms"


def _pct(v) -> str:
    return "—" if v is None else f"{v * 100:.2f}%"


if __name__ == "__main__":
    sys.exit(main())
