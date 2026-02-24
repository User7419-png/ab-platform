import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from prometheus_fastapi_instrumentator import Instrumentator
from app.db.session import engine, get_db
from app.models.models import Base
from app.routers import admin, decide, events

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("Database tables created/verified")

    yield

    await engine.dispose()
    logger.info("Database connection closed")
app = FastAPI(
    title="LOTTY A/B Platform",
    description="Backend-сервис платформы A/B тестирования",
    lifespan=lifespan
)

instrumentator = Instrumentator(
    should_group_status_codes=True,
    should_ignore_untemplated=True,
    should_instrument_requests_inprogress=True,
    excluded_handlers=[".*admin.*", "/metrics", "/health", "/ready", "/docs"],
)

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"Global error: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal Platform Error", "type": "unhandled_exception"},
    )

# Подключаем роутеры
app.include_router(admin.router)
app.include_router(decide.router)
app.include_router(events.router)

# Инициализация инструментатора
instrumentator.instrument(app).expose(app, endpoint="/metrics", tags=["System"])

@app.get("/health", tags=["System"])
async def health_check():
    """Liveness probe"""
    return {
        "status": "ok",
        "service": "lotty",
    }

@app.get("/ready", tags=["System"])
async def readiness_check(db: AsyncSession = Depends(get_db)):
    """Readiness probe"""
    try:
        await db.execute(text("SELECT 1"))
        return {"status": "ready", "database": "ok"}
    except Exception as e:
        logger.error(f"Readiness check failed: {e}")
        raise HTTPException(
            status_code=503,
            detail="Database unreachable"
        )

@app.get("/", include_in_schema=False)
async def root():
    """Hello page"""
    return {"message": "Welcome to LOTTY A/B Platform. Visit /docs for API documentation."}
