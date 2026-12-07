from __future__ import annotations

from sqlalchemy import JSON, Boolean, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Work(Base):
    __tablename__ = "work"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(255))
    author: Mapped[str | None] = mapped_column(String(255), default=None)
    source_url: Mapped[str | None] = mapped_column(String(1024), unique=True, default=None)
    license_note: Mapped[str | None] = mapped_column(String(512), default=None)

    chapters: Mapped[list[Chapter]] = relationship(
        back_populates="work", cascade="all, delete-orphan"
    )
    characters: Mapped[list[Character]] = relationship(
        back_populates="work", cascade="all, delete-orphan"
    )
    relations: Mapped[list[Relation]] = relationship(
        back_populates="work", cascade="all, delete-orphan"
    )


class Chapter(Base):
    __tablename__ = "chapter"
    __table_args__ = (UniqueConstraint("work_id", "chapter_no", name="uq_chapter_work_no"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    work_id: Mapped[int] = mapped_column(ForeignKey("work.id"), index=True)
    chapter_no: Mapped[int] = mapped_column(Integer)
    title: Mapped[str | None] = mapped_column(String(255), default=None)
    content: Mapped[str] = mapped_column(Text, default="")

    work: Mapped[Work] = relationship(back_populates="chapters")
    sentiment: Mapped[Sentiment | None] = relationship(
        back_populates="chapter", uselist=False, cascade="all, delete-orphan"
    )


class Character(Base):
    __tablename__ = "character"
    __table_args__ = (UniqueConstraint("work_id", "name", name="uq_character_work_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    work_id: Mapped[int] = mapped_column(ForeignKey("work.id"), index=True)
    name: Mapped[str] = mapped_column(String(128))
    alias_list: Mapped[list[str]] = mapped_column(JSON, default=list)
    mention_count: Mapped[int] = mapped_column(Integer, default=0)

    work: Mapped[Work] = relationship(back_populates="characters")


class CharacterAlias(Base):
    __tablename__ = "character_alias"
    __table_args__ = (UniqueConstraint("work_id", "alias", name="uq_alias_work_alias"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    work_id: Mapped[int] = mapped_column(ForeignKey("work.id"), index=True)
    main_name: Mapped[str] = mapped_column(String(128), index=True)
    alias: Mapped[str] = mapped_column(String(128))
    source: Mapped[str] = mapped_column(String(16), default="auto")
    confirmed: Mapped[bool] = mapped_column(Boolean, default=False)


class Relation(Base):
    __tablename__ = "relation"
    __table_args__ = (
        UniqueConstraint("work_id", "char_a", "char_b", name="uq_relation_work_pair"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    work_id: Mapped[int] = mapped_column(ForeignKey("work.id"), index=True)
    char_a: Mapped[int] = mapped_column(ForeignKey("character.id"))
    char_b: Mapped[int] = mapped_column(ForeignKey("character.id"))
    weight: Mapped[int] = mapped_column(Integer, default=0)
    normalized_weight: Mapped[float] = mapped_column(Float, default=0.0)

    work: Mapped[Work] = relationship(back_populates="relations")


class Sentiment(Base):
    __tablename__ = "sentiment"
    __table_args__ = (UniqueConstraint("chapter_id", name="uq_sentiment_chapter"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    chapter_id: Mapped[int] = mapped_column(ForeignKey("chapter.id"), index=True)
    score: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(16), default="ok")

    chapter: Mapped[Chapter] = relationship(back_populates="sentiment")
