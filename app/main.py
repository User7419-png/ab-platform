from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.db.session import engine
from app.models.models import Base
from app.routers import admin, decide, events


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    yield

    await engine.dispose()
app = FastAPI(
    title="LOTTY A/B Platform",
    lifespan=lifespan
)

# Подключаем роутеры
app.include_router(admin.router)
app.include_router(decide.router)
app.include_router(events.router)

@app.get("/health", tags=["System"])
async def health_check():
    """Проверка работоспособности сервиса"""
    return {
        "status": "ok",
        "service": "lotty",
        "database": "connected"
    }

@app.get("/", include_in_schema=False)
async def root():
    """Страница приветствия"""
    return {"message": "Welcome to LOTTY A/B Platform. Visit /docs for API documentation."}