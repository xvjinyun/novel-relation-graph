"""AI 结果缓存读写（避免同一章节/人物/问题重复调用大模型产生费用）。

表结构定义在 `app/models/entities.py`（与 ER 图、Alembic 迁移同源），本模块只负责读写：
- 缓存键包含 `PROMPT_VERSION`，提示词一改即自然失效，避免旧答案干扰新效果评估；
- 读不到或 payload 为空都视为未命中，调用方据此决定是否真正请求模型。
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import AiCache

__all__ = ["AiCache", "AiCacheStore"]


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
