import secrets

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models.models import Flag, Experiment, ExperimentVersion, ExperimentStatus, Variant
from app.schemas.schemas import ExperimentCreate, FlagCreate

router = APIRouter(prefix="/admin", tags=["Admin"])

@router.post("/flags", status_code=status.HTTP_201_CREATED)
async def create_flag(data: FlagCreate, db: AsyncSession = Depends(get_db)):
    """Создание базового флага"""
    existing = await db.execute(select(Flag).where(Flag.key == data.key))
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Flag with key '{data.key}' already exists"
        )

    new_flag = Flag(
        key=data.key,
        description=data.description,
        default_value=data.default_value
    )
    db.add(new_flag)
    await db.commit()
    await db.refresh(new_flag)

    return new_flag


@router.post("/experiments", status_code=status.HTTP_201_CREATED)
async def create_experiment(data: ExperimentCreate, db: AsyncSession = Depends(get_db)):
    """
    Создание эксперимента, его первой версии и всех вариантов атомарно
    """
    flag_stmt = await db.execute(select(Flag).where(Flag.key == data.flag_key))
    flag = flag_stmt.scalar_one_or_none()

    if not flag:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Flag '{data.flag_key}' not found"
        )

    # Создаем сущность эксперимента
    new_exp = Experiment(
        flag_id=flag.id,
        name=data.name,
        conflict_domain=data.conflict_domain
    )
    db.add(new_exp)
    await db.flush()

    # Создаем первую версию
    new_version = ExperimentVersion(
        experiment_id=new_exp.id,
        version_number=1,
        status=data.initial_version.status,
        traffic_share=data.initial_version.traffic_share,
        salt=secrets.token_hex(8),
        targeting_rules=data.initial_version.targeting_rules,
        metrics_config=data.initial_version.metrics_config
    )
    db.add(new_version)
    await db.flush()

    # Создаем варианты для этой версии
    for v_data in data.initial_version.variants:
        new_variant = Variant(
            version_id=new_version.id,
            variant_name=v_data.variant_name,
            value=v_data.value,
            weight=v_data.weight,
            is_control=v_data.is_control
        )
        db.add(new_variant)

    await db.commit()
    return {
        "experiment_id": new_exp.id,
        "version_number": new_version.version_number,
        "status": new_version.status,
        "flag_key": flag.key
    }


@router.patch("/experiments/{exp_id}/status")
async def update_experiment_status(exp_id: int, new_status: ExperimentStatus, db: AsyncSession = Depends(get_db)):
    stmt = select(ExperimentVersion).where(ExperimentVersion.experiment_id == exp_id).order_by(
        ExperimentVersion.version_number.desc())
    result = await db.execute(stmt)
    version = result.scalar_one_or_none()

    if not version:
        raise HTTPException(status_code=404, detail="Version not found")

    if version.status == ExperimentStatus.DRAFT and new_status == ExperimentStatus.ACTIVE:
        raise HTTPException(status_code=400, detail="Experiment must be REVIEWED and APPROVED first")

    version.status = new_status
    await db.commit()
    return {"experiment_id": exp_id, "new_status": version.status}
