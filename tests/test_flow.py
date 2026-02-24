import random

import pytest
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker

from app.core.config import settings
from app.db.session import get_db
from app.main import app

DATABASE_URL = str(settings.DATABASE_URL)

@pytest.fixture(name="test_session")
async def session_fixture():
    engine = create_async_engine(DATABASE_URL, echo=False)
    session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    async with session_factory() as session:
        yield session
        await session.rollback()

    await engine.dispose()

@pytest.fixture(autouse=True)
async def override_db(test_session):
    async def _get_db_override():
        yield test_session
    app.dependency_overrides[get_db] = _get_db_override
    yield
    app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_full_experiment_lifecycle():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        # random suffix key
        suffix = random.randint(100, 999)
        flag_key = f"flow_test_{suffix}"

        # New flag
        await ac.post("/admin/flags", json={
            "key": flag_key,
            "description": "Test",
            "default_value": "off"
        })

        # Create exp DRAFT
        exp_data = {
            "flag_key": flag_key,
            "name": f"Lifecycle Flow {suffix}",
            "initial_version": {
                "traffic_share": 1.0,
                "variants": [
                    {"variant_name": "Control", "value": "off", "weight": 0.5, "is_control": True},
                    {"variant_name": "Treatment", "value": "on", "weight": 0.5, "is_control": False}
                ]
            }
        }
        resp = await ac.post("/admin/experiments", json=exp_data)
        assert resp.status_code == 201
        exp_id = resp.json()["experiment_id"]

        # Проверка защиты от пользователя. Сразу статус ACTIVE
        fail_res = await ac.patch(f"/admin/experiments/{exp_id}/status?new_status=active")
        assert fail_res.status_code == 400

        # New status
        for status in ["review", "approved", "active"]:
            res = await ac.patch(f"/admin/experiments/{exp_id}/status?new_status={status}")
            assert res.status_code == 200

        # Decide Exposure
        decide_res = await ac.post("/decide", json={
            "entity_id": f"user_{suffix}",
            "flag_key": flag_key
        })
        assert decide_res.status_code == 200
        decision_id = decide_res.json()["decision_id"]
        assert decide_res.json()["is_default"] is False

        # Event conv
        event_res = await ac.post("/events", json={
            "event_id": f"ev_{suffix}",
            "decision_id": decision_id,
            "event_type": "conversion"
        })
        assert event_res.status_code == 201

        # Report
        report_res = await ac.get(f"/admin/experiments/{exp_id}/report")
        assert report_res.status_code == 200
        data = report_res.json()
        assert data["summary"]["total_exposures"] >= 1
