"""Elasticsearch chapter index lifecycle and write-through synchronization (#14)."""

from __future__ import annotations

import os
from collections.abc import Mapping
from threading import Lock
from typing import Protocol

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import Chapter

DEFAULT_ES_INDEX = "novel_chapters"

INDEX_BODY: dict = {
    "settings": {"number_of_shards": 1, "number_of_replicas": 0},
    "mappings": {
        "properties": {
            "work_id": {"type": "integer"},
            "chapter_id": {"type": "integer"},
            "chapter_no": {"type": "integer"},
            "title": {"type": "text", "analyzer": "smartcn"},
            "content": {"type": "text", "analyzer": "smartcn"},
        }
    },
}


class SearchIndexError(RuntimeError):
    """The Elasticsearch index operation failed or returned an unexpected status."""


class ChapterIndexer(Protocol):
    def index_chapter(self, chapter: Chapter) -> None: ...


def chapter_document(chapter: Chapter) -> dict:
    """The ES document is derived only from committed chapter fields."""

    return {
        "work_id": chapter.work_id,
        "chapter_id": chapter.id,
        "chapter_no": chapter.chapter_no,
        "title": chapter.title or "",
        "content": chapter.content or "",
    }


class ElasticsearchIndexer:
    """Create the smartcn-backed index and upsert chapter documents by chapter id."""

    def __init__(
        self,
        base_url: str,
        index: str = DEFAULT_ES_INDEX,
        *,
        http_client: httpx.Client | None = None,
        timeout: float = 3.0,
    ) -> None:
        base_url = base_url.rstrip("/")
        if not base_url:
            raise ValueError("Elasticsearch URL is required")
        self.base_url = base_url
        self.index = index
        self._http = http_client or httpx.Client(timeout=timeout)
        self._owns_http = http_client is None
        self._ensure_lock = Lock()
        self._ensured = False

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> ElasticsearchIndexer | None:
        values = os.environ if env is None else env
        host = values.get("ES_HOST")
        if not host:
            return None
        port = values.get("ES_PORT") or "9200"
        scheme = values.get("ES_SCHEME") or "http"
        index = values.get("ES_INDEX") or DEFAULT_ES_INDEX
        return cls(f"{scheme}://{host}:{port}", index)

    def _index_url(self) -> str:
        return f"{self.base_url}/{self.index}"

    def _check(self, response: httpx.Response, action: str) -> None:
        if response.status_code not in {200, 201}:
            raise SearchIndexError(
                f"Elasticsearch {action} failed: HTTP {response.status_code} {response.text[:200]}"
            )

    def ensure_index(self) -> bool:
        """Create the index when absent; return True only when it was created."""

        with self._ensure_lock:
            if self._ensured:
                return False
            try:
                response = self._http.head(self._index_url())
                if response.status_code == 200:
                    self._ensured = True
                    return False
                if response.status_code != 404:
                    self._check(response, "HEAD index")
                created = self._http.put(self._index_url(), json=INDEX_BODY)
                if created.status_code == 400 and "resource_already_exists" in created.text:
                    self._ensured = True
                    return False
                self._check(created, "create index")
            except httpx.HTTPError as exc:
                raise SearchIndexError(f"Elasticsearch unavailable: {exc}") from exc
            self._ensured = True
            return True

    def index_chapter(self, chapter: Chapter) -> None:
        """Create or replace the document; refreshed before returning so search sees it."""

        self.ensure_index()
        url = f"{self._index_url()}/_doc/{chapter.id}"
        try:
            response = self._http.put(
                url, params={"refresh": "wait_for"}, json=chapter_document(chapter)
            )
        except httpx.HTTPError as exc:
            raise SearchIndexError(f"Elasticsearch unavailable: {exc}") from exc
        self._check(response, "index chapter")

    def reindex_chapters(self, session: Session, *, work_id: int | None = None) -> int:
        """Rebuild documents for all chapters or only one work; returns indexed count."""

        self.ensure_index()
        statement = select(Chapter).order_by(Chapter.work_id, Chapter.chapter_no, Chapter.id)
        if work_id is not None:
            statement = statement.where(Chapter.work_id == work_id)
        count = 0
        for chapter in session.scalars(statement):
            self.index_chapter(chapter)
            count += 1
        return count

    def close(self) -> None:
        if self._owns_http:
            self._http.close()

    def __enter__(self) -> ElasticsearchIndexer:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()
