"""大模型接入层（#18 章节摘要与人物小传、#19 RAG 问答）。

对外只暴露 AiService；底层 LLMClient 负责鉴权、超时、限流与重试，
AiCacheStore 负责结果落库缓存，避免同一章节重复计费。
"""

from app.ai.cache import AiCache, AiCacheStore
from app.ai.client import LLMClient, LLMError, LLMNotConfigured, LLMUnavailable
from app.ai.config import LLMSettings
from app.ai.service import AiService

__all__ = [
    "AiCache",
    "AiCacheStore",
    "AiService",
    "LLMClient",
    "LLMError",
    "LLMNotConfigured",
    "LLMUnavailable",
    "LLMSettings",
]
