import pytest
import random
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker

from app.main import app
from app.db.session import get_db
from app.core.config import settings

DATABASE_URL = str(settings.DATABASE_URL)


@pytest.fixture(name="test_session")
async def session_fixture():
    """Создает новый engine и сессию для каждого теста, предотвращая конфликт Event Loop."""
    engine = create_async_engine(DATABASE_URL, echo=False)
    session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    async with session_factory() as session:
        yield session

        await session.rollback()

    await engine.dispose()


@pytest.fixture(autouse=True)
async def override_db(test_session):
    """Подменяет get_db во всем приложении на тестовую сессию."""

    async def _get_db_override():
        yield test_session

    app.dependency_overrides[get_db] = _get_db_override
    yield
    app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_full_experiment_lifecycle():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        flag_key = f"api_test_{random.randint(1000, 9999)}"

        # Создание флага
        res = await ac.post("/admin/flags", json={
            "key": flag_key,
            "description": "test",
            "default_value": "off"
        })
        assert res.status_code == 201

        # Создание эксперимента
        res = await ac.post("/admin/experiments", json={
            "flag_key": flag_key,
            "name": "Exp",
            "initial_version": {
                "traffic_share": 1.0,
                "status": "active",
                "variants": [
                    {"variant_name": "A", "value": "v1", "weight": 0.5, "is_control": True},
                    {"variant_name": "B", "value": "v2", "weight": 0.5, "is_control": False}
                ]
            }
        })
        assert res.status_code == 201

        # Decide
        res = await ac.post("/decide", json={"entity_id": "u1", "flag_key": flag_key})
        assert res.status_code == 200
        decision_id = res.json()["decision_id"]

        # Event
        res = await ac.post("/events", json={
            "event_id": f"e_{random.randint(1, 999)}",
            "decision_id": decision_id,
            "event_type": "exposure"
        })
        assert res.status_code == 201


@pytest.mark.anyio
async def test_decide_non_existent_flag():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        res = await ac.post("/decide", json={
            "entity_id": "any",
            "flag_key": "ghost_flag_999"
        })
        assert res.status_code == 404


@pytest.mark.anyio
async def test_experiment_validation_error():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        flag_key = f"val_test_{random.randint(1, 999)}"
        await ac.post("/admin/flags", json={"key": flag_key, "default_value": "off"})

        # Веса 0.2 + 0.2 = 0.4, а traffic_share = 1.0. Ожидается ошибка 422.
        res = await ac.post("/admin/experiments", json={
            "flag_key": flag_key,
            "name": "Bad Weights",
            "initial_version": {
                "traffic_share": 1.0,
                "status": "active",
                "variants": [
                    {"variant_name": "A", "value": "v1", "weight": 0.2, "is_control": True},
                    {"variant_name": "B", "value": "v2", "weight": 0.2, "is_control": False}
                ]
            }
        })
        assert res.status_code == 422


@pytest.mark.anyio
async def test_decide_returns_default_for_no_active_experiment():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        flag_key = f"default_test_{random.randint(1, 999)}"
        await ac.post("/admin/flags", json={"key": flag_key, "default_value": "global_off"})

        # Без создания эксперимента, сразу в /decide. Ожидается default_value
        res = await ac.post("/decide", json={"entity_id": "u1", "flag_key": flag_key})
        assert res.status_code == 200
        assert res.json()["value"] == "global_off"
        assert res.json()["is_default"] is True
