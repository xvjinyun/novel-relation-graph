"""接口响应模型（与 docs/api-contract.md 一一对应）。"""

from __future__ import annotations

from pydantic import BaseModel, Field


class WorkSummary(BaseModel):
    id: int
    title: str
    author: str | None = None
    chapter_count: int = 0
    character_count: int = 0
    relation_count: int = 0
    sentiment_ready: bool = False


class GraphNode(BaseModel):
    id: int
    name: str
    mention_count: int = 0
    alias_list: list[str] = Field(default_factory=list)


class GraphEdge(BaseModel):
    source: int
    target: int
    weight: int = 0
    normalized_weight: float = 0.0


class GraphResponse(BaseModel):
    work_id: int
    nodes: list[GraphNode] = Field(default_factory=list)
    edges: list[GraphEdge] = Field(default_factory=list)
    truncated: bool = False


class RelationItem(BaseModel):
    character_id: int
    name: str
    weight: int = 0
    normalized_weight: float = 0.0


class AppearanceItem(BaseModel):
    chapter_no: int
    chapter_title: str | None = None
    count: int = 0


class CharacterDetail(BaseModel):
    id: int
    work_id: int
    name: str
    alias_list: list[str] = Field(default_factory=list)
    mention_count: int = 0
    relations: list[RelationItem] = Field(default_factory=list)
    appearance: list[AppearanceItem] = Field(default_factory=list)
    total_chapters: int = 0


class ChapterSentiment(BaseModel):
    score: float = 0.0
    status: str = "pending"


class ChapterDetail(BaseModel):
    work_id: int
    chapter_no: int
    title: str | None = None
    content: str = ""
    sentiment: ChapterSentiment | None = None
    # 全书章节总数：前端据此判断「下一章」是否还能点，避免跳到不存在的章节
    total_chapters: int = 0


class SentimentPoint(BaseModel):
    chapter_no: int
    title: str | None = None
    score: float = 0.0
    status: str = "ok"


class SentimentResponse(BaseModel):
    work_id: int
    total_chapters: int = 0
    pending: bool = False
    points: list[SentimentPoint] = Field(default_factory=list)


class ErrorDetail(BaseModel):
    code: str
    message: str
