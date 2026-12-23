import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager, suppress

import httpx
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.api.appointments import router as appointments_router
from app.api.auth import router as auth_router
from app.api.doctor import router as doctor_router
from app.api.notifications import router as notifications_router
from app.api.reception import router as reception_router
from app.api.routes import router
from app.api.speech import router as speech_router
from app.core.config import Settings
from app.core.encryption import RecordCipher, RecordIntegrityError
from app.core.security import Security
from app.db.engine import make_engine
from app.db.models import Base
from app.providers.extraction import Extractor, HostedExtractor, OllamaExtractor, RulesOnly
from app.providers.history import HistoryReader, Reader
from app.providers.speech import LocalSpeech, SpeechUnavailable
from app.services.queue import ReportQueue
from app.services.sessions import SessionError, Sessions


async def expire_visits(sessions: Sessions) -> None:
    while True:
        await asyncio.sleep(30)
        sessions.cleanup()
        sessions.security.cleanup()
        with suppress(SQLAlchemyError):
            await sessions.reports.cleanup()


def create_app(
    settings: Settings | None = None,
    extractor: Extractor | None = None,
    *,
    reader: Reader | None = None,
) -> FastAPI:
    config = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with (
            httpx.AsyncClient(
                base_url=str(config.ollama_url),
                timeout=config.inference_timeout,
                trust_env=False,
            ) as client,
            httpx.AsyncClient(
                base_url=str(config.speech_url), timeout=20, trust_env=False
            ) as voice_client,
        ):
            app.state.speech = LocalSpeech(voice_client)
            provider: Extractor
            if extractor is not None:
                provider = extractor
            elif config.provider == "ollama":
                provider = OllamaExtractor(client, config.ollama_model, config.inference_timeout)
            elif config.provider == "hosted":
                assert config.hosted_endpoint and config.hosted_token and config.hosted_model
                provider = HostedExtractor(
                    client,
                    str(config.hosted_endpoint),
                    config.hosted_model,
                    config.hosted_token,
                    config.inference_timeout,
                )
            else:
                provider = RulesOnly()
            engine = make_engine(config)
            try:
                if config.in_memory:
                    async with engine.begin() as connection:
                        await connection.run_sync(Base.metadata.create_all)
                factory = async_sessionmaker(engine, expire_on_commit=False)
                security = Security(config)
                async with factory.begin() as db:
                    await security.seed(db)
                queue = ReportQueue(factory, RecordCipher(config))
                store = Sessions(
                    provider,
                    config.session_ttl_seconds,
                    config.max_sessions,
                    security,
                    queue,
                    hosted=config.provider == "hosted",
                    reader=reader or HistoryReader(client, config),
                )
                app.state.sessions = store
                app.state.db = factory
                app.state.security = security
                app.state.pdf_limit = asyncio.Semaphore(2)
                app.state.settings = config
                cleaner = asyncio.create_task(expire_visits(store))
                try:
                    yield
                finally:
                    cleaner.cancel()
                    with suppress(asyncio.CancelledError):
                        await cleaner
            finally:
                await engine.dispose()

    app = FastAPI(title="Neurology OPD", version="0.1.0", lifespan=lifespan)

    @app.middleware("http")
    async def protect(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.exception_handler(SQLAlchemyError)
    @app.exception_handler(RecordIntegrityError)
    async def storage_error(request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(
            {"detail": "Record unavailable. Please contact staff."}, status_code=503
        )

    @app.exception_handler(SpeechUnavailable)
    async def speech_error(request: Request, exc: SpeechUnavailable) -> JSONResponse:
        return JSONResponse(
            {"detail": "Voice unavailable. Please type your answer."}, status_code=503
        )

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
        return {
            "status": "ok",
            "provider": config.provider,
            "storage": "memory" if config.in_memory else "postgresql",
        }

    app.include_router(router)
    app.include_router(reception_router)
    app.include_router(appointments_router)
    app.include_router(notifications_router)
    app.include_router(speech_router)
    app.include_router(auth_router)
    app.include_router(doctor_router)
    return app


app = create_app()
