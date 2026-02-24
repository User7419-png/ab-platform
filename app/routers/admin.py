import secrets
from datetime import datetime, UTC, timedelta
from fastapi import APIRouter, Depends, Query,HTTPException, status
from sqlalchemy import func, select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models.models import Flag, Experiment, ExperimentVersion, ExperimentStatus, Variant, Exposure, Event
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

    ALLOWED_TRANSITIONS = {
        ExperimentStatus.DRAFT: [ExperimentStatus.REVIEW, ExperimentStatus.ARCHIVED],
        ExperimentStatus.REVIEW: [ExperimentStatus.APPROVED, ExperimentStatus.REJECTED],
        ExperimentStatus.APPROVED: [ExperimentStatus.ACTIVE, ExperimentStatus.DRAFT],
        ExperimentStatus.ACTIVE: [ExperimentStatus.PAUSED, ExperimentStatus.FINISHED],
        ExperimentStatus.PAUSED: [ExperimentStatus.ACTIVE, ExperimentStatus.FINISHED],
    }
    
    current = version.status
    allowed = ALLOWED_TRANSITIONS.get(current, [])

    if new_status not in allowed:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid transition: {current} -> {new_status}. Allowed: {[s.value for s in allowed]}"
        )

    version.status = new_status
    await db.commit()
    return {"experiment_id": exp_id, "new_status": version.status}


@router.get("/experiments/{exp_id}/report")
async def get_experiment_report(
    exp_id: int,
    start_date: datetime = Query(None),
    end_date: datetime = Query(None),
    db: AsyncSession = Depends(get_db)
):
    """
    C-Report: FX-1. Сценарий получения агрегированной аналитики.
    Считает конверсию по каждому варианту, окно отчёта и ConversionRate.
    """

    if not end_date:
        end_date = datetime.now(UTC)

    if not start_date:
        start_date = end_date - timedelta(days=7)

    query = (
        select(
            Variant.variant_name,
            Variant.is_control,
            func.count(Exposure.id).label("exposures"),
            func.count(Event.id).filter(Event.event_type == 'conversion').label("conversions")
        )
        .join(Exposure, Variant.id == Exposure.variant_id)
        .outerjoin(Event, Exposure.decision_id == Event.decision_id)
        .where(Exposure.experiment_id == exp_id)
        .where(Exposure.timestamp >= start_date)
        .where(Exposure.timestamp < end_date)
        .group_by(Variant.variant_name, Variant.is_control)
    )

    result = await db.execute(query)
    rows = result.all()


    control_cr = 0.0
    for row in rows:
        if row.is_control:
            control_cr = (row.conversions / row.exposures) if row.exposures > 0 else 0.0
            break

    if control_cr == 0.0 and rows:
        first_row = rows[0]
        control_cr = (first_row.conversions / first_row.exposures) if first_row.exposures > 0 else 0.0

    report = []
    for row in rows:
        current_cr = (row.conversions / row.exposures) if row.exposures > 0 else 0

        lift = 0.0
        if control_cr > 0:
            lift = (current_cr - control_cr) / control_cr

        if row.is_control:
            status = "CONTROL"
        elif lift > 0.05:       # Прирост >5%
            status = "WINNER"
        elif lift < -0.05:      # Просадка >5%
            status = "LOSER"
        else:
            status = "NEUTRAL"

        report.append({
            "variant": row.variant_name,
            "is_control": row.is_control,
            "stats": {
                "exposures": row.exposures,
                "conversions": row.conversions,
                "cr": round(current_cr, 4)
            },
            "analysis": {
                "lift_percent": f"{round(lift * 100, 2)}%",
                "status": status
            }
        })

    return {
        "experiment_id": exp_id,
        "reporting_period": {"from": start_date, "to": end_date},
        "summary": {
            "total_exposures": sum(r.exposures for r in rows),
            "control_cr_reference": round(control_cr, 4)
        },
        "data": report
    }
