"""initial schema

Creates the complete persistence model used by the crawler, analysis, API and
AI layers: nine domain tables plus Alembic's own version table.

Revision ID: 20261220_0001
Revises:
Create Date: 2026-12-21 00:06:48.506769
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "20261220_0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create all tables, indexes and constraints from the ORM metadata."""
    op.create_table(
        "work",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("author", sa.String(length=255), nullable=True),
        sa.Column("source_url", sa.String(length=512), nullable=True),
        sa.Column("license_note", sa.String(length=512), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("source_url"),
    )

    op.create_table(
        "chapter",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("work_id", sa.Integer(), nullable=False),
        sa.Column("chapter_no", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=True),
        sa.Column("content", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["work_id"], ["work.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("work_id", "chapter_no", name="uq_chapter_work_no"),
    )
    op.create_index("ix_chapter_work_id", "chapter", ["work_id"], unique=False)

    op.create_table(
        "character",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("work_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("alias_list", sa.JSON(), nullable=False),
        sa.Column("mention_count", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["work_id"], ["work.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("work_id", "name", name="uq_character_work_name"),
    )
    op.create_index("ix_character_work_id", "character", ["work_id"], unique=False)

    op.create_table(
        "character_alias",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("work_id", sa.Integer(), nullable=False),
        sa.Column("main_name", sa.String(length=128), nullable=False),
        sa.Column("alias", sa.String(length=128), nullable=False),
        sa.Column("source", sa.String(length=16), nullable=False),
        sa.Column("confirmed", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(["work_id"], ["work.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("work_id", "alias", name="uq_alias_work_alias"),
    )
    op.create_index("ix_character_alias_main_name", "character_alias", ["main_name"], unique=False)
    op.create_index("ix_character_alias_work_id", "character_alias", ["work_id"], unique=False)

    op.create_table(
        "relation",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("work_id", sa.Integer(), nullable=False),
        sa.Column("char_a", sa.Integer(), nullable=False),
        sa.Column("char_b", sa.Integer(), nullable=False),
        sa.Column("weight", sa.Integer(), nullable=False),
        sa.Column("normalized_weight", sa.Float(), nullable=False),
        sa.ForeignKeyConstraint(["char_a"], ["character.id"]),
        sa.ForeignKeyConstraint(["char_b"], ["character.id"]),
        sa.ForeignKeyConstraint(["work_id"], ["work.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("work_id", "char_a", "char_b", name="uq_relation_work_pair"),
    )
    op.create_index("ix_relation_work_id", "relation", ["work_id"], unique=False)

    op.create_table(
        "sentiment",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("chapter_id", sa.Integer(), nullable=False),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.ForeignKeyConstraint(["chapter_id"], ["chapter.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("chapter_id", name="uq_sentiment_chapter"),
    )
    op.create_index("ix_sentiment_chapter_id", "sentiment", ["chapter_id"], unique=False)

    op.create_table(
        "crawl_record",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("url_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("url", sa.String(length=1024), nullable=False),
        sa.Column("work_id", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("crawled_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["work_id"], ["work.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_crawl_record_url_fingerprint",
        "crawl_record",
        ["url_fingerprint"],
        unique=True,
    )

    op.create_table(
        "crawl_run",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("site", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("stats", sa.JSON(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_crawl_run_site", "crawl_run", ["site"], unique=False)

    op.create_table(
        "ai_cache",
        sa.Column("key", sa.String(length=160), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("model", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("key"),
    )


def downgrade() -> None:
    """Drop every domain table created by this revision."""
    op.drop_table("ai_cache")

    op.drop_index("ix_crawl_run_site", table_name="crawl_run")
    op.drop_table("crawl_run")

    op.drop_index("ix_crawl_record_url_fingerprint", table_name="crawl_record")
    op.drop_table("crawl_record")

    op.drop_index("ix_sentiment_chapter_id", table_name="sentiment")
    op.drop_table("sentiment")

    op.drop_index("ix_relation_work_id", table_name="relation")
    op.drop_table("relation")

    op.drop_index("ix_character_alias_work_id", table_name="character_alias")
    op.drop_index("ix_character_alias_main_name", table_name="character_alias")
    op.drop_table("character_alias")

    op.drop_index("ix_character_work_id", table_name="character")
    op.drop_table("character")

    op.drop_index("ix_chapter_work_id", table_name="chapter")
    op.drop_table("chapter")

    op.drop_table("work")
