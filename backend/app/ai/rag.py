"""RAG 问答编排（#19）：检索 → 组装证据 → 生成 → 引用校验。

关键设计：
- **先检索后生成**：没有证据时直接返回「未找到依据」，不调用大模型（不产生费用、不幻觉）。
- **引用校验**：答案必须带 `[E编号]`，后端解析后回传 `citations`，
  使「答案与原文证据一致」成为可检查的字段，而不是靠人工读一遍。
  `found` 以**能否解析到有效引用编号**为唯一判据——不能靠「未找到」子串，
  否则正常答案里出现「书中未找到……」就会被整段替换、引用一起作废。
- **结果缓存**：与摘要共用 `ai_cache`，键含问题摘要、top_k 与 `PROMPT_VERSION`，
  同一个问题问两遍只计费一次；命中时仍重新检索，保证引用编号与当前证据对得上。
- **模型不可用**：抛 LLMUnavailable，接口层返回 503，前端只在问答区域降级。
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.ai.cache import AiCacheStore
from app.ai.client import LLMClient
from app.ai.prompts import NO_EVIDENCE_ANSWER, PROMPT_VERSION, RAG_SYSTEM, build_rag_prompt
from app.api.retrieval import Evidence, SearchService

MAX_QUESTION_CHARS = 300
CITATION_PATTERN = re.compile(r"\[E(\d+)\]")
QA_CACHE_KIND = "qa"


class InvalidQuestion(ValueError):
    """问题为空或过长，接口层转 400。"""


def question_cache_key(work_id: int, question: str, top_k: int) -> str:
    """缓存键：问题先做 sha256 摘要，避免把整段问句塞进主键。"""

    digest = hashlib.sha256(question.encode("utf-8")).hexdigest()[:24]
    return f"qa:{work_id}:{top_k}:{PROMPT_VERSION}:{digest}"


@dataclass(frozen=True)
class RagResult:
    answer: str
    found: bool
    evidence: list[Evidence]
    citations: list[int]
    source: str
    degraded: bool
    model: str | None
    cached: bool = False


class RagService:
    def __init__(self, client: LLMClient, search_service: SearchService):
        self.client = client
        self.search_service = search_service

    def answer(
        self, session: Session, work_id: int, question: str, *, top_k: int = 4
    ) -> RagResult:
        normalized = (question or "").strip()
        if not normalized:
            raise InvalidQuestion("问题不能为空")
        if len(normalized) > MAX_QUESTION_CHARS:
            raise InvalidQuestion(f"问题过长（上限 {MAX_QUESTION_CHARS} 字）")

        search = self.search_service.search(session, work_id, normalized, top_k)
        if not search.evidence:
            return RagResult(
                answer=NO_EVIDENCE_ANSWER,
                found=False,
                evidence=[],
                citations=[],
                source=search.source,
                degraded=search.degraded,
                model=None,
            )

        cache = AiCacheStore(session)
        key = question_cache_key(work_id, normalized, top_k)
        cached = cache.get_payload(key)
        if cached and cached.get("text"):
            text = cached["text"]
            used_cache = True
        else:
            prompt = build_rag_prompt(
                normalized, [(item.label, item.snippet) for item in search.evidence]
            )
            text = self.client.chat(prompt, system=RAG_SYSTEM, temperature=0.1).strip()
            used_cache = False
            cache.put(key, QA_CACHE_KIND, {"text": text}, model=self.client.settings.model)

        citations = self._parse_citations(text, len(search.evidence))
        # 主判据：能解析到落在证据范围内的 [E编号] 才算「有依据」
        found = bool(citations)
        if not found:
            text = NO_EVIDENCE_ANSWER
        return RagResult(
            answer=text,
            found=found,
            evidence=search.evidence,
            citations=citations,
            source=search.source,
            degraded=search.degraded,
            model=self.client.settings.model,
            cached=used_cache,
        )

    @staticmethod
    def _parse_citations(text: str, evidence_count: int) -> list[int]:
        indexes = {int(match) for match in CITATION_PATTERN.findall(text)}
        return sorted(index for index in indexes if 1 <= index <= evidence_count)
