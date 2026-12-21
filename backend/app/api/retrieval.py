"""全文检索与 RAG 证据检索（#14 / #19）。

- ``ElasticsearchRetriever`` 提供相关度排序、分页与高亮；索引由 ``search_index.py`` 维护。
- ``DbLikeRetriever`` 是 ``POST /api/search`` 的数据库 LIKE 降级/无 ES 正常路径。
- ``DbKeywordRetriever`` 保留给 RAG 问答在无 ES 时做本地关键词证据召回。

降级语义：
- `source="db"`：未配置 ES，走数据库检索（正常路径，不算降级）；
- `source="es"`：命中 Elasticsearch；
- `degraded=True`：配置了 ES 但调用失败，已回退数据库并标记降级（响应里会带上标记）。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from html import escape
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
    work_id: int | None = None
    chapter_id: int | None = None

    @property
    def label(self) -> str:
        title = f" {self.chapter_title}" if self.chapter_title else ""
        return f"第 {self.chapter_no} 章{title}"


@dataclass(frozen=True)
class SearchResult:
    evidence: list[Evidence]
    source: str
    degraded: bool = False
    total: int | None = None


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


def build_highlight(text: str, keyword: str, radius: int = SNIPPET_RADIUS) -> str:
    """Return an HTML-safe snippet with keyword occurrences wrapped in ``<em>``."""

    keyword = keyword.strip()
    if not text:
        return ""
    match = re.search(re.escape(keyword), text, re.IGNORECASE) if keyword else None
    if match is None:
        return escape(text[: radius * 2], quote=False)
    start = max(0, match.start() - radius)
    end = min(len(text), match.end() + radius)
    fragment = escape(text[start:end], quote=False)
    escaped_keyword = escape(keyword, quote=False)
    highlighted = re.sub(
        re.escape(escaped_keyword),
        lambda found: f"<em>{found.group(0)}</em>",
        fragment,
        flags=re.IGNORECASE,
    )
    return ("……" if start > 0 else "") + highlighted + ("……" if end < len(text) else "")


def _chapter_no(value: object) -> int | None:
    """ES 的 chapter_no 可能是字符串、缺失或脏值：只有正整数才可用于跳转。"""

    try:
        parsed = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return parsed if parsed > 0 else None


def _optional_int(value: object) -> int | None:
    if value is None:
        return None
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class DbKeywordRetriever:
    """数据库关键词检索（#14 的降级实现）。"""

    def __init__(self, min_score: int = MIN_SCORE):
        self.min_score = min_score

    def search(
        self, session: Session, work_id: int, query: str, top_k: int, *, page: int = 1
    ) -> SearchResult:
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


class DbLikeRetriever:
    """SQL ``LIKE`` search used when Elasticsearch is disabled or unavailable.

    It uses the database to filter candidates (not a full scan in Python), then
    ranks by literal keyword occurrences and emits the same ``<em>`` highlight
    markup as Elasticsearch so the frontend can render both paths identically.
    """

    def search(
        self,
        session: Session,
        work_id: int | None,
        query: str,
        top_k: int,
        *,
        page: int = 1,
    ) -> SearchResult:
        keyword = (query or "").strip()
        if not keyword or not session:
            return SearchResult(evidence=[], source="db", total=0)
        pattern = f"%{_escape_like(keyword)}%"
        statement = select(Chapter).where(
            (Chapter.content.ilike(pattern, escape="\\"))
            | (Chapter.title.ilike(pattern, escape="\\"))
        )
        if work_id is not None:
            statement = statement.where(Chapter.work_id == work_id)
        rows = list(session.scalars(statement))
        regex = re.compile(re.escape(keyword), re.IGNORECASE)
        scored = [
            (len(regex.findall(row.content or "")) + len(regex.findall(row.title or "")), row)
            for row in rows
        ]
        scored = [(score, row) for score, row in scored if score > 0]
        scored.sort(key=lambda item: (-item[0], item[1].work_id, item[1].chapter_no, item[1].id))
        total = len(scored)
        start = (page - 1) * top_k
        evidence = [
            Evidence(
                chapter_no=row.chapter_no,
                chapter_title=row.title,
                snippet=build_highlight(row.content or "", keyword),
                score=score,
                work_id=row.work_id,
                chapter_id=row.id,
            )
            for score, row in scored[start : start + top_k]
        ]
        return SearchResult(evidence=evidence, source="db", total=total)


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

    def search(
        self,
        session: Session,
        work_id: int | None,
        query: str,
        top_k: int,
        *,
        page: int = 1,
    ) -> SearchResult:
        bool_query: dict = {
            "must": [{"multi_match": {"query": query, "fields": ["content^2", "title"]}}]
        }
        if work_id is not None:
            bool_query["filter"] = [{"term": {"work_id": work_id}}]
        payload = {
            "from": (page - 1) * top_k,
            "size": top_k,
            "track_total_hits": True,
            "query": {"bool": bool_query},
            "highlight": {
                "pre_tags": ["<em>"],
                "post_tags": ["</em>"],
                "fields": {"content": {"fragment_size": 120, "number_of_fragments": 1}},
            },
        }
        client = self._http or httpx.Client(timeout=3.0)
        try:
            response = client.post(f"{self.es_url}/{self.index}/_search", json=payload)
            response.raise_for_status()
            hits_block = response.json().get("hits", {})
            hits = hits_block.get("hits", [])
            raw_total = hits_block.get("total", len(hits))
            total = int(
                raw_total.get("value", len(hits)) if isinstance(raw_total, dict) else raw_total
            )
        except (httpx.HTTPError, ValueError):
            result = self._fallback.search(session, work_id, query, top_k, page=page)
            return SearchResult(
                evidence=result.evidence,
                source="db",
                degraded=True,
                total=result.total if result.total is not None else len(result.evidence),
            )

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
                    work_id=_optional_int(source.get("work_id")),
                    chapter_id=_optional_int(source.get("chapter_id")),
                )
            )
        if not evidence:
            return SearchResult(evidence=[], source="es", total=total)
        return SearchResult(evidence=evidence, source="es", total=total)


class SearchService:
    """对上层只暴露 `search`；具体走 ES 还是数据库由配置决定。"""

    def __init__(self, retriever: Retriever | None = None, *, source: str = "db"):
        self.retriever = retriever or DbKeywordRetriever()
        self.source = source

    def search(self, session: Session, work_id: int, query: str, top_k: int = 4) -> SearchResult:
        return self.retriever.search(session, work_id, query, top_k)

    def search_page(
        self,
        session: Session,
        work_id: int | None,
        query: str,
        page_size: int,
        *,
        page: int = 1,
    ) -> SearchResult:
        return self.retriever.search(session, work_id, query, page_size, page=page)
