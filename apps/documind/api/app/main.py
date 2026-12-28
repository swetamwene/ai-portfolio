import time
import uuid

import httpx
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app import limits
from app.config import Settings, get_settings
from app.errors import error_response, register_error_handlers
from app.logs import get_logger
from app.postgres import PostgresRepository
from app.providers.base import Embedder, Generator
from app.providers.gemini import GeminiEmbedder, GeminiGenerator
from app.rate_limit import Counter, UpstashCounter
from app.repository import Repository
from app.routes import router
from app.schemas import Health
from app.storage import Storage, SupabaseStorage

log = get_logger()


def create_app(
    settings: Settings | None = None,
    repo: Repository | None = None,
    storage: Storage | None = None,
    embedder: Embedder | None = None,
    generator: Generator | None = None,
    counter: Counter | None = None,
) -> FastAPI:
    """Tests pass fakes. Building the real clients opens no connections."""
    settings = settings or get_settings()
    app = FastAPI(title="DocuMind API", version="0.1.0")
    register_error_handlers(app)
    client = httpx.AsyncClient(timeout=30)
    app.state.repo = repo or PostgresRepository(settings.database_url.get_secret_value())
    app.state.storage = storage or SupabaseStorage(
        client,
        settings.supabase_url,
        settings.supabase_service_role_key.get_secret_value(),
        limits.BUCKET,
    )
    app.state.embedder = embedder or GeminiEmbedder(
        client,
        settings.gemini_api_key.get_secret_value(),
        settings.embedding_model,
        settings.embedding_dim,
        settings.embedding_batch_size,
    )
    app.state.generator = generator or GeminiGenerator(
        client,
        settings.gemini_api_key.get_secret_value(),
        settings.generation_model,
        limits.MAX_OUTPUT_TOKENS,
    )
    app.state.counter = counter or UpstashCounter(
        client,
        settings.upstash_redis_rest_url,
        settings.upstash_redis_rest_token.get_secret_value(),
    )
    app.state.settings = settings

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        request.state.request_id = request_id = uuid.uuid4().hex
        started = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            log.exception("unhandled error", extra={"request_id": request_id})
            response = error_response(request, 500, "internal_error", "Something went wrong.")
        response.headers["X-Request-ID"] = request_id

        def record() -> None:
            log.info(
                "request",
                extra={
                    "request_id": request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "status": response.status_code,
                    "latency_ms": round((time.perf_counter() - started) * 1000, 1),
                },
            )

        # call_next returns as soon as the response starts. Log when the body is finished,
        # so a streamed answer records its full duration.
        body = getattr(response, "body_iterator", None)
        if body is None:  # the 500 built above
            record()
            return response

        async def timed_body():
            try:
                async for part in body:
                    yield part
            finally:  # also runs if the client disconnects
                record()

        response.body_iterator = timed_body()
        return response

    # Added last so it is outermost: error responses get CORS headers too.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "X-Session-Token"],
        expose_headers=["X-Request-ID", "Retry-After"],
    )

    @app.get("/health")
    async def health() -> Health:
        return Health(status="ok")

    app.include_router(router)

    return app


app = create_app()
