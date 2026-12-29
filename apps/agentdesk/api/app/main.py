import time
import uuid

import httpx
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app import limits
from app.config import Settings, get_settings
from app.errors import error_response, register_error_handlers
from app.logs import get_logger
from app.providers.base import ChatModel
from app.providers.gemini import GeminiChatModel
from app.rate_limit import Counter, UpstashCounter
from app.routes import router
from app.schemas import Health

log = get_logger()


def create_app(
    settings: Settings | None = None,
    model: ChatModel | None = None,
    counter: Counter | None = None,
) -> FastAPI:
    """Tests pass a scripted model and an in-memory counter."""
    settings = settings or get_settings()
    app = FastAPI(title="AgentDesk API", version="0.1.0")
    register_error_handlers(app)
    client = httpx.AsyncClient(timeout=30)
    app.state.model = model or GeminiChatModel(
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
        # so a streamed run records its full duration.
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
