"""检索环节（RAG 的证据来源）。

#14（Elasticsearch 全文检索）尚未落地时，使用数据库关键词检索作为**降级实现**：
它对小体量语料效果可用、零外部依赖、CI 可离线跑。ES 就绪后只需替换 `SearchService`
的默认检索器，`app/ai/rag.py` 与前端均无需改动。

降级语义：
- `source="db"`：未配置 ES，走数据库检索（正常路径，不算降级）；
- `source="es"`：命中 Elasticsearch；
- `degraded=True`：配置了 ES 但调用失败，已回退数据库并标记降级（响应里会带上标记）。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Protocol

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import Chapter

SNIPPET_RADIUS = 60
MIN_SCORE = 2


@dataclass(frozen=True)
class Evidence:
    chapter_no: int
    chapter_title: str | None
    snippet: str
    score: int

    @property
    def label(self) -> str:
        title = f" {self.chapter_title}" if self.chapter_title else ""
        return f"第 {self.chapter_no} 章{title}"


@dataclass(frozen=True)
class SearchResult:
    evidence: list[Evidence]
    source: str
    degraded: bool = False


class Retriever(Protocol):
    def search(self, session: Session, work_id: int, query: str, top_k: int) -> SearchResult: ...


def query_terms(query: str) -> list[str]:
    """把中文问题切成 2 字片段作为检索词；去除重复与空白。"""

    cleaned = re.sub(r"[\s，。？！、；：,.?!;:（）()「」“”\"']+", "", query or "")
    if len(cleaned) < 2:
        return [cleaned] if cleaned else []
    return sorted({cleaned[index : index + 2] for index in range(len(cleaned) - 1)})


def build_snippet(text: str, terms: list[str], radius: int = SNIPPET_RADIUS) -> str:
    """截取命中词附近的片段，用于前端高亮与溯源。"""

    position = -1
    hit = ""
    for term in terms:
        index = text.find(term)
        if index >= 0 and (position < 0 or index < position):
            position, hit = index, term
    if position < 0:
        return text[: radius * 2]
    start = max(0, position - radius)
    end = min(len(text), position + len(hit) + radius)
    snippet = text[start:end].strip()
    return ("……" if start > 0 else "") + snippet + ("……" if end < len(text) else "")


def _chapter_no(value: object) -> int | None:
    """ES 的 chapter_no 可能是字符串、缺失或脏值：只有正整数才可用于跳转。"""

    try:
        parsed = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return parsed if parsed > 0 else None


class DbKeywordRetriever:
    """数据库关键词检索（#14 的降级实现）。"""

    def __init__(self, min_score: int = MIN_SCORE):
        self.min_score = min_score

    def search(self, session: Session, work_id: int, query: str, top_k: int) -> SearchResult:
        terms = query_terms(query)
        chapters = list(
            session.scalars(
                select(Chapter).where(Chapter.work_id == work_id).order_by(Chapter.chapter_no)
            )
        )
        scored: list[tuple[int, Chapter]] = []
        for chapter in chapters:
            text = chapter.content or ""
            score = sum(text.count(term) for term in terms)
            if score >= self.min_score:
                scored.append((score, chapter))

        scored.sort(key=lambda item: (-item[0], item[1].chapter_no))
        evidence = [
            Evidence(
                chapter_no=chapter.chapter_no,
                chapter_title=chapter.title,
                snippet=build_snippet(chapter.content or "", terms),
                score=score,
            )
            for score, chapter in scored[:top_k]
        ]
        return SearchResult(evidence=evidence, source="db")


class ElasticsearchRetriever:
    """Elasticsearch 检索（#14 就绪后启用；失败自动回退数据库）。"""

    def __init__(
        self,
        es_url: str,
        index: str = "novel_chapters",
        *,
        http_client: httpx.Client | None = None,
        fallback: Retriever | None = None,
    ):
        self.es_url = es_url.rstrip("/")
        self.index = index
        self._http = http_client
        self._fallback = fallback or DbKeywordRetriever()

    def search(self, session: Session, work_id: int, query: str, top_k: int) -> SearchResult:
        payload = {
            "size": top_k,
            "query": {
                "bool": {
                    "filter": [{"term": {"work_id": work_id}}],
                    "must": [{"match": {"content": query}}],
                }
            },
            "highlight": {"fields": {"content": {"fragment_size": 120, "number_of_fragments": 1}}},
        }
        client = self._http or httpx.Client(timeout=3.0)
        try:
            response = client.post(f"{self.es_url}/{self.index}/_search", json=payload)
            response.raise_for_status()
            hits = response.json().get("hits", {}).get("hits", [])
        except (httpx.HTTPError, ValueError):
            result = self._fallback.search(session, work_id, query, top_k)
            return SearchResult(evidence=result.evidence, source="db", degraded=True)

        evidence: list[Evidence] = []
        for hit in hits:
            source = hit.get("_source", {})
            chapter_no = _chapter_no(source.get("chapter_no"))
            # 缺章节号的命中无法跳转到正文，返回给前端只会显示「第 0 章」并跳进 404，
            # 因此宁可丢弃这一条
            if chapter_no is None:
                continue
            highlight = (hit.get("highlight", {}).get("content") or [source.get("content", "")])[0]
            snippet = (highlight or "").strip()
            if not snippet:
                continue
            evidence.append(
                Evidence(
                    chapter_no=chapter_no,
                    chapter_title=source.get("title"),
                    snippet=highlight,
                    score=int(round(hit.get("_score") or 0)),
                )
            )
        if not evidence:
            return SearchResult(evidence=[], source="es")
        return SearchResult(evidence=evidence, source="es")


class SearchService:
    """对上层只暴露 `search`；具体走 ES 还是数据库由配置决定。"""

    def __init__(self, retriever: Retriever | None = None, *, source: str = "db"):
        self.retriever = retriever or DbKeywordRetriever()
        self.source = source

    def search(self, session: Session, work_id: int, query: str, top_k: int = 4) -> SearchResult:
        return self.retriever.search(session, work_id, query, top_k)
