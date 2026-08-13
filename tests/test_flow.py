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


@pytest.mark.anyio
async def test_experiment_report_z_test():
    """
    Проверяем расчет статистической значимости.
    Специально наливаем трафик так, чтобы Treatment победил с огромным отрывом.
    """
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        flag_key = f"z_test_math_{random.randint(1000, 9999)}"

        await ac.post("/admin/flags", json={
            "key": flag_key,
            "description": "Проверка Z-теста",
            "default_value": "off"
        })

        exp_res = await ac.post("/admin/experiments", json={
            "flag_key": flag_key,
            "name": "Z-Test Math Verification",
            "initial_version": {
                "traffic_share": 1.0,
                "variants": [
                    {"variant_name": "Control", "value": "off", "weight": 0.5, "is_control": True},
                    {"variant_name": "Treatment", "value": "on", "weight": 0.5, "is_control": False}
                ]
            }
        })
        exp_id = exp_res.json()["experiment_id"]

        for status in ["review", "approved", "active"]:
            await ac.patch(f"/admin/experiments/{exp_id}/status?new_status={status}")

        for i in range(200):
            decide_res = await ac.post("/decide", json={
                "entity_id": f"math_user_{i}",
                "flag_key": flag_key
            })

            data = decide_res.json()
            decision_id = data["decision_id"]
            variant = data["variant_name"]

            # Добавляем конверсию ТОЛЬКО если юзер попал в Treatment
            # Таким образом CR у Treatment будет 100%, а у Control 0% - статзначимость гарантирована!
            if variant == "Treatment":
                await ac.post("/events", json={
                    "event_id": f"conv_{i}",
                    "decision_id": decision_id,
                    "event_type": "conversion"
                })

        # Запрашиваем отчет и проверяем математику
        report_res = await ac.get(f"/admin/experiments/{exp_id}/report")
        assert report_res.status_code == 200
        report_data = report_res.json()


        assert report_data["summary"]["total_exposures"] == 200

        for row in report_data["data"]:
            if row["variant"] == "Treatment":
                # Должен быть победителем
                assert row["analysis"]["status"] == "WINNER"
                # p-value должно быть посчитано и быть меньше 0.05
                assert row["analysis"]["p_value"] < 0.05
                assert row["analysis"]["is_significant"] is True
            elif row["variant"] == "Control":
                assert row["analysis"]["status"] == "CONTROL"
