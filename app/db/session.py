from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from app.core.config import settings

engine = create_async_engine(
    str(settings.DATABASE_URL),
    echo=False,
    future=True,
    pool_size=20,
    max_overflow=10,
    pool_timeout=5,
    pool_recycle=1800,  # 30 минут
    pool_pre_ping=True
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)

# Получаем сессию
async def get_db():
    async with AsyncSessionLocal() as session:
        yield session
