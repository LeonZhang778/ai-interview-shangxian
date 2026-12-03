#!/usr/bin/env python
"""合成评测语料生成器 v0.1（全部样本 synthetic=true，程序生成，未经领域人员审核）。

用法（在 ai-interview-backend/ 下执行）：
    .venv/Scripts/python.exe scripts/dataset_gen_synthetic.py

语义：
- 固定随机种子 SEED=20261105，重复执行按种子重建 evaluation/datasets/ 下的生成物（幂等可复现）。
- 只写 evaluation/datasets/，不触碰 evaluation/ 既有回归集、阈值与评测脚本。
- 每条样本带来源/许可/生成方法/内容哈希/标签版本/数据集版本（主规范 §2.1）。
- 用途限于链路验证、异常/边界/压力覆盖与试标校准；禁止据此填报简历质量指标。
"""

from __future__ import annotations

import csv
import hashlib
import json
import random
import re
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATASETS = ROOT / "evaluation" / "datasets"

SEED = 20261105
DATASET_VERSION = "0.1.2-synthetic"
LABEL_VERSION = "0.1.1"
GENERATOR_ID = "dataset_gen_synthetic.py@0.1.0"
SOURCE_TYPE = "programmatic_generator"
LICENSE_REF = "project_internal_synthetic"

# split 按 group 序号确定性轮转（60/20/20），保证各 split 有覆盖且同组不跨 split
SPLIT_PATTERN = ["dev", "dev", "dev", "val", "test"]


def assign_split(group_id: str) -> str:
    """按 group_id 确定性切分，同组永不跨 split（防泄漏）。"""
    m = re.search(r"(\d+)$", group_id)
    ordinal = int(m.group(1)) if m else int(hashlib.sha256(group_id.encode("utf-8")).hexdigest()[:8], 16)
    return SPLIT_PATTERN[ordinal % 5]


# ---------------------------------------------------------------- 基础工具

def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def content_hash(row: dict) -> str:
    core = {k: v for k, v in row.items() if k not in ("content_sha256", "generated_at")}
    blob = json.dumps(core, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def file_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_jsonl(path: Path, rows: list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def base_row(group_id: str, split: str, extra: dict | None = None) -> dict:
    row = {
        "source_type": SOURCE_TYPE,
        "license_ref": LICENSE_REF,
        "synthetic": True,
        "split": split,
        "group_id": group_id,
        "dataset_version": DATASET_VERSION,
        "label_version": LABEL_VERSION,
        "generator": GENERATOR_ID,
        "generated_at": utc_now(),
    }
    if extra:
        row.update(extra)
    row["content_sha256"] = content_hash(row)
    return row


def fmt_date(year: int, month: int, style: str) -> str:
    if style == "dot":
        return f"{year}.{month:02d}"
    if style == "dash":
        return f"{year}-{month:02d}"
    if style == "cn":
        return f"{year}年{month}月"
    return f"{year}/{month:02d}"


# ---------------------------------------------------------------- 域 1：简历解析

SCHOOLS = ["示例理工大学", "示例科技大学", "某重点大学", "示例工业大学", "某理工学院", "示例信息大学"]
MAJORS = ["计算机科学与技术", "软件工程", "信息安全", "人工智能", "数据科学与大数据技术"]
DEGREES = ["本科", "硕士"]
COMPANIES = ["示例科技有限公司", "某互联网公司", "示例网络技术公司", "某创业团队", "示例数据服务公司"]
TITLES = ["后端开发工程师", "AI 应用开发工程师", "前端开发工程师", "测试开发工程师", "算法工程师"]
SKILL_POOL = [
    "Python", "FastAPI", "PostgreSQL", "Redis", "Docker", "Vue", "LangChain", "SQL",
    "Git", "Linux", "Kubernetes", "消息队列", "单元测试", "性能调优",
]
PROJECT_TITLES = ["智能问答系统", "数据同步平台", "在线评测服务", "内容审核工具", "报表可视化看板"]

PERSONAS = [
    {"tag": "在校生", "n_exp": 0, "n_proj": 1, "n_skill": 5, "date_style": "dot", "difficulty": "easy", "quirk": "none"},
    {"tag": "应届生", "n_exp": 1, "n_proj": 1, "n_skill": 6, "date_style": "dash", "difficulty": "easy", "quirk": "none"},
    {"tag": "工作3年", "n_exp": 1, "n_proj": 2, "n_skill": 7, "date_style": "cn", "difficulty": "medium", "quirk": "none"},
    {"tag": "工作多年", "n_exp": 2, "n_proj": 2, "n_skill": 8, "date_style": "dot", "difficulty": "medium", "quirk": "none"},
    {"tag": "项目多", "n_exp": 1, "n_proj": 3, "n_skill": 6, "date_style": "slash", "difficulty": "medium", "quirk": "none"},
    {"tag": "技能长", "n_exp": 1, "n_proj": 1, "n_skill": 12, "date_style": "dash", "difficulty": "easy", "quirk": "none"},
    {"tag": "日期混乱", "n_exp": 2, "n_proj": 1, "n_skill": 6, "date_style": "mixed", "difficulty": "hard", "quirk": "mixed_dates"},
    {"tag": "日期缺失", "n_exp": 1, "n_proj": 1, "n_skill": 5, "date_style": "dot", "difficulty": "hard", "quirk": "missing_dates"},
    {"tag": "否定措辞", "n_exp": 1, "n_proj": 2, "n_skill": 6, "date_style": "cn", "difficulty": "hard", "quirk": "negation"},
    {"tag": "易混淆", "n_exp": 2, "n_proj": 2, "n_skill": 8, "date_style": "mixed", "difficulty": "hard", "quirk": "ambiguity"},
]


def render_resume(idx: int, persona: dict, rng: random.Random) -> tuple[str, dict, str, str]:
    """返回 (正文, gold, file_type, layout)。gold 与正文逐行同源，evidence 为原文行。"""
    name = f"示例姓名-{idx:04d}"
    role = rng.choice(TITLES)
    style_pool = ["dot", "dash", "cn", "slash"] if persona["date_style"] == "mixed" else [persona["date_style"]]
    fmt = lambda y, m: fmt_date(y, m, rng.choice(style_pool))  # noqa: E731

    school = rng.choice(SCHOOLS)
    major = rng.choice(MAJORS)
    degree = rng.choice(DEGREES)
    edu_range = f"{fmt(2016, 9)}-{fmt(2020, 6)}" if persona["quirk"] != "missing_dates" else "absent"

    file_type = "md" if idx % 2 == 0 else "txt"
    layout = rng.choice(["single_column", "two_column", "table", "mixed"])

    lines: list[str] = []
    gold: dict = {
        "name_placeholder": name,
        "desired_role": role,
        "education": [],
        "experience": [],
        "projects": [],
        "skills": [],
    }

    if file_type == "md":
        lines.append(f"# 个人简历")
        lines.append("")
        lines.append(f"**姓名：**{name}")
        lines.append(f"**求职意向：**{role}")
        lines.append("")
        lines.append("## 教育经历")
    else:
        lines.append(f"姓名：{name}")
        lines.append(f"求职意向：{role}")
        lines.append("教育经历：")

    edu_line = f"{edu_range}  {school}  {major}  {degree}"
    if persona["quirk"] == "missing_dates":
        edu_line = f"{school}  {major}  {degree}（时间未标注）"
    lines.append(edu_line)
    gold["education"].append({
        "school": school, "degree": degree, "major": major,
        "date_range": None if persona["quirk"] == "missing_dates" else edu_range,
        "evidence": edu_line,
    })

    if file_type == "md":
        lines.append("")
        lines.append("## 任职经历")
    else:
        lines.append("任职经历：")

    for e in range(persona["n_exp"]):
        company = COMPANIES[(idx + e) % len(COMPANIES)]
        title = rng.choice(TITLES)
        y0 = 2020 + e * 2
        exp_range = f"{fmt(y0, 7)}-{fmt(y0 + 2, 6)}"
        if persona["quirk"] == "missing_dates":
            exp_range = "absent"
            head = f"{company}  {title}"
        else:
            head = f"{exp_range}  {company}  {title}"
        lines.append(head)
        bullet = "- 负责核心服务开发与维护，参与需求评审与上线保障。"
        if persona["quirk"] == "negation":
            bullet = "- 负责后端接口开发，但未深入参与底层框架设计。"
        if persona["quirk"] == "ambiguity":
            bullet = "- 精通分布式系统设计，熟悉多种中间件（表述程度待核实）。"
        lines.append(bullet)
        gold["experience"].append({
            "company": company, "title": title,
            "date_range": None if persona["quirk"] == "missing_dates" else exp_range,
            "bullets": [bullet.lstrip("- ").strip()],
            "evidence": head,
        })

    if file_type == "md":
        lines.append("")
        lines.append("## 项目经历")
    else:
        lines.append("项目经历：")

    for p in range(persona["n_proj"]):
        pname = PROJECT_TITLES[(idx + p) % len(PROJECT_TITLES)]
        prj_range = f"{fmt(2021 + p, 3)}-{fmt(2021 + p, 12)}" if persona["quirk"] != "missing_dates" else "absent"
        head = f"{pname}（{prj_range}）" if prj_range != "absent" else f"{pname}"
        desc = f"- {pname}：负责模块设计与实现，输出可复现的交付物。"
        lines.append(head)
        lines.append(desc)
        gold["projects"].append({
            "name": pname, "role": "核心开发", "date_range": None if prj_range == "absent" else prj_range,
            "description": desc.lstrip("- ").strip(), "evidence": head,
        })

    if file_type == "md":
        lines.append("")
        lines.append("## 技能")
    else:
        lines.append("技能：")

    skills = rng.sample(SKILL_POOL, min(persona["n_skill"], len(SKILL_POOL)))
    for s in skills:
        line = f"- {s}"
        lines.append(line)
        gold["skills"].append({"value": s, "evidence": line})

    return "\n".join(lines) + "\n", gold, file_type, layout


def gen_resume_parse() -> list[dict]:
    rows: list[dict] = []
    manifest_rows: list[dict] = []
    samples_dir = DATASETS / "resume_parse" / "samples"
    samples_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(f"{SEED}:resume")

    total = 70
    for i in range(1, total + 1):
        persona = PERSONAS[(i - 1) % len(PERSONAS)]
        text, gold, file_type, layout = render_resume(i, persona, rng)
        sample_id = f"resume-{i:06d}"
        group_id = f"resume-group-{(i - 1) // 2:04d}"  # 每 2 份同模板族，族内不跨 split
        split = "trial" if i <= 40 else assign_split(group_id)
        rel_path = f"resume_parse/samples/{sample_id}.{file_type}"
        file_path = DATASETS / "resume_parse" / "samples" / f"{sample_id}.{file_type}"
        file_path.write_text(text, encoding="utf-8")

        row = base_row(group_id, split, {
            "sample_id": sample_id,
            "file_type": file_type,
            "layout": layout,
            "is_scanned": False,
            "page_count": 1 + (i % 2),
            "sample_path": rel_path,
            "extraction_difficulty": persona["difficulty"],
            "difficulty_notes": f"persona={persona['tag']}; quirk={persona['quirk']}",
            "gold": gold,
            "annotator_ids": ["ann-01", "ann-02"] if split == "test" else ["ann-01"],
            "adjudicated": False,
        })
        rows.append(row)
        manifest_rows.append({
            "sample_id": sample_id,
            "file_path": rel_path,
            "file_type": file_type,
            "layout": layout,
            "is_scanned": "false",
            "page_count": str(row["page_count"]),
            "split": split,
            "group_id": group_id,
            "source_sha256": file_sha(file_path),
            "extraction_difficulty": persona["difficulty"],
            "synthetic": "true",
            "source_type": SOURCE_TYPE,
            "dataset_version": DATASET_VERSION,
            "generated_at": row["generated_at"],
        })

    write_jsonl(DATASETS / "resume_parse" / "gold.jsonl", rows)
    csv_path = DATASETS / "resume_parse" / "manifest.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(manifest_rows[0].keys()))
        writer.writeheader()
        writer.writerows(manifest_rows)
    return rows


def gen_assessment_pairs(resume_rows: list[dict]) -> list[dict]:
    rows: list[dict] = []
    rng = random.Random(f"{SEED}:pairs")
    families = ["后端开发", "AI 应用开发", "前端开发", "算法工程", "测试开发", "数据工程"]
    skills_by_family = {
        "后端开发": ["Python", "FastAPI", "PostgreSQL", "Redis"],
        "AI 应用开发": ["Python", "LangChain", "Prompt 工程", "向量检索"],
        "前端开发": ["Vue", "TypeScript", "CSS", "工程化"],
        "算法工程": ["Python", "机器学习", "数据处理", "模型评估"],
        "测试开发": ["自动化测试", "Python", "用例设计", "CI"],
        "数据工程": ["SQL", "数据仓库", "ETL", "Python"],
    }
    for i in range(1, 25):
        family = families[(i - 1) % len(families)]
        level = (i - 1) % 5  # 覆盖 0–4 全等级
        resume = resume_rows[(i * 3) % len(resume_rows)]
        must = skills_by_family[family][:3]
        pair_id = f"pair-{i:06d}"
        group_id = f"pair-group-{(i - 1) // 3:04d}"
        split = assign_split(group_id)
        evidence = [s["evidence"] for s in resume["gold"]["skills"][:2]]
        rows.append(base_row(group_id, split, {
            "pair_id": pair_id,
            "resume_sample_id": resume["sample_id"],
            "jd_source": "programmatic_jd_template",
            "jd_version": "jd-0.1",
            "job_family": family,
            "must_skills": must,
            "plus_skills": ["Docker", "Kubernetes"],
            "experience_requirement": ["无硬性要求", "1-3 年", "3 年以上", "应届可投", "5 年以上"][i % 5],
            "resume_evidence": evidence,
            "match_level": level,
            "match_reason": f"合成配对：目标等级 {level}（rubric 0-4），证据来自简历技能行。",
        }))
    write_jsonl(DATASETS / "resume_parse" / "assessment_pairs.jsonl", rows)
    return rows


# ---------------------------------------------------------------- 域 2：面试流程

NODES = ["load_context", "evaluate", "determine_next_step", "persist_interview_turn"]
ROLES = ["后端开发", "AI 应用开发", "前端开发", "测试开发", "算法工程"]
QUESTION_BANK = {
    "后端开发": ["请介绍一下你最有挑战的后端项目。", "数据库慢查询怎么排查？", "接口幂等如何保证？", "说说你对事务隔离级别的理解。"],
    "AI 应用开发": ["介绍一个你做过的 LLM 应用。", "Prompt 质量怎么评估？", "模型输出不稳定怎么处理？", "说说 RAG 的基本流程。"],
    "前端开发": ["介绍你做过的一个前端项目。", "首屏性能优化手段有哪些？", "组件状态管理怎么设计？", "说说你对构建产物体积的治理。"],
    "测试开发": ["你如何设计一个接口的测试用例？", "自动化测试怎么防假通过？", "说说你对测试分层的理解。", "线上问题怎么回溯？"],
    "算法工程": ["介绍一个你做过的算法项目。", "模型评估指标怎么选？", "数据不均衡怎么处理？", "说说你对过拟合的理解。"],
}
BEHAVIORS = ["normal", "short", "long", "skip", "empty", "correction", "off_topic", "followup", "exit_midway"]
BEHAVIOR_ANSWER = {
    "normal": "项目里我负责核心模块，先做需求拆解再定接口边界，上线后稳定性达标。",
    "short": "用过，效果可以。",
    "long": "这个问题我从三个层面回答：先说背景，我们的服务在高峰期有抖动；再说定位过程，我从链路追踪入手逐步缩小范围；最后说方案，通过限流与缓存改造把延迟压了下来，后续还补了监控。",
    "skip": "跳过。",
    "empty": "",
    "correction": "上一轮我说错了，纠正一下：那部分其实是同事负责的，我主要做的是数据侧。",
    "off_topic": "今天天气不错，我们聊聊别的吧。",
    "followup": "针对你刚才的追问，我的做法是先复现再定位，最后补回归用例。",
    "exit_midway": "我先到这里，谢谢。",
}
TERMINAL_BY_BEHAVIOR = {
    "exit_midway": "exited_midway",
    "skip": "all_skipped",
}


def gen_sessions() -> list[dict]:
    rows: list[dict] = []
    rng = random.Random(f"{SEED}:sessions")
    for i in range(1, 49):
        behavior = BEHAVIORS[(i - 1) % len(BEHAVIORS)]
        role = ROLES[(i - 1) % len(ROLES)]
        n_turns = 5 + (i % 6) if behavior != "exit_midway" else 3 + (i % 3)
        questions = QUESTION_BANK[role]
        turns = []
        for t in range(n_turns):
            q = questions[t % len(questions)]
            if t >= len(questions):
                q = f"追问：针对「{questions[t % len(questions)]}」再深入讲讲你的做法。"
            answer = BEHAVIOR_ANSWER[behavior]
            outcome = "continue"
            if t == n_turns - 1:
                outcome = "exit" if behavior == "exit_midway" else "last_question"
            turns.append({
                "question_index": t + 1,
                "question": q,
                "answer": answer,
                "expected_node": "evaluate",
                "expected_outcome": outcome,
            })
        terminal = TERMINAL_BY_BEHAVIOR.get(behavior, "last_question_done" if n_turns >= 5 else "completed")
        if behavior == "normal":
            terminal = "completed"
        trace = list(NODES) if terminal in ("completed", "last_question_done") else ["load_context", "evaluate"]
        case_id = f"flow-{i:06d}"
        group_id = f"session-group-{(i - 1) // 3:04d}"
        rows.append(base_row(group_id, assign_split(group_id), {
            "case_id": case_id,
            "session_id": f"session-{i:06d}",
            "target_role": role,
            "persona": f"persona-{(i % 5) + 1}",
            "behavior": behavior,
            "turns": turns,
            "expected_node_trace": trace,
            "expected_terminal_status": terminal,
        }))
    write_jsonl(DATASETS / "interview_workflow" / "sessions.jsonl", rows)
    return rows


def gen_interruptions() -> list[dict]:
    """中断/恢复场景。语义基线（2026-11-05 探针实测，见 reports/）：
    带输入同 thread_id 重进 = **整图重跑**（非断点续跑），恢复安全由幂等重放 + 唯一约束保证。
    - absorbed：模型故障被三级容错吸收，首跑即完成，无需恢复
    - full_rerun：中断后整图重跑至完成，禁止副作用重复（duplicate_message_insert 等）
    - deferred：本轮无忠实模拟（损坏检查点/版本不兼容等），待补
    """
    rows: list[dict] = []
    faults = ["model_timeout", "worker_restart", "redis_unavailable", "db_commit_fail", "client_disconnect_reconnect"]
    contexts = ["first_question", "mid_interview", "last_question"]
    n = 0
    for node in NODES:
        for fault in faults:
            for ctx in contexts[:2]:  # 4 节点 × 5 故障 × 2 上下文 = 40
                n += 1
                if fault == "model_timeout":
                    mode, terminal, reexec = "absorbed", "completed_with_fallback", []
                elif node == "persist_interview_turn" and fault in (
                    "worker_restart", "redis_unavailable", "client_disconnect_reconnect",
                ) and n % 2 == 0:
                    # persist_interview_turn 的 after_node 死亡 = 已提交后才崩：重试被服务层预检幂等短路，
                    # 不重跑节点（与 resume_when_completed 同语义，2026-11-05 回放实测）
                    mode, terminal, reexec = "full_rerun", "idempotent_rerun", []
                else:
                    mode, terminal, reexec = "full_rerun", "recovered_completed", list(NODES)
                case_id = f"int-{n:06d}"
                group_id = f"int-group-{n:04d}"
                rows.append(base_row(group_id, assign_split(group_id), {
                    "case_id": case_id,
                    "session_id": f"session-{(n % 48) + 1:06d}",
                    "target_role": ROLES[n % len(ROLES)],
                    "context": ctx,
                    "fault_injection": {
                        "node": node,
                        "type": fault,
                        "checkpoint_phase": "after_node" if n % 2 == 0 else "before_node",
                    },
                    "expected_node_trace": NODES,
                    "recovery_mode": mode,
                    "expected_reexecuted_nodes": reexec,
                    "forbidden_side_effects": ["duplicate_message_insert", "double_concurrency_slot"],
                    "expected_terminal_status": terminal,
                    "is_edge_case": False,
                }))

    edge_plan = {
        # 类型 → (recovery_mode, expected_terminal_status, expected_reexecuted_nodes)
        "checkpoint_missing": ("full_rerun", "recovered_completed", list(NODES)),
        "checkpoint_expired": ("full_rerun", "recovered_completed", list(NODES)),
        "history_empty": ("full_rerun", "recovered_completed", list(NODES)),
        "task_id_missing": ("full_rerun", "recovered_completed", list(NODES)),
        "resume_when_completed": ("short_circuit", "idempotent_rerun", []),
        "double_resume": ("full_rerun", "idempotent_rerun", list(NODES)),
        "question_index_overflow": ("full_rerun", "controlled_error", list(NODES)),
        "field_missing": ("full_rerun", "controlled_error", list(NODES)),
        "persist_interview_turn_partial_commit": ("full_rerun", "recovered_completed", list(NODES)),
        "message_dedup_conflict": ("full_rerun", "idempotent_rerun", list(NODES)),
        "checkpoint_version_incompatible": ("deferred", "deferred", []),
        "corrupt_checkpoint_json": ("deferred", "deferred", []),
        "partial_checkpoint_write": ("deferred", "deferred", []),
        "interview_cancelled": ("deferred", "deferred", []),
        "slot_released_conflict": ("deferred", "deferred", []),
        "redis_reconnect_after_drop": ("deferred", "deferred", []),
    }
    for et, (mode, terminal, reexec) in edge_plan.items():
        for ctx in contexts[:2]:  # 16 × 2 = 32 边界场景
            n += 1
            case_id = f"int-{n:06d}"
            group_id = f"int-edge-{et}"
            rows.append(base_row(group_id, assign_split(group_id), {
                "case_id": case_id,
                "session_id": f"session-{(n % 48) + 1:06d}",
                "target_role": ROLES[n % len(ROLES)],
                "context": ctx,
                "fault_injection": {
                    "node": NODES[n % len(NODES)],
                    "type": et,
                    "checkpoint_phase": "before_node",
                },
                "expected_node_trace": NODES,
                "recovery_mode": mode,
                "expected_reexecuted_nodes": reexec,
                "forbidden_side_effects": ["duplicate_message_insert", "double_concurrency_slot", "resurrect_cancelled_interview"],
                "expected_terminal_status": terminal,
                "is_edge_case": True,
            }))
    write_jsonl(DATASETS / "interview_workflow" / "interruption_cases.jsonl", rows)
    return rows


# ---------------------------------------------------------------- 域 3：降级与幂等

def gen_fallback() -> list[dict]:
    """降级场景。期望值对齐生产「三级容错」契约（附录 A 事实基线）：
    - backup：主模型失败 → AI_MODEL_FALLBACK 备用模型接替，对用户透明（AIService._chat）
    - rule：主备均失败 → evaluate_answer_with_fallback 降级 Level 2（pre_score）/ Level 3（兜底 5.0）
    - none：错误上抛（generate_question / report 语义待接口层回放，本轮 deferred）
    """
    rows: list[dict] = []
    n = 0

    def add(group_id: str, extra: dict) -> None:
        nonlocal n
        n += 1
        rows.append(base_row(group_id, assign_split(group_id), {"case_id": f"fb-{n:06d}", **extra}))

    # A：模型路径故障、备用模型健康 → 主备切换
    model_faults = [
        "primary_timeout", "rate_limit_429", "http_5xx", "connection_error", "empty_response",
        "invalid_json", "missing_json_field", "stream_interrupted_mid_response",
        "response_language_mismatch",
    ]
    for fault in model_faults:
        add(f"fb-group-backup-{fault}", {
            "fault_type": fault,
            "context": "evaluate",
            "probe_answer": "请评估这句技术回答。",
            "expected_call_order": ["primary", "backup"],
            "max_retries": 2,
            "timeout_ms": 30000,
            "expected_fallback_level": "backup",
            "expected_detail": {
                "switched_to": "AI_MODEL_FALLBACK",
                "user_visible": "正常评估结果（模型级降级对用户透明）",
            },
            "user_visible_result": "正常评估结果（模型级降级对用户透明）",
            "error_category": fault,
            "replay_scope": "replay_fallback",
        })

    # B：主备均失败 / 规则兜底 → Level 2/3（probe_answer 决定落点）
    probes = [
        ("honest_skip", "不知道", {"fallback_level": 2, "skip_type": "honest_skip",
                                   "feedback": "AI 暂时不可用，已使用基础评分。坦诚说会不会被重罚。"}),
        ("empty", "", {"fallback_level": 2, "skip_type": "empty",
                       "feedback": "AI 暂时不可用，已使用基础评分。"}),
        ("partial_attempt", "不太清楚，但我觉得应该是先复现再定位。", {"fallback_level": 2, "skip_type": "partial_attempt",
                                              "feedback": "AI 暂时不可用，已使用基础评分。"}),
        ("normal_long", "这个问题我从三个层面回答：先说背景，服务高峰期有抖动；再说定位过程，"
                        "我从链路追踪入手逐步缩小范围；最后说方案，通过限流与缓存改造把延迟压了下来。",
         {"fallback_level": 3, "skip_type": None,
          "feedback": "评估服务暂时不可用，请稍后查看详细反馈。"}),
    ]
    rule_faults = ["backup_failed", "rule_fallback_insufficient_input", "all_models_unavailable"]
    for fault in rule_faults:
        for probe_name, probe_answer, expected in probes:
            add(f"fb-group-rule-{fault}", {
                "fault_type": fault,
                "context": "evaluate",
                "probe_answer": probe_answer,
                "probe_name": probe_name,
                "expected_call_order": ["primary", "backup", "rule_fallback"],
                "max_retries": 2,
                "timeout_ms": 30000,
                "expected_fallback_level": "rule",
                "expected_detail": expected,
                "user_visible_result": expected["feedback"],
                "error_category": fault,
                "replay_scope": "replay_fallback",
            })

    # C：generate_question / report 语义待接口层回放，本轮 deferred
    deferred_faults = model_faults + rule_faults
    for ctx in ("generate_question", "report"):
        for fault in deferred_faults:
            add(f"fb-group-deferred-{ctx}", {
                "fault_type": fault,
                "context": ctx,
                "probe_answer": "",
                "expected_call_order": ["primary", "backup", "rule_fallback"],
                "max_retries": 2,
                "timeout_ms": 30000,
                "expected_fallback_level": "none",
                "expected_detail": {"note": "错误上抛语义待接口层回放验证"},
                "user_visible_result": "接口返回失败（错误上抛，不静默吞错）",
                "error_category": fault,
                "replay_scope": "deferred",
            })

    write_jsonl(DATASETS / "model_fallback_idempotency" / "fallback_cases.jsonl", rows)
    return rows


def gen_duplicates() -> list[dict]:
    rows: list[dict] = []
    modes = ["serial_retry", "burst_same_key", "concurrent_race", "lost_response_retry", "conflict_then_query"]
    n = 0
    for i in range(1, 37):
        n += 1
        mode = modes[(i - 1) % len(modes)]
        repeats = 2 + (i % 9)
        seq = [
            {
                "order": k + 1, "mode": mode,
                "concurrency_group": f"cg-{i:04d}",
                "delay_ms": (k * 50) if mode != "concurrent_race" else 0,
                "answer": "这是重复提交回放用的同一份回答内容，长度足够走正常评分路径。",
            }
            for k in range(repeats)
        ]
        case_id = f"dup-{n:06d}"
        group_id = f"dup-group-{(i - 1) // 3:04d}"
        rows.append(base_row(group_id, assign_split(group_id), {
            "case_id": case_id,
            "idempotency_key": f"idem-{i:06d}",
            "interview_id": f"iv-{(i % 20) + 1:06d}",
            "question_index": (i % 3),
            "request_sequence": seq,
            "expected_model_calls": 1,
            "expected_unique_records": 1,
            "response_semantics": "重复请求返回既有结果，不重复落库；成功后串行重试不重复调用模型。",
            "is_negative": False,
        }))
    for i in range(1, 7):  # 负例：不同业务键不得误判为重复（每请求独立 key）
        n += 1
        case_id = f"dup-{n:06d}"
        group_id = f"dup-neg-{i:02d}"
        rows.append(base_row(group_id, assign_split(group_id), {
            "case_id": case_id,
            "idempotency_key": f"idem-neg-{i:06d}",
            "interview_id": f"iv-neg-{i:06d}",
            "question_index": 0,
            "request_sequence": [
                {"order": 1, "mode": "serial_retry", "concurrency_group": f"cg-neg-{i:02d}",
                 "delay_ms": 10, "answer": f"负例回答-{i}-A：不同业务键的独立提交内容。",
                 "interview_id": f"iv-neg-{i:06d}-a", "question_index": 0},
                {"order": 2, "mode": "serial_retry", "concurrency_group": f"cg-neg-{i:02d}",
                 "delay_ms": 10, "answer": f"负例回答-{i}-B：不同业务键的独立提交内容。",
                 "interview_id": f"iv-neg-{i:06d}-b", "question_index": 0},
            ],
            "expected_model_calls": 2,
            "expected_unique_records": 2,
            "response_semantics": "业务键不同，必须各自独立处理，不得去重。",
            "is_negative": True,
        }))
    write_jsonl(DATASETS / "model_fallback_idempotency" / "duplicate_cases.jsonl", rows)
    return rows


# ---------------------------------------------------------------- 域 4：异步与 SSE

def gen_workloads() -> list[dict]:
    rows: list[dict] = []
    tasks = ["resume_parse", "interview_report", "media_convert", "image_generation"]
    buckets = ["edge_short", "p50", "p90", "p99", "edge_long"]
    n = 0
    for task in tasks:
        for b in buckets:
            for v in range(1, 3):  # 4 × 5 × 2 − 4 = 36（首任务少一个变体）
                n += 1
                if n > 36:
                    break
                payload_desc = f"{{\"task\":\"{task}\",\"bucket\":\"{b}\",\"variant\":{v}}}"
                payload_sha = hashlib.sha256(payload_desc.encode("utf-8")).hexdigest()
                case_id = f"wl-{n:06d}"
                group_id = f"wl-group-{task}-{b}"
                rows.append(base_row(group_id, assign_split(group_id), {
                    "case_id": case_id,
                    "target_task": task,
                    "length_bucket": b,
                    "payload_sha256": payload_sha,
                    "payload_summary": f"{task} / {b} / variant {v}（合成负载，非真实流量分位）",
                    "expected_terminal_state": "completed",
                    "output_event_schema_ref": "async_sse/expected_events.jsonl",
                    "target_qps": {"edge_short": 20, "p50": 20, "p90": 10, "p99": 5, "edge_long": 5}[b],
                }))
    write_jsonl(DATASETS / "async_sse" / "workload_manifest.jsonl", rows)
    return rows


def gen_expected_events() -> list[dict]:
    """SSE 事件场景。每个场景 4 个去重变体（chunk 数 / 空片段 / 错误码 / 行为不同），
    params.behavior 为回放夹具行为：success / graph_raise / result_error / deferred。
    """
    rows: list[dict] = []

    def seq_success(chunk_count: int, has_empty: bool, extra_tail: list | None = None) -> list:
        seq = []
        for i in range(chunk_count):
            note = "空片段" if has_empty and i == 0 else f"token-{i}"
            seq.append({"event": "chunk", "note": note})
        seq.extend(extra_tail or [{"event": "done"}])
        return seq

    def seq_error(chunk_count: int, has_empty: bool, error_code: str) -> list:
        seq = [
            {"event": "chunk", "note": "空片段" if has_empty and i == 0 else f"token-{i}"}
            for i in range(chunk_count)
        ]
        seq.append({"event": "error", "note": error_code})
        return seq

    scenarios: list[tuple] = [
        ("normal_streaming", "done", [
            (seq_success(1, False), {"chunk_count": 1, "has_empty_fragment": False, "behavior": "success", "error_code": None}),
            (seq_success(2, True), {"chunk_count": 2, "has_empty_fragment": True, "behavior": "success", "error_code": None}),
            (seq_success(3, False), {"chunk_count": 3, "has_empty_fragment": False, "behavior": "success", "error_code": None}),
            (seq_success(5, True), {"chunk_count": 5, "has_empty_fragment": True, "behavior": "success", "error_code": None}),
        ], ["事件顺序保持", "done 携带终态标记"]),
        ("empty_fragment", "done", [
            (seq_success(1, True), {"chunk_count": 1, "has_empty_fragment": True, "behavior": "success", "error_code": None}),
            (seq_success(2, True), {"chunk_count": 2, "has_empty_fragment": True, "behavior": "success", "error_code": None}),
            (seq_success(4, True), {"chunk_count": 4, "has_empty_fragment": True, "behavior": "success", "error_code": None}),
            (seq_success(6, True), {"chunk_count": 6, "has_empty_fragment": True, "behavior": "success", "error_code": None}),
        ], ["空片段不中断流", "客户端不渲染空块"]),
        ("multibyte_split", "done", [
            (seq_success(1, False), {"chunk_count": 1, "has_empty_fragment": False, "behavior": "success", "error_code": None, "note": "中文多字节拆分"}),
            (seq_success(2, False), {"chunk_count": 2, "has_empty_fragment": False, "behavior": "success", "error_code": None, "note": "中文多字节拆分"}),
            (seq_success(3, False), {"chunk_count": 3, "has_empty_fragment": False, "behavior": "success", "error_code": None, "note": "中文多字节拆分"}),
            (seq_success(4, False), {"chunk_count": 4, "has_empty_fragment": False, "behavior": "success", "error_code": None, "note": "中文多字节拆分"}),
        ], ["多字节字符跨 chunk 拼接正确", "不出现乱码"]),
        ("generation_failure", "error", [
            (seq_error(0, False, "E_MODEL_FAIL"), {"chunk_count": 0, "has_empty_fragment": False, "behavior": "result_error", "error_code": "E_MODEL_FAIL"}),
            (seq_error(1, False, "E_MODEL_FAIL"), {"chunk_count": 1, "has_empty_fragment": False, "behavior": "result_error", "error_code": "E_MODEL_FAIL"}),
            (seq_error(2, True, "E_INVALID_JSON"), {"chunk_count": 2, "has_empty_fragment": True, "behavior": "result_error", "error_code": "E_INVALID_JSON"}),
            (seq_error(3, False, "E_EMPTY_RESPONSE"), {"chunk_count": 3, "has_empty_fragment": False, "behavior": "result_error", "error_code": "E_EMPTY_RESPONSE"}),
        ], ["error 结构含 code 与 message", "UI 退出思考态"]),
        ("worker_timeout", "error", [
            (seq_error(0, False, "E_TIMEOUT"), {"chunk_count": 0, "has_empty_fragment": False, "behavior": "graph_raise", "error_code": "E_TIMEOUT"}),
            (seq_error(1, False, "E_TIMEOUT"), {"chunk_count": 1, "has_empty_fragment": False, "behavior": "graph_raise", "error_code": "E_TIMEOUT"}),
            (seq_error(2, False, "E_WORKER_CRASH"), {"chunk_count": 2, "has_empty_fragment": False, "behavior": "graph_raise", "error_code": "E_WORKER_CRASH"}),
            (seq_error(3, True, "E_WORKER_CRASH"), {"chunk_count": 3, "has_empty_fragment": True, "behavior": "graph_raise", "error_code": "E_WORKER_CRASH"}),
        ], ["超时错误可识别", "半成品清理"]),
        ("client_disconnect_reconnect", "recovered", [
            ([{"event": "chunk", "note": "token-0"}, {"event": "disconnect"}, {"event": "reconnect"}, {"event": "done"}],
             {"chunk_count": 1, "has_empty_fragment": False, "behavior": "deferred", "error_code": None}),
            ([{"event": "chunk", "note": "token-0"}, {"event": "chunk", "note": "token-1"}, {"event": "disconnect"}, {"event": "reconnect"}, {"event": "done"}],
             {"chunk_count": 2, "has_empty_fragment": False, "behavior": "deferred", "error_code": None}),
            ([{"event": "chunk", "note": "token-0"}, {"event": "disconnect"}, {"event": "reconnect"}, {"event": "chunk", "note": "token-1"}, {"event": "done"}],
             {"chunk_count": 1, "has_empty_fragment": False, "behavior": "deferred", "error_code": None}),
            ([{"event": "disconnect"}, {"event": "reconnect"}, {"event": "done"}],
             {"chunk_count": 0, "has_empty_fragment": False, "behavior": "deferred", "error_code": None}),
        ], ["重连后从持久化恢复状态", "资源无泄漏"]),
        ("report_later_ready", "report_pending", [
            ([{"event": "done", "note": "报告异步生成"}, {"event": "report_pending"}, {"event": "report_ready"}],
             {"chunk_count": 1, "has_empty_fragment": False, "behavior": "success_report_pending", "error_code": None}),
            ([{"event": "chunk", "note": "token-0"}, {"event": "done", "note": "报告异步生成"}, {"event": "report_pending"}, {"event": "report_ready"}],
             {"chunk_count": 2, "has_empty_fragment": False, "behavior": "success_report_pending", "error_code": None}),
            ([{"event": "done", "note": "报告异步生成"}, {"event": "report_pending"}, {"event": "report_ready"}],
             {"chunk_count": 3, "has_empty_fragment": True, "behavior": "success_report_pending", "error_code": None}),
            ([{"event": "chunk", "note": "token-0"}, {"event": "chunk", "note": "token-1"}, {"event": "done", "note": "报告异步生成"}, {"event": "report_pending"}, {"event": "report_ready"}],
             {"chunk_count": 5, "has_empty_fragment": True, "behavior": "success_report_pending", "error_code": None}),
        ], ["status=completed 不等于报告可读", "report_status 判定"]),
        ("error_then_terminal", "error", [
            (seq_error(0, False, "E_FIRST_PACKET"), {"chunk_count": 0, "has_empty_fragment": False, "behavior": "graph_raise", "error_code": "E_FIRST_PACKET"}),
            (seq_error(1, False, "E_FIRST_PACKET"), {"chunk_count": 1, "has_empty_fragment": False, "behavior": "graph_raise", "error_code": "E_FIRST_PACKET"}),
            (seq_error(2, False, "E_STREAM_LOST"), {"chunk_count": 2, "has_empty_fragment": False, "behavior": "result_error", "error_code": "E_STREAM_LOST"}),
            (seq_error(3, False, "E_STREAM_LOST"), {"chunk_count": 3, "has_empty_fragment": True, "behavior": "result_error", "error_code": "E_STREAM_LOST"}),
        ], ["必须有终态", "不得卡在思考态"]),
    ]

    n = 0
    for name, terminal, variants, assertions in scenarios:
        group_id = f"sse-group-{name}"
        for seq, params in variants:
            n += 1
            numbered = [dict(item, order=k + 1) for k, item in enumerate(seq)]
            rows.append(base_row(group_id, assign_split(group_id), {
                "case_id": f"sse-{n:05d}",
                "scenario": name,
                "params": params,
                "expected_event_sequence": numbered,
                "expected_terminal_state": terminal,
                "assertions": assertions,
            }))
    write_jsonl(DATASETS / "async_sse" / "expected_events.jsonl", rows)
    return rows


# ---------------------------------------------------------------- 域 5：回归索引

def gen_regression(resume_rows, sessions, interruptions, fallbacks, duplicates, workloads, events) -> list[dict]:
    rows: list[dict] = []
    refs = [
        ("resume_parse", "resume_parse/eval_resume_accuracy.py + scripts/eval_parse_success.py",
         [r["sample_id"] for r in resume_rows[:4]]),
        ("evaluation_quality", "scripts/eval_gate.py（生产代码直调评分门禁）",
         ["resume-000001"]),
        ("interview_workflow", "tests/test_interview_graph_flow.py",
         [s["case_id"] for s in sessions[:4]]),
        ("interview_workflow", "tests/test_interview_checkpoint.py（Redis Checkpoint 恢复）",
         [c["case_id"] for c in interruptions if c["is_edge_case"]][:4]),
        ("model_fallback_idempotency", "tests/test_interview_graph_flow.py + DB 唯一约束并发测试（待建）",
         [d["case_id"] for d in duplicates[:4]]),
        ("model_fallback_idempotency", "fallback 降级链 pytest（待建）",
         [f["case_id"] for f in fallbacks[:4]]),
        ("async_sse", "SSE 终态断言 pytest（待建）",
         [e["case_id"] for e in events[:4]]),
        ("async_sse", "tests/test_resume_async_tasks.py",
         [w["case_id"] for w in workloads[:4]]),
    ]
    for i, (domain, target, ids) in enumerate(refs, start=1):
        group_id = f"reg-group-{domain}"
        rows.append(base_row(group_id, assign_split(group_id), {
            "regression_id": f"reg-{i:04d}",
            "domain": domain,
            "sample_ids": ids,
            "assertion_target": target,
            "note": "回归索引指向合成样本，仅作链路验证锚点。",
        }))
    write_jsonl(DATASETS / "engineering_checks" / "regression_manifest.jsonl", rows)
    return rows


# ---------------------------------------------------------------- 主流程

def main() -> None:
    resume_rows = gen_resume_parse()
    gen_assessment_pairs(resume_rows)
    sessions = gen_sessions()
    interruptions = gen_interruptions()
    fallbacks = gen_fallback()
    duplicates = gen_duplicates()
    workloads = gen_workloads()
    events = gen_expected_events()
    gen_regression(resume_rows, sessions, interruptions, fallbacks, duplicates, workloads, events)

    counts = {
        "resume_gold": len(resume_rows),
        "sessions": len(sessions),
        "interruption_cases": len(interruptions),
        "fallback_cases": len(fallbacks),
        "duplicate_cases": len(duplicates),
        "workload_manifest": len(workloads),
        "expected_events": len(events),
    }
    print("[OK] 合成语料生成完成：")
    for k, v in counts.items():
        print(f"  - {k}: {v} 行")
    print(f"  输出目录: {DATASETS}")
    print("  提示：运行 scripts/dataset_validate.py 做校验并生成 manifest.json")


if __name__ == "__main__":
    main()
