import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.session import get_db
from app.models.models import Flag, Experiment, ExperimentVersion, ExperimentStatus, Exposure
from app.schemas.schemas import DecideRequest, DecideResponse
from app.services.decider import get_variant_for_entity

router = APIRouter(tags=["Delivery"])

@router.post("/decide", response_model=DecideResponse)
async def decide(request: DecideRequest, db: AsyncSession = Depends(get_db)) -> DecideResponse:
    """
    Выдача решения пользователю
    """
    flag_stmt = await db.execute(select(Flag).where(Flag.key == request.flag_key))
    flag = flag_stmt.scalar_one_or_none()

    if not flag:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Flag '{request.flag_key}' not found"
        )

    # Ищем активную версию эксперимента
    stmt = (
        select(ExperimentVersion)
        .join(Experiment)
        .where(Experiment.flag_id == flag.id)
        .where(ExperimentVersion.status == ExperimentStatus.ACTIVE)
        .options(selectinload(ExperimentVersion.variants))
        .order_by(ExperimentVersion.version_number.desc())
        .limit(1)
    )
    result = await db.execute(stmt)
    active_version = result.scalar_one_or_none()

    decision_id = str(uuid.uuid4())

    if not active_version:
        return DecideResponse(
            decision_id=decision_id,
            variant_name="default",
            value=flag.default_value,
            is_default=True
        )
    chosen_variant = None
    if active_version:
        chosen_variant = get_variant_for_entity(
            entity_id=request.entity_id,
            salt=active_version.salt,
            traffic_share=active_version.traffic_share,
            variants=active_version.variants,
            targeting_rules=active_version.targeting_rules,
            entity_context=request.context
        )


    # Если теста нет - возвращаем default_value
    if not chosen_variant:
        return DecideResponse(
            decision_id=decision_id,
            variant_name="default",
            value=flag.default_value,
            is_default=True
        )

    new_exposure = Exposure(
        decision_id=decision_id,
        entity_id=request.entity_id,
        experiment_id=active_version.experiment_id,
        variant_id=chosen_variant.id
    )
    db.add(new_exposure)
    await db.commit()

    return DecideResponse(
        decision_id=decision_id,
        variant_name=chosen_variant.variant_name,
        value=chosen_variant.value,
        experiment_id=active_version.experiment_id,
        version_number=active_version.version_number,
        is_default=False
    )
