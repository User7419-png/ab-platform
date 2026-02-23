import asyncio

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.models.models import Flag, Experiment, ExperimentVersion, Variant, ExperimentStatus


async def seed():
    engine = create_async_engine(str(settings.DATABASE_URL))
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with async_session() as session:
        # Создаем флаг
        flag = Flag(key="show_discount", default_value="0%")
        session.add(flag)
        await session.flush()

        # Создаем эксперимент
        exp = Experiment(flag_id=flag.id, name="Test system")
        session.add(exp)
        await session.flush()

        # Создаем версию
        version = ExperimentVersion(
            experiment_id=exp.id,
            status=ExperimentStatus.ACTIVE,
            traffic_share=1.0,
            salt="salt_2026_abc"
        )
        session.add(version)
        await session.flush()

        # Варианты
        v1 = Variant(version_id=version.id, variant_name="A", value="10%", weight=0.5)
        v2 = Variant(version_id=version.id, variant_name="B", value="20%", weight=0.5)
        session.add_all([v1, v2])

        await session.commit()
    print("Seed done!")


if __name__ == "__main__":
    asyncio.run(seed())
