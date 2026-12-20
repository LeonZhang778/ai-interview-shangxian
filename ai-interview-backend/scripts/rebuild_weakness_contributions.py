"""Rebuild one user's report-derived weakness contributions from source interviews."""
import argparse
import asyncio
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.infrastructure.database.session import async_session  # noqa: E402
from app.modules.interview.weakness import weakness_service  # noqa: E402


async def rebuild(user_id: int) -> dict[str, int]:
    async with async_session() as db:
        return await weakness_service.rebuild_for_user(db, user_id)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--user-id", required=True, type=int)
    parser.add_argument(
        "--apply", action="store_true",
        help="required acknowledgement: replace this user's contribution rows atomically",
    )
    args = parser.parse_args()
    if not args.apply:
        parser.error("rebuild writes the selected user's contribution rows; pass --apply to proceed")
    result = asyncio.run(rebuild(args.user_id))
    print(f"Rebuilt user {args.user_id}: {result['reports']} reports, "
          f"{result['contributions']} keyword contributions")


if __name__ == "__main__":
    main()
