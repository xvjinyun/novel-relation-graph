"""Insert the acceptance dataset into a database already migrated by Alembic.

Usage (from ``backend/``)::

    alembic upgrade head
    python scripts/seed_acceptance.py
    python scripts/seed_acceptance.py --reset

The default database matches ``alembic.ini``. Override it with
``--database-url`` or the ``DATABASE_URL`` environment variable.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.db import make_engine, make_session_factory  # noqa: E402
from app.seed import seed_acceptance  # noqa: E402

DEFAULT_DATABASE_URL = os.environ.get("DATABASE_URL") or "sqlite:///./novel_graph_dev.db"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="写入 #11 验收种子数据（1 作品 / 3 章 / 5 人物）")
    parser.add_argument("--database-url", default=DEFAULT_DATABASE_URL)
    parser.add_argument(
        "--reset",
        action="store_true",
        help="只重建由本验收种子写入的作品，不影响其它作品",
    )
    args = parser.parse_args(argv)

    engine = make_engine(args.database_url)
    factory = make_session_factory(engine)
    try:
        with factory() as session:
            summary = seed_acceptance(session, reset=args.reset)
    finally:
        engine.dispose()

    print(
        f"验收种子已写入：work_id={summary.work_id}，"
        f"{summary.chapters} 章，{summary.characters} 人物，{summary.relations} 条关系"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
