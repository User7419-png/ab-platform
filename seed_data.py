import asyncio, secrets

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.models.models import Base, Flag, Experiment, ExperimentVersion, ExperimentStatus, Variant


async def seed():
    engine = create_async_engine(str(settings.DATABASE_URL))

    print("🏗️ Проверка и создание таблиц...")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with async_session() as session:
        # Флаг для теста RPS
        print("🌱 Наполнение новыми данными...")
        flag_show_discount = Flag(
            key="show_discount",
            description="Тестовый флаг для бенчмарка",
            default_value="false"
        )
        session.add(flag_show_discount)
        await session.flush()

        exp_benchmark = Experiment(flag_id=flag_show_discount.id, name="Benchmark Experiment")
        session.add(exp_benchmark)
        await session.flush()

        v_bench = ExperimentVersion(
            experiment_id=exp_benchmark.id,
            status=ExperimentStatus.ACTIVE,
            traffic_share=1.0,
            salt="stable_salt_for_bench",  # Фиксированная соль для стабильности хэша
            version_number=1
        )
        session.add(v_bench)
        await session.flush()

        session.add_all([
            Variant(version_id=v_bench.id, variant_name="control", value="false", weight=0.5, is_control=True),
            Variant(version_id=v_bench.id, variant_name="test", value="true", weight=0.5, is_control=False)
        ])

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
