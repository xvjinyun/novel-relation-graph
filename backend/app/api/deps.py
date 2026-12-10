"""FastAPI 依赖项。"""

from __future__ import annotations

from collections.abc import Iterator

from fastapi import Request
from sqlalchemy.orm import Session


def get_session(request: Request) -> Iterator[Session]:
    """按请求取出会话；会话工厂由 create_app 注入到 app.state。"""

    factory = request.app.state.session_factory
    session: Session = factory()
    try:
        yield session
    finally:
        session.close()
