"""FastAPI 依赖项。"""

from __future__ import annotations

from collections.abc import Iterator

from fastapi import Request
from sqlalchemy.orm import Session


def get_session(request: Request) -> Iterator[Session]:
    """按请求取出会话；会话工厂由 create_app 注入到 app.state。

    只读请求也会提交一次空事务（无副作用），写操作（如 AI 结果缓存）依赖这次提交落库；
    抛异常时回滚，避免半途失败留下脏数据。
    """

    factory = request.app.state.session_factory
    session: Session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
