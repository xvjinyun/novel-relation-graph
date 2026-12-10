"""接口层配置（环境变量解析）。"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field

from app.ai.config import LLMSettings

DEFAULT_DATABASE_URL = "sqlite:///./novel_graph_dev.db"
DEFAULT_CORS_ORIGINS = ("http://localhost:5173", "http://127.0.0.1:5173")
DEFAULT_GRAPH_NODE_LIMIT = 200


def _split(value: str | None, fallback: tuple[str, ...]) -> tuple[str, ...]:
    if not value:
        return fallback
    items = tuple(item.strip() for item in value.split(",") if item.strip())
    return items or fallback


@dataclass(frozen=True)
class AppSettings:
    """服务层运行参数。全部来自环境变量，便于 CI 与本地演示切换。"""

    database_url: str = DEFAULT_DATABASE_URL
    cors_origins: tuple[str, ...] = field(default_factory=lambda: DEFAULT_CORS_ORIGINS)
    graph_node_limit: int = DEFAULT_GRAPH_NODE_LIMIT
    llm: LLMSettings = field(default_factory=LLMSettings.from_env)

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> AppSettings:
        env = os.environ if env is None else env
        try:
            node_limit = int(env.get("GRAPH_NODE_LIMIT") or DEFAULT_GRAPH_NODE_LIMIT)
        except ValueError:
            node_limit = DEFAULT_GRAPH_NODE_LIMIT
        return cls(
            database_url=env.get("DATABASE_URL") or DEFAULT_DATABASE_URL,
            cors_origins=_split(env.get("CORS_ORIGINS"), DEFAULT_CORS_ORIGINS),
            graph_node_limit=max(1, node_limit),
        )
