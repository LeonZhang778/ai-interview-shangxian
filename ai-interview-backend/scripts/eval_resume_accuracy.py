"""简历结构化抽取：字段级准确率评测（合成标注集）。

真值由脚本确定性生成（不是模型标注），再交给真实 LLM 抽取，最后逐字段比对。
这样 ground truth 与裁判分离，结果不构成循环论证，可以作为简历数字的支撑。

用法（工作目录 ai-interview-backend）：
    .venv/Scripts/python.exe scripts/eval_resume_accuracy.py --rounds 20
    .venv/Scripts/python.exe scripts/eval_resume_accuracy.py --dry-run   # 只造样本，不调模型

注意：
- 会真实调用 LLM（默认 qwen 通道），需要 AI_QWEN_API_KEY，有少量费用。
- 没有 key 时脚本会直接退出并提示，不会伪造任何数字。
"""
from __future__ import annotations

import argparse
import asyncio
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

SURNAMES = ["张", "李", "王", "刘", "陈", "杨", "赵", "黄", "周", "吴"]
GIVEN = ["伟", "芳", "娜", "敏", "静", "磊", "洋", "勇", "艳", "杰", "涛", "明"]
SCHOOLS = ["华中科技大学", "西安电子科技大学", "南京理工大学", "杭州电子科技大学", "合肥工业大学"]
DEGREES = ["本科", "硕士"]
SKILLS = [
    "Python", "FastAPI", "MySQL", "PostgreSQL", "Redis", "Celery",
    "Docker", "Git", "Linux", "SQLAlchemy", "RabbitMQ", "Nginx",
]
COMPANIES = ["云启科技", "数联网络", "智源信息", "星海数据", "恒通软件"]
POSITIONS = ["Python 后端开发", "后端开发工程师", "服务端开发"]
PROJECTS = ["订单中心", "用户画像平台", "消息推送系统", "数据同步服务", "报表导出模块"]


def build_truth(seed: int) -> dict:
    rnd = random.Random(seed)
    skills = rnd.sample(SKILLS, 5)
    return {
        "name": rnd.choice(SURNAMES) + rnd.choice(GIVEN),
        "school": rnd.choice(SCHOOLS),
        "degree": rnd.choice(DEGREES),
        "skills": skills,
        "company": rnd.choice(COMPANIES),
        "position": rnd.choice(POSITIONS),
        "project": rnd.choice(PROJECTS),
    }


def render_resume(t: dict) -> str:
    return (
        f"{t['name']}\n"
        f"求职意向：后端开发工程师\n\n"
        f"教育经历\n"
        f"2019.09-2023.06  {t['school']}  计算机科学与技术  {t['degree']}\n\n"
        f"专业技能\n"
        f"{'、'.join(t['skills'])}\n\n"
        f"工作经历\n"
        f"2023.07-2024.06  {t['company']}  {t['position']}\n"
        f"负责业务接口开发与性能优化。\n\n"
        f"项目经历\n"
        f"{t['project']}：负责核心模块设计与实现，支撑日均十万级请求。\n"
    )


def judge(truth: dict, parsed: dict) -> dict:
    """逐字段判定，返回 {field: 0/1}。"""

    def norm(s) -> str:
        return str(s or "").replace(" ", "").replace("\u3000", "").strip()

    def as_text(v) -> str:
        if isinstance(v, list):
            return " ".join(str(x) for x in v)
        return str(v or "")

    skills_got = parsed.get("skills") or []
    if isinstance(skills_got, str):
        skills_got = [s.strip() for s in skills_got.replace("，", ",").split(",") if s.strip()]
    got_join = norm(" ".join(str(s) for s in skills_got))
    hit = sum(1 for s in truth["skills"] if norm(s).lower() in got_join.lower())
    skills_recall = hit / len(truth["skills"])

    return {
        "name": int(norm(truth["name"]) in norm(parsed.get("name"))),
        "education": int(norm(truth["school"]) in norm(as_text(parsed.get("education")))),
        "skills": int(skills_recall >= 0.8),
        "experience": int(norm(truth["company"]) in norm(as_text(parsed.get("experience")))),
        "projects": int(norm(truth["project"]) in norm(as_text(parsed.get("projects")))),
        "summary": int(bool(norm(parsed.get("summary")))),
        "_skills_recall": round(skills_recall, 3),
    }


async def run(rounds: int, dry_run: bool) -> dict:
    samples = [build_truth(1000 + i) for i in range(rounds)]

    if dry_run:
        return {"mode": "dry-run", "rounds": rounds, "sample": samples[0],
                "text_preview": render_resume(samples[0])}

    from app.core.config import settings

    if not (settings.AI_QWEN_API_KEY or settings.AI_API_KEY):
        raise SystemExit(
            "未检测到 AI_QWEN_API_KEY / AI_API_KEY，无法评测。\n"
            "请在 ai-interview-backend/.env 配置后重试；本脚本不会生成假数据。"
        )

    from app.prompts.interview import RESUME_PARSE_PROMPT
    from app.services.client.ai_service import AIService

    per_field = {k: 0 for k in ("name", "education", "skills", "experience", "projects", "summary")}
    details = []
    total_points = rounds * len(per_field)

    for idx, truth in enumerate(samples, 1):
        text = render_resume(truth)
        messages = [
            {"role": "system", "content": RESUME_PARSE_PROMPT["system"]},
            {"role": "user", "content": RESUME_PARSE_PROMPT["user"].format(resume_text=text)},
        ]
        try:
            raw = await AIService._chat(messages, temperature=0.3, provider="qwen")
            parsed = AIService._extract_json(raw)
        except Exception as exc:  # noqa: BLE001
            details.append({"index": idx, "error": str(exc)[:200]})
            continue

        verdict = judge(truth, parsed or {})
        for k in per_field:
            per_field[k] += verdict[k]
        details.append({"index": idx, "truth": truth, "verdict": verdict})
        print(f"[{idx}/{rounds}] {truth['name']} -> {sum(verdict[k] for k in per_field)}/6", flush=True)

    ok = sum(per_field.values())
    return {
        "mode": "llm",
        "rounds": rounds,
        "field_accuracy": {k: round(v / rounds, 3) for k, v in per_field.items()},
        "overall_field_accuracy": round(ok / total_points, 3) if total_points else 0.0,
        "details": details,
    }


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass

    parser = argparse.ArgumentParser()
    parser.add_argument("--rounds", type=int, default=20)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--out", default="evaluation/resume_accuracy.json")
    args = parser.parse_args()

    result = asyncio.run(run(args.rounds, args.dry_run))
    out_path = ROOT / args.out
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    if result.get("mode") == "llm":
        print("\n字段级准确率：")
        for k, v in result["field_accuracy"].items():
            print(f"  {k:12s} {v:.1%}")
        print(f"  整体         {result['overall_field_accuracy']:.1%}")
    print(f"\n结果已写入 {out_path}")


if __name__ == "__main__":
    main()
