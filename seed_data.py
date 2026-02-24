import asyncio, secrets

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.models.models import Flag, Experiment, ExperimentVersion, ExperimentStatus, Variant


async def seed():
    engine = create_async_engine(str(settings.DATABASE_URL))
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with async_session() as session:
        # Создаем флаг
        flag_discount = Flag(key="discount_rate", description="Размер скидки в корзине", default_value="0%")
        session.add(flag_discount)
        await session.flush()

        # Создаем эксперимент
        exp1 = Experiment(flag_id=flag_discount.id, name="Discount Test Fall 2026")
        session.add(exp1)
        await session.flush()

        # Создаем версию
        v1_active = ExperimentVersion(
            experiment_id=exp1.id,
            status=ExperimentStatus.ACTIVE,     #Сразу активен
            traffic_share=1.0,
            salt=secrets.token_hex(4),
            version_number=1,
            targeting_rules={"country": "RU"}   # Пример таргетинга
        )
        session.add(v1_active)
        await session.flush()

        # Варианты
        session.add_all([
            Variant(version_id=v1_active.id, variant_name="Control", value="0%", weight=0.5, is_control=True),
            Variant(version_id=v1_active.id, variant_name="Treatment", value="15%", weight=0.5, is_control=False)
        ])
        flag_color = Flag(key="btn_color", description="Цвет кнопки купить", default_value="blue")
        session.add(flag_color)
        await session.flush()

        exp2 = Experiment(flag_id=flag_color.id, name="Button Color Test")
        session.add(exp2)
        await session.flush()

        v2_draft = ExperimentVersion(
            experiment_id=exp2.id,
            status=ExperimentStatus.DRAFT,
            traffic_share=1.0,
            salt=secrets.token_hex(4),
            version_number=1
        )
        session.add(v2_draft)
        await session.flush()

        session.add_all([
            Variant(version_id=v2_draft.id, variant_name="A", value="blue", weight=0.5, is_control=True),
            Variant(version_id=v2_draft.id, variant_name="B", value="green", weight=0.5, is_control=False)
        ])
        await session.flush()

        await session.commit()
    await engine.dispose()
    print("✅ Seed done!")


if __name__ == "__main__":
    asyncio.run(seed())
