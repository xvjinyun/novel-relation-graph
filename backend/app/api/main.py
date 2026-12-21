"""FastAPI 应用工厂。

启动方式（factory 模式，避免导入即建库）：

    uvicorn app.api.main:create_app --factory --reload --port 8000
"""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import Engine
from sqlalchemy.orm import sessionmaker

from app.ai.client import LLMClient
from app.ai.rag import RagService
from app.ai.service import AiService
from app.api.readonly import router as readonly_router
from app.api.retrieval import (
    DbKeywordRetriever,
    DbLikeRetriever,
    ElasticsearchRetriever,
    SearchService,
)
from app.api.routes_ai import router as ai_router
from app.api.routes_chapters import router as chapters_router
from app.api.routes_graph import router as graph_router
from app.api.routes_qa import router as qa_router
from app.api.routes_search import router as search_router
from app.api.routes_works import router as works_router
from app.api.settings import AppSettings
from app.db import init_db, make_engine, make_session_factory
from app.graph_cache import GraphCache
from app.graph_service import GraphService
from app.task_queue import CrawlTaskQueue


async def _validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """把 FastAPI 默认 422 统一成契约规定的 400 结构化错误。"""

    errors = exc.errors()
    first = errors[0] if errors else {}
    if first.get("type") == "json_invalid":
        message = "请求体不是合法的 JSON"
    else:
        location = ".".join(
            str(part) for part in first.get("loc", ()) if part not in {"body", "query", "path"}
        )
        reason = str(first.get("msg", "参数不合法")).removeprefix("Value error, ")
        message = f"{location}：{reason}" if location else reason
    return JSONResponse(
        status_code=400,
        content={"detail": {"code": "INVALID_ARGUMENT", "message": message}},
    )


def create_app(
    settings: AppSettings | None = None,
    *,
    engine: Engine | None = None,
    session_factory: sessionmaker | None = None,
    llm_client: LLMClient | None = None,
    search_service: SearchService | None = None,
    search_api_service: SearchService | None = None,
    task_queue: CrawlTaskQueue | None = None,
    graph_cache: GraphCache | None = None,
) -> FastAPI:
    """构建应用实例。传入 engine / session_factory 便于测试注入内存库。"""

    settings = settings or AppSettings.from_env()
    if session_factory is None:
        engine = engine or make_engine(settings.database_url)
        init_db(engine)
        session_factory = make_session_factory(engine)

    llm = llm_client or LLMClient(settings.llm)

    async def lifespan(app: FastAPI):
        yield
        # 进程退出时释放大模型客户端内部持有的连接池
        close = getattr(llm, "close", None)
        if callable(close):
            close()

    app = FastAPI(
        title="小说人物关系图谱生成器 · API",
        version="0.2.0",
        description=(
            "作品、章节、图谱与人物接口已正式实现；情感曲线只读接口仍为契约桩，"
            "待正式替换后前端无需改动。"
        ),
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.session_factory = session_factory
    app.state.task_queue = task_queue or CrawlTaskQueue()
    app.state.graph_cache = graph_cache or GraphCache()
    app.state.graph_service = GraphService(app.state.graph_cache)
    if search_service is None:
        if settings.es_url:
            search_service = SearchService(
                ElasticsearchRetriever(settings.es_url, settings.es_index), source="es"
            )
        else:
            search_service = SearchService(DbKeywordRetriever(), source="db")
    app.state.llm_client = llm
    app.state.ai_service = AiService(llm)
    app.state.search_service = search_service
    if search_api_service is None:
        if settings.es_url:
            search_api_service = SearchService(
                ElasticsearchRetriever(
                    settings.es_url,
                    settings.es_index,
                    fallback=DbLikeRetriever(),
                ),
                source="es",
            )
        else:
            search_api_service = SearchService(DbLikeRetriever(), source="db")
    app.state.search_api_service = search_api_service
    app.state.rag_service = RagService(llm, search_service)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Total-Count"],
    )
    app.add_exception_handler(RequestValidationError, _validation_error_handler)
    app.include_router(works_router)
    app.include_router(chapters_router)
    app.include_router(graph_router)
    app.include_router(search_router)
    app.include_router(readonly_router)
    app.include_router(ai_router)
    app.include_router(qa_router)
    return app


if __name__ == "__main__":  # pragma: no cover - 本地调试入口
    import uvicorn

    uvicorn.run(create_app(), host="127.0.0.1", port=8000)
