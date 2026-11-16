#!/usr/bin/env python
"""评测数据集校验器（主规范 §9 数据质量验收的可执行部分）。

用法（在 ai-interview-backend/ 下执行）：
    .venv/Scripts/python.exe scripts/dataset_validate.py            # 校验 + 报告
    .venv/Scripts/python.exe scripts/dataset_validate.py --write-manifest  # 另存 manifest.json

检查项：
1. JSONL 可解析、迷你 schema 校验（schemas/dataset_schemas.json）
2. 样本 ID 唯一、content_sha256 可复算
3. group_id 不跨 split（防训练/验证/测试泄漏）；trial 永不进 test
4. resume manifest.csv 与 gold.jsonl 样本集合一致、sample_path 文件存在且哈希一致
5. 脱敏启发式扫描（手机号/邮箱/身份证/长 token，*_sha256 字段豁免）
6. 输出 reports/validation-<UTC>.json（含 §9 清单逐项状态）
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATASETS = ROOT / "evaluation" / "datasets"
SCHEMAS_PATH = DATASETS / "schemas" / "dataset_schemas.json"
REPORTS_DIR = DATASETS / "reports"

TYPE_MAP = {
    "str": str,
    "int": int,
    "float": (int, float),
    "bool": bool,
    "list": list,
    "dict": dict,
}

PII_PATTERNS = {
    "phone": re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)"),
    "email": re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    "id_card": re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)"),
    # 长 token 启发式：≥40 位且同时含字母与数字才可疑，排除纯单词下划线标识符
    "long_token": re.compile(r"(?<![A-Za-z0-9])(?=[A-Za-z0-9_\-]*[A-Za-z])(?=[A-Za-z0-9_\-]*\d)[A-Za-z0-9_\-]{40,}(?![A-Za-z0-9])"),
}

# 各 schema 类型 -> 数据文件相对路径
DATA_FILES = {
    "resume_gold": "resume_parse/gold.jsonl",
    "assessment_pairs": "resume_parse/assessment_pairs.jsonl",
    "sessions": "interview_workflow/sessions.jsonl",
    "interruption_cases": "interview_workflow/interruption_cases.jsonl",
    "fallback_cases": "model_fallback_idempotency/fallback_cases.jsonl",
    "duplicate_cases": "model_fallback_idempotency/duplicate_cases.jsonl",
    "workload_manifest": "async_sse/workload_manifest.jsonl",
    "expected_events": "async_sse/expected_events.jsonl",
    "regression_manifest": "engineering_checks/regression_manifest.jsonl",
}


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def content_hash(row: dict) -> str:
    core = {k: v for k, v in row.items() if k not in ("content_sha256", "generated_at")}
    blob = json.dumps(core, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def file_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_jsonl(path: Path) -> tuple[list[dict], list[str]]:
    rows, errors = [], []
    if not path.exists():
        return rows, [f"文件不存在: {path}"]
    for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError as exc:
            errors.append(f"{path.name}:{lineno} JSON 解析失败: {exc}")
    return rows, errors


def check_field(name: str, spec: dict, value) -> list[str]:
    errs = []
    expected = spec.get("type")
    if expected in TYPE_MAP:
        if expected == "int" and isinstance(value, bool):
            errs.append(f"{name}: 期望 int，得到 bool")
        elif not isinstance(value, TYPE_MAP[expected]):
            errs.append(f"{name}: 期望 {expected}，得到 {type(value).__name__}")
    if "enum" in spec and value not in spec["enum"]:
        errs.append(f"{name}: 取值 {value!r} 不在枚举 {spec['enum']} 内")
    if "pattern" in spec and isinstance(value, str) and not re.match(spec["pattern"], value):
        errs.append(f"{name}: 值 {value!r} 不匹配 {spec['pattern']}")
    if spec.get("type") == "list" and spec.get("item_type") in TYPE_MAP:
        for i, item in enumerate(value):
            if not isinstance(item, TYPE_MAP[spec["item_type"]]):
                errs.append(f"{name}[{i}]: 期望 {spec['item_type']}，得到 {type(item).__name__}")
    return errs


def validate_rows(rows: list[dict], schema: dict, file_label: str, errors: list[str]) -> dict:
    seen_ids: set[str] = set()
    group_splits: dict[str, set[str]] = {}
    id_field = schema["id_field"]
    for idx, row in enumerate(rows, 1):
        prefix = f"{file_label}#{idx}"
        for fname, spec in schema["fields"].items():
            required = spec.get("required", True)
            if fname not in row:
                if required:
                    errors.append(f"{prefix}: 缺字段 {fname}")
                continue
            for err in check_field(f"{prefix}.{fname}", spec, row[fname]):
                errors.append(err)
        rid = row.get(id_field)
        if isinstance(rid, str):
            if rid in seen_ids:
                errors.append(f"{prefix}: ID 重复 {rid}")
            seen_ids.add(rid)
        group, split = row.get("group_id"), row.get("split")
        if isinstance(group, str) and isinstance(split, str):
            group_splits.setdefault(group, set()).add(split)
        if "content_sha256" in row and content_hash(row) != row["content_sha256"]:
            errors.append(f"{prefix}: content_sha256 复算不一致（{row.get(id_field)}）")
    leaked = {g: sorted(s) for g, s in group_splits.items() if len(s) > 1}
    for g, splits in leaked.items():
        errors.append(f"{file_label}: group_id {g} 跨 split {splits}（泄漏）")
    return {
        "rows": len(rows),
        "unique_ids": len(seen_ids),
        "groups": len(group_splits),
        "split_counts": {
            s: sum(1 for r in rows if r.get("split") == s)
            for s in ("trial", "dev", "val", "test")
        },
    }


def scan_pii(rows: list[dict], file_label: str, errors: list[str]) -> int:
    hits = 0
    for idx, row in enumerate(rows, 1):
        for key, value in row.items():
            if "sha256" in key:
                continue
            blob = json.dumps(value, ensure_ascii=False) if not isinstance(value, str) else value
            for name, pattern in PII_PATTERNS.items():
                if pattern.search(blob):
                    hits += 1
                    errors.append(f"{file_label}#{idx}.{key}: 疑似敏感信息命中 {name} 规则")
    return hits


def validate_resume_files(gold_rows: list[dict], errors: list[str]) -> dict:
    csv_path = DATASETS / "resume_parse" / "manifest.csv"
    csv_ids, csv_map = set(), {}
    if csv_path.exists():
        with csv_path.open(encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                csv_ids.add(row["sample_id"])
                csv_map[row["sample_id"]] = row
    else:
        errors.append("resume_parse/manifest.csv 不存在")
    gold_ids = {r.get("sample_id") for r in gold_rows}
    if csv_ids != gold_ids:
        errors.append(f"manifest.csv 与 gold.jsonl 样本集合不一致: csv={len(csv_ids)} gold={len(gold_ids)}")
    missing_files, hash_mismatch = 0, 0
    for row in gold_rows:
        rel = row.get("sample_path", "")
        path = DATASETS / rel if rel else None
        if not path or not path.exists():
            missing_files += 1
            errors.append(f"resume 样例文件缺失: {rel}")
            continue
        csv_row = csv_map.get(row.get("sample_id"))
        if csv_row and csv_row.get("source_sha256") and csv_row["source_sha256"] != file_sha(path):
            hash_mismatch += 1
            errors.append(f"resume 文件哈希不一致: {rel}")
    return {"csv_rows": len(csv_ids), "missing_files": missing_files, "hash_mismatch": hash_mismatch}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--write-manifest", action="store_true", help="输出 manifest.json")
    args = parser.parse_args()

    if not SCHEMAS_PATH.exists():
        print(f"[FAIL] schema 不存在: {SCHEMAS_PATH}")
        return 1
    schemas = json.loads(SCHEMAS_PATH.read_text(encoding="utf-8"))
    schemas = {k: v for k, v in schemas.items() if not k.startswith("_")}

    errors: list[str] = []
    stats: dict[str, dict] = {}
    file_hashes: list[dict] = []

    for stype, rel in DATA_FILES.items():
        schema = schemas.get(stype)
        if not schema:
            errors.append(f"schema 缺类型: {stype}")
            continue
        path = DATASETS / rel
        rows, load_errs = load_jsonl(path)
        errors.extend(load_errs)
        stats[stype] = validate_rows(rows, schema, stype, errors)
        scan_pii(rows, stype, errors)
        if path.exists():
            file_hashes.append({"path": rel, "sha256": file_sha(path), "rows": len(rows)})

    resume_stats = validate_resume_files(
        load_jsonl(DATASETS / DATA_FILES["resume_gold"])[0], errors,
    )

    total_rows = sum(s["rows"] for s in stats.values())
    report = {
        "generated_at": utc_now(),
        "dataset_version": "0.1.2-synthetic",
        "label_version": "0.1.0",
        "total_rows": total_rows,
        "stats": stats,
        "resume_files": resume_stats,
        "checklist": {
            "id_unique_and_hash_reproducible": not any("重复" in e or "复算" in e for e in errors),
            "source_license_synthetic_present": not any("缺字段 source_type" in e or "缺字段 license_ref" in e or "缺字段 synthetic" in e for e in errors),
            "schema_valid": not any("期望" in e or "缺字段" in e or "不匹配" in e or "不在枚举" in e for e in errors),
            "group_split_no_leakage": not any("跨 split" in e for e in errors),
            "desensitization_scan_pass": not any("疑似敏感信息" in e for e in errors),
            "resume_manifest_consistent": resume_stats["missing_files"] == 0 and resume_stats["hash_mismatch"] == 0,
        },
        "errors": errors,
        "note": "全部样本为程序合成（synthetic=true），仅用于链路/边界/压力覆盖与试标，不作为质量指标来源。",
    }

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    report_path = REPORTS_DIR / f"validation-{stamp}.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    if args.write_manifest:
        manifest = {
            "dataset_version": "0.1.2-synthetic",
            "label_version": "0.1.0",
            "generator": "dataset_gen_synthetic.py@0.1.0",
            "seed": 20261105,
            "built_at": utc_now(),
            "total_rows": total_rows,
            "counts": {k: v["rows"] for k, v in stats.items()},
            "split_counts": {k: v["split_counts"] for k, v in stats.items()},
            "group_counts": {k: v["groups"] for k, v in stats.items()},
            "files": file_hashes,
        }
        (DATASETS / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8",
        )
        print(f"[OK] manifest.json 已写出: {DATASETS / 'manifest.json'}")

    print(f"[{'FAIL' if errors else 'OK'}] 校验完成，共 {total_rows} 行，错误 {len(errors)} 条")
    for err in errors[:30]:
        print(f"  ! {err}")
    if len(errors) > 30:
        print(f"  ... 其余 {len(errors) - 30} 条见报告")
    print(f"  报告: {report_path}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
