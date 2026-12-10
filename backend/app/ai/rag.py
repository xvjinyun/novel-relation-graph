"""RAG 问答编排（#19）：检索 → 组装证据 → 生成 → 引用校验。

关键设计：
- **先检索后生成**：没有证据时直接返回「未找到依据」，不调用大模型（不产生费用、不幻觉）。
- **引用校验**：答案必须带 `[E编号]`，后端解析后回传 `citations`，
  使「答案与原文证据一致」成为可检查的字段，而不是靠人工读一遍。
- **模型不可用**：抛 LLMUnavailable，接口层返回 503，前端只在问答区域降级。
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.ai.client import LLMClient
from app.ai.prompts import NO_EVIDENCE_ANSWER, RAG_SYSTEM, build_rag_prompt
from app.api.retrieval import Evidence, SearchService

MAX_QUESTION_CHARS = 300
CITATION_PATTERN = re.compile(r"\[E(\d+)\]")
NO_EVIDENCE_HINTS = ("未找到", "无法给出有依据", "信息不足")


class InvalidQuestion(ValueError):
    """问题为空或过长，接口层转 400。"""


@dataclass(frozen=True)
class RagResult:
    answer: str
    found: bool
    evidence: list[Evidence]
    citations: list[int]
    source: str
    degraded: bool
    model: str | None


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

        prompt = build_rag_prompt(
            normalized, [(item.label, item.snippet) for item in search.evidence]
        )
        text = self.client.chat(prompt, system=RAG_SYSTEM, temperature=0.1).strip()
        citations = self._parse_citations(text, len(search.evidence))
        # 模型明确表示证据不足时，统一收敛为固定答复，避免留一段「半编造」的话
        found = not any(hint in text for hint in NO_EVIDENCE_HINTS)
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
        )

    @staticmethod
    def _parse_citations(text: str, evidence_count: int) -> list[int]:
        indexes = {int(match) for match in CITATION_PATTERN.findall(text)}
        return sorted(index for index in indexes if 1 <= index <= evidence_count)
