"""接口响应模型（与 docs/api-contract.md 一一对应）。"""

from __future__ import annotations

from urllib.parse import urlsplit

from pydantic import BaseModel, Field, field_validator


class WorkSummary(BaseModel):
    id: int
    title: str
    author: str | None = None
    chapter_count: int = 0
    character_count: int = 0
    relation_count: int = 0
    sentiment_ready: bool = False


class WorkCreateRequest(BaseModel):
    """创建采集任务的请求参数；空白值与非法来源 URL 统一返回 400。"""

    title: str = Field(max_length=255, description="作品标题，不能为空白")
    source_url: str = Field(max_length=512, description="公版/开放授权站点的作品详情页 URL")
    author: str | None = Field(default=None, max_length=255, description="可选作者")

    @field_validator("title")
    @classmethod
    def _clean_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("title 不能为空")
        return cleaned

    @field_validator("author")
    @classmethod
    def _clean_author(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("source_url")
    @classmethod
    def _validate_source_url(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("source_url 不能为空")
        if any(char.isspace() for char in cleaned):
            raise ValueError("source_url 格式非法：不能包含空白字符")
        try:
            parsed = urlsplit(cleaned)
            # Accessing .port validates malformed values such as ":abc".
            _ = parsed.port
        except ValueError as exc:
            raise ValueError("source_url 格式非法") from exc
        if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
            raise ValueError("source_url 格式非法：必须是带主机名的 http/https URL")
        return cleaned


class WorkCreateResponse(BaseModel):
    task_id: str
    work_id: int
    status: str = "queued"


class WorkDetail(WorkSummary):
    source_url: str | None = None
    license_note: str | None = None


class ChapterListItem(BaseModel):
    id: int
    chapter_no: int
    title: str | None = None
    content_length: int = 0


class ChapterListResponse(BaseModel):
    items: list[ChapterListItem] = Field(default_factory=list)
    total: int = 0
    limit: int = 50
    offset: int = 0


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


class CharacterSummary(BaseModel):
    id: int
    name: str
    alias_list: list[str] = Field(default_factory=list)
    mention_count: int = 0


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
