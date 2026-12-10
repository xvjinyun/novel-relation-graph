"""AI 结果缓存（避免同一章节/人物重复调用大模型产生费用）。

缓存键包含提示词版本号，提示词一改即自然失效，避免旧答案干扰新效果评估。
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import JSON, DateTime, String, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.models.entities import Base


class AiCache(Base):
    __tablename__ = "ai_cache"

    key: Mapped[str] = mapped_column(String(160), primary_key=True)
    kind: Mapped[str] = mapped_column(String(32), default="summary")
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    model: Mapped[str | None] = mapped_column(String(64), default=None)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )


class AiCacheStore:
    """基于数据库的缓存读写。测试可用内存 SQLite，生产复用 MySQL。"""

    def __init__(self, session: Session):
        self.session = session

    def get(self, key: str) -> AiCache | None:
        return self.session.scalar(select(AiCache).where(AiCache.key == key))

    def get_payload(self, key: str) -> dict | None:
        row = self.get(key)
        return dict(row.payload) if row is not None and row.payload else None

    def put(self, key: str, kind: str, payload: dict, model: str | None = None) -> AiCache:
        row = self.get(key)
        if row is None:
            row = AiCache(key=key, kind=kind, payload=payload, model=model)
            self.session.add(row)
        else:
            row.kind = kind
            row.payload = payload
            row.model = model
        self.session.flush()
        return row
