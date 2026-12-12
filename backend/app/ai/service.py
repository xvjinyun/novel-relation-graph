"""AI 业务编排：章节摘要、人物小传（#18），问答在 #19 的 rag.py 中扩展。"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.cache import AiCacheStore
from app.ai.client import LLMClient, LLMUnavailable
from app.ai.prompts import (
    BIO_SYSTEM,
    MAX_BIO_SNIPPETS,
    MAX_SUMMARY_CHARS,
    MIN_SUMMARY_CHARS,
    PROMPT_VERSION,
    SUMMARY_SYSTEM,
    build_bio_prompt,
    build_summary_prompt,
)
from app.models.entities import Chapter, Character, Relation
from app.textutil import count_mentions


class AiTargetNotFound(LookupError):
    """请求的章节 / 人物不存在，接口层转 404。"""

    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)


@dataclass(frozen=True)
class AiResult:
    text: str
    cached: bool
    model: str | None
    prompt_version: str = PROMPT_VERSION


class AiService:
    def __init__(self, client: LLMClient):
        self.client = client

    # ------------------------------------------------------------ 章节摘要
    def summarize_chapter(
        self, session: Session, work_id: int, chapter_no: int, *, refresh: bool = False
    ) -> AiResult:
        chapter = session.scalar(
            select(Chapter).where(Chapter.work_id == work_id, Chapter.chapter_no == chapter_no)
        )
        if chapter is None:
            raise AiTargetNotFound("CHAPTER_NOT_FOUND", f"第 {chapter_no} 章不存在")

        cache = AiCacheStore(session)
        key = f"summary:{work_id}:{chapter_no}:{PROMPT_VERSION}"
        if not refresh:
            cached = cache.get_payload(key)
            if cached and cached.get("text"):
                return AiResult(
                    text=cached["text"],
                    cached=True,
                    model=cached.get("model") or self.client.settings.model,
                )

        prompt = build_summary_prompt(chapter.chapter_no, chapter.title, chapter.content or "")
        text = self._clean(self.client.chat(prompt, system=SUMMARY_SYSTEM, temperature=0.2))
        cache.put(key, "summary", {"text": text}, model=self.client.settings.model)
        return AiResult(text=text, cached=False, model=self.client.settings.model)

    # ------------------------------------------------------------ 人物小传
    def character_bio(
        self, session: Session, work_id: int, character_id: int, *, refresh: bool = False
    ) -> AiResult:
        character = session.get(Character, character_id)
        if character is None or character.work_id != work_id:
            raise AiTargetNotFound("CHARACTER_NOT_FOUND", f"人物 {character_id} 不存在")

        cache = AiCacheStore(session)
        key = f"bio:{work_id}:{character_id}:{PROMPT_VERSION}"
        if not refresh:
            cached = cache.get_payload(key)
            if cached and cached.get("text"):
                return AiResult(
                    text=cached["text"],
                    cached=True,
                    model=cached.get("model") or self.client.settings.model,
                )

        context = self._bio_context(session, work_id, character)
        prompt = build_bio_prompt(
            name=character.name,
            aliases=list(character.alias_list or []),
            mention_count=character.mention_count,
            total_chapters=context["total_chapters"],
            relations=context["relations"],
            appearance=context["appearance"],
            snippets=context["snippets"],
        )
        text = self._clean(self.client.chat(prompt, system=BIO_SYSTEM, temperature=0.3))
        cache.put(key, "bio", {"text": text}, model=self.client.settings.model)
        return AiResult(text=text, cached=False, model=self.client.settings.model)

    # ------------------------------------------------------------ 内部
    def _bio_context(self, session: Session, work_id: int, character: Character) -> dict:
        names = {
            row.id: row.name
            for row in session.scalars(select(Character).where(Character.work_id == work_id))
        }
        relations: list[tuple[str, int]] = []
        for row in session.scalars(
            select(Relation)
            .where(
                Relation.work_id == work_id,
                (Relation.char_a == character.id) | (Relation.char_b == character.id),
            )
            .order_by(Relation.weight.desc())
        ):
            other_id = row.char_b if row.char_a == character.id else row.char_a
            relations.append((names.get(other_id, f"人物 {other_id}"), row.weight))

        chapters = list(
            session.scalars(
                select(Chapter).where(Chapter.work_id == work_id).order_by(Chapter.chapter_no)
            )
        )
        lookup_names = [character.name, *(character.alias_list or [])]
        appearance: list[tuple[int, str | None, int]] = []
        snippets: list[str] = []
        for chapter in chapters:
            count = count_mentions(chapter.content or "", lookup_names)
            if count <= 0:
                continue
            appearance.append((chapter.chapter_no, chapter.title, count))
            if len(snippets) < MAX_BIO_SNIPPETS:
                snippets.append((chapter.content or "").strip())

        return {
            "relations": relations,
            "appearance": appearance,
            "snippets": snippets,
            "total_chapters": len(chapters),
        }

    @staticmethod
    def _clean(text: str) -> str:
        text = (text or "").strip()
        if len(text) < MIN_SUMMARY_CHARS:
            raise LLMUnavailable("模型返回内容过短，已放弃本次结果，请稍后重试")
        return text[:MAX_SUMMARY_CHARS]
