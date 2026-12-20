import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager, suppress

import httpx
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response

from app.api.doctor import DoctorAccess
from app.api.doctor import router as doctor_router
from app.api.routes import router
from app.core.config import Settings
from app.providers.extraction import Extractor, OllamaExtractor, RulesOnly
from app.services.sessions import SessionError, Sessions


async def expire_visits(sessions: Sessions, doctor: DoctorAccess) -> None:
    while True:
        await asyncio.sleep(30)
        sessions.cleanup()
        sessions.reports.cleanup()
        doctor.cleanup()


def create_app(settings: Settings | None = None, extractor: Extractor | None = None) -> FastAPI:
    config = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with httpx.AsyncClient(
            base_url=str(config.ollama_url),
            timeout=config.inference_timeout,
            trust_env=False,
        ) as client:
            provider: Extractor = extractor or (
                OllamaExtractor(client, config.ollama_model, config.inference_timeout)
                if config.provider == "ollama"
                else RulesOnly()
            )
            store = Sessions(provider, config.session_ttl_seconds, config.max_sessions)
            app.state.sessions = store
            app.state.doctor = DoctorAccess(config.doctor_password)
            app.state.settings = config
            cleaner = asyncio.create_task(expire_visits(store, app.state.doctor))
            try:
                yield
            finally:
                cleaner.cancel()
                with suppress(asyncio.CancelledError):
                    await cleaner

    app = FastAPI(title="Neurology OPD", version="0.1.0", lifespan=lifespan)

    @app.middleware("http")
    async def protect(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.exception_handler(SessionError)
    async def session_error(request: Request, exc: SessionError) -> JSONResponse:
        return JSONResponse({"detail": exc.detail}, status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def invalid_input(request: Request, exc: RequestValidationError) -> JSONResponse:
        # Default validation errors echo the submitted field, potentially including PII.
        return JSONResponse(
            {"detail": "Invalid request. Please check your input."}, status_code=422
        )

    @app.get("/api/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "provider": config.provider, "storage": "memory"}

    app.include_router(router)
    app.include_router(doctor_router)
    return app


app = create_app()
