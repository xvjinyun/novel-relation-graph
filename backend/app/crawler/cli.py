from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from pathlib import Path

from app.crawler.adapters import create_adapter, find_site_config, load_site_configs
from app.crawler.collector import Collector, CrawlStats, SiteUnreachable
from app.crawler.fetch import Fetcher
from app.crawler.settings import CrawlerSettings
from app.crawler.store import CrawlRecordStore, CrawlRunStore, SqlChapterStore
from app.crawler.transport import HttpTransport, RequestsTransport
from app.db import init_db, make_engine, make_session_factory
from app.search_index import ChapterIndexer, ElasticsearchIndexer

DEFAULT_DB_URL = "sqlite:///data/novel_graph.db"

EXIT_OK = 0
EXIT_WORK_FAILED = 1
EXIT_UNREACHABLE = 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.crawler.cli",
        description="按站点配置采集公版小说文本并入库（robots 校验 + 限速 + 清洗 + 增量去重）",
    )
    parser.add_argument("--site", required=True, help="站点名称，对应配置文件中 sites[].name")
    parser.add_argument("--config", default="config/sites.json", help="站点配置文件路径")
    parser.add_argument("--work-url", default=None, help="只采集该作品详情页 URL")
    parser.add_argument("--limit", type=int, default=None, help="最多采集多少部作品")
    parser.add_argument(
        "--db",
        default=None,
        help=f"数据库 URL，默认取 DATABASE_URL，否则 {DEFAULT_DB_URL}",
    )
    parser.add_argument("--progress-every", type=int, default=20, help="每采集多少章输出一次进度")
    parser.add_argument(
        "--force",
        action="store_true",
        help="忽略采集指纹，强制重采并覆盖已入库章节内容",
    )
    return parser


def _ensure_sqlite_dir(db_url: str) -> None:
    prefix = "sqlite:///"
    if not db_url.startswith(prefix) or ":memory:" in db_url:
        return
    path = Path(db_url[len(prefix) :])
    if path.parent and str(path.parent) not in {"", "."}:
        path.parent.mkdir(parents=True, exist_ok=True)


def run(
    args: argparse.Namespace,
    *,
    transport: HttpTransport | None = None,
    logger: logging.Logger | None = None,
    indexer: ChapterIndexer | None = None,
) -> tuple[int, CrawlStats | None]:
    log = logger or logging.getLogger("app.crawler.cli")
    settings = CrawlerSettings.from_env()
    try:
        configs = load_site_configs(args.config)
        site = find_site_config(configs, args.site)
    except (OSError, ValueError, KeyError) as exc:
        log.error("站点配置加载失败：%s", exc)
        return EXIT_UNREACHABLE, None

    db_url = args.db or os.environ.get("DATABASE_URL") or DEFAULT_DB_URL
    _ensure_sqlite_dir(db_url)
    owned_indexer = None
    if indexer is None:
        owned_indexer = ElasticsearchIndexer.from_env()
        indexer = owned_indexer
    engine = make_engine(db_url)
    init_db(engine)
    session_factory = make_session_factory(engine)
    client = transport or RequestsTransport(
        user_agent=settings.user_agent, timeout=settings.timeout_seconds
    )
    fetcher = Fetcher(client, settings=settings, logger=log)
    try:
        with session_factory() as session:
            collector = Collector(
                fetcher,
                create_adapter(site),
                SqlChapterStore(session, indexer=indexer, logger=log),
                records=CrawlRecordStore(session),
                runs=CrawlRunStore(session),
                force=args.force,
                site_name=site.name,
                logger=log,
                progress_every=args.progress_every,
            )
            stats = collector.collect(limit=args.limit, only_url=args.work_url)
            session.commit()
    except SiteUnreachable as exc:
        log.error("%s", exc)
        return EXIT_UNREACHABLE, None
    finally:
        fetcher.close()
        if owned_indexer is not None:
            owned_indexer.close()
        engine.dispose()

    print(json.dumps(stats.as_dict(), ensure_ascii=False))
    log.info(
        "采集完成：作品 %s 部，新增章节 %s，跳过 %s，失败 %s",
        stats.works,
        stats.chapters_added,
        stats.chapters_skipped,
        stats.chapters_failed,
    )
    return (EXIT_OK if stats.works_failed == 0 else EXIT_WORK_FAILED), stats


def main(argv: list[str] | None = None, *, transport: HttpTransport | None = None) -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    args = build_parser().parse_args(argv)
    code, _ = run(args, transport=transport)
    return code


if __name__ == "__main__":
    sys.exit(main())
