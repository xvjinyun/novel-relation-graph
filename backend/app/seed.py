"""Deterministic acceptance seed data for the migrated persistence model.

This seed is intentionally separate from ``scripts/seed_demo_data.py``: the
demo dataset has six chapters and eight characters for the frontend, while
issue #11's acceptance requires exactly one work with three chapters and five
characters. It assumes the schema has already been created by Alembic.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import Chapter, Character, Relation, Work

ACCEPTANCE_SOURCE_URL = "https://example.org/public-domain/hongloumeng-acceptance"
ACCEPTANCE_TITLE = "红楼梦（迁移验收测试节选）"

CHAPTERS: tuple[tuple[int, str, str], ...] = (
    (
        1,
        "第一回 黛玉初进荣国府",
        "林黛玉初到荣国府，先拜见外祖母贾母，又与表兄贾宝玉相见。"
        "王熙凤笑着迎上前来，众人团聚一堂。",
    ),
    (
        2,
        "第二回 宝玉宝钗初相识",
        "贾宝玉在园中遇见薛宝钗，二人谈诗论画。林黛玉闻讯赶来，几人同坐，其乐融融。",
    ),
    (
        3,
        "第三回 贾母设宴赏花",
        "春日花开，贾母设宴请众人赏花。贾宝玉、林黛玉、薛宝钗、王熙凤依次入席，笑语不断。",
    ),
)

CHARACTERS: tuple[tuple[str, tuple[str, ...], int], ...] = (
    ("林黛玉", ("黛玉", "林妹妹"), 6),
    ("贾宝玉", ("宝玉",), 8),
    ("薛宝钗", ("宝钗",), 4),
    ("王熙凤", ("凤姐",), 3),
    ("贾母", ("老祖宗",), 2),
)

RELATIONS: tuple[tuple[str, str, int, float], ...] = (
    ("贾宝玉", "林黛玉", 4, 1.0),
    ("贾宝玉", "薛宝钗", 2, 0.5),
    ("贾宝玉", "王熙凤", 1, 0.25),
    ("林黛玉", "薛宝钗", 1, 0.25),
)


@dataclass(frozen=True)
class SeedSummary:
    """Counts written by the acceptance seed, useful for CLI output/tests."""

    work_id: int
    chapters: int
    characters: int
    relations: int


def _summary(work: Work) -> SeedSummary:
    return SeedSummary(
        work_id=work.id,
        chapters=len(work.chapters),
        characters=len(work.characters),
        relations=len(work.relations),
    )


def seed_acceptance(session: Session, *, reset: bool = False) -> SeedSummary:
    """Insert one three-chapter, five-character work and commit.

    The operation is idempotent for the acceptance fixture: calling it again
    without ``reset`` leaves the existing rows untouched. ``reset=True`` only
    replaces the seeded work identified by ``ACCEPTANCE_SOURCE_URL`` and does
    not delete unrelated works.
    """

    existing = session.scalar(select(Work).where(Work.source_url == ACCEPTANCE_SOURCE_URL))
    if existing is not None:
        if not reset:
            return _summary(existing)
        session.delete(existing)
        session.flush()

    work = Work(
        title=ACCEPTANCE_TITLE,
        author="曹雪芹（公版原著）",
        source_url=ACCEPTANCE_SOURCE_URL,
        license_note="公版测试节选，仅用于开发联调",
    )
    session.add(work)
    session.flush()

    characters: dict[str, Character] = {}
    for name, aliases, mention_count in CHARACTERS:
        row = Character(
            work_id=work.id,
            name=name,
            alias_list=list(aliases),
            mention_count=mention_count,
        )
        session.add(row)
        characters[name] = row
    session.flush()

    for chapter_no, title, content in CHAPTERS:
        session.add(Chapter(work_id=work.id, chapter_no=chapter_no, title=title, content=content))

    for name_a, name_b, weight, normalized_weight in RELATIONS:
        session.add(
            Relation(
                work_id=work.id,
                char_a=characters[name_a].id,
                char_b=characters[name_b].id,
                weight=weight,
                normalized_weight=normalized_weight,
            )
        )

    session.commit()
    return SeedSummary(
        work_id=work.id,
        chapters=len(CHAPTERS),
        characters=len(CHARACTERS),
        relations=len(RELATIONS),
    )
