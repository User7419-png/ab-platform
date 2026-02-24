from typing import Any

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models.models import Event

router = APIRouter(prefix="/events", tags=["Events"])

class EventCreate(BaseModel):
    event_id: str = Field(...)
    decision_id: str = Field(...)
    event_type: str = Field(...,pattern="^(exposure|conversion)$",description="Тип события: exposure (показ) или conversion (действие)")
    properties: dict[str, Any] = Field(default_factory=dict,description="Дополнительные метаданные события")


@router.post("", status_code=status.HTTP_201_CREATED)
async def track_event(event: EventCreate, db: AsyncSession = Depends(get_db)):
    # ON CONFLICT DO NOTHING для дедупликации
    stmt = pg_insert(Event).values(
        event_id=event.event_id,
        decision_id=event.decision_id,
        event_type=event.event_type,
        properties=event.properties
    ).on_conflict_do_nothing(index_elements=['event_id'])

    await db.execute(stmt)
    await db.commit()
    return {"status": "captured", "event_id": event.event_id}
