#!/usr/bin/env python
"""压测用户种子：批量创建带「已完成简历」的测试用户，供 k6_smoke.js 登录制场景使用。

用法（在 ai-interview-backend/ 下，环境变量指到测试库）：
    .venv/Scripts/python.exe scripts/load_seed_users.py --count 200 --out <seed_map.json>

产出 seed_map.json：[{"email":..., "password":..., "resume_id":...}, ...]，幂等（已存在用户复用）。
仅用于压测测试库，禁止指向生产。
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ.setdefault("POSTGRES_HOST", "127.0.0.1")
os.environ.setdefault("POSTGRES_PORT", "5434")
os.environ.setdefault("POSTGRES_USER", "eval")
os.environ.setdefault("POSTGRES_PASSWORD", "eval")
os.environ.setdefault("POSTGRES_DB", "ai_eval")

PASSWORD = "LoadTest123!"


async def amain(count: int, out: Path) -> None:
    from sqlalchemy import select
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from app.core.config import settings
    from app.models.resume import Resume
    from app.models.user import User

    url = (f"postgresql+asyncpg://{settings.POSTGRES_USER}:{settings.POSTGRES_PASSWORD}"
           f"@{settings.POSTGRES_HOST}:{settings.POSTGRES_PORT}/{settings.POSTGRES_DB}")
    engine = create_async_engine(url)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    mapping = []
    async with session_factory() as db:
        hashed = User.get_password_hash(PASSWORD)
        for i in range(count):
            email = f"load-{i}@loadtest.dev"
            user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
            if user is None:
                user = User(email=email, hashed_password=hashed, is_active=True, is_verified=True)
                db.add(user)
                await db.flush()
                resume = Resume(
                    user_id=user.id,
                    file_url=f"load/{i}.txt",
                    file_name="load-resume.txt",
                    target_position="压测岗位",
                    status="completed",
                    parsed_content="{}",
                )
                db.add(resume)
                await db.flush()
                resume_id = resume.id
            else:
                resume = (await db.execute(
                    select(Resume).where(Resume.user_id == user.id).limit(1)
                )).scalars().first()
                resume_id = resume.id if resume else None
            mapping.append({"email": email, "password": PASSWORD, "resume_id": resume_id})
        await db.commit()

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(mapping, ensure_ascii=False), encoding="utf-8")
    print(f"[OK] seeded {len(mapping)} users → {out}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=200)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    asyncio.run(amain(args.count, args.out))


if __name__ == "__main__":
    main()
