"""Rebuild Elasticsearch chapter documents from the relational database.

Run from ``backend/`` after configuring ES_HOST/ES_PORT/ES_INDEX or passing
``--es-url``. Uses DATABASE_URL for the source database (or --database-url).
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.api.settings import AppSettings  # noqa: E402
from app.db import make_engine, make_session_factory  # noqa: E402
from app.search_index import ElasticsearchIndexer, SearchIndexError  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    settings = AppSettings.from_env()
    parser = argparse.ArgumentParser(description="从数据库重建 Elasticsearch 章节索引")
    parser.add_argument("--es-url", default=settings.es_url or "http://localhost:9200")
    parser.add_argument("--index", default=settings.es_index)
    parser.add_argument(
        "--database-url",
        default=os.environ.get("DATABASE_URL") or settings.database_url,
    )
    parser.add_argument("--work-id", type=int, default=None, help="只重建指定作品")
    args = parser.parse_args(argv)

    engine = make_engine(args.database_url)
    try:
        with ElasticsearchIndexer(args.es_url, args.index) as indexer:
            with make_session_factory(engine)() as session:
                count = indexer.reindex_chapters(session, work_id=args.work_id)
    except SearchIndexError as exc:
        print(f"重建索引失败：{exc}", file=sys.stderr)
        return 1
    finally:
        engine.dispose()
    print(f"已重建 {count} 个章节文档 -> {args.es_url}/{args.index}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
