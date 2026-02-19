from typing import Any

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db

router = APIRouter(prefix="/events", tags=["Events"])

class EventCreate(BaseModel):
    event_id: str = Field(...)
    decision_id: str = Field(...)
    event_type: str = Field(...,pattern="^(exposure|conversion)$",description="Тип события: exposure (показ) или conversion (действие)")
    properties: dict[str, Any] = Field(default_factory=dict,description="Дополнительные метаданные события")

@router.post("", status_code=status.HTTP_201_CREATED)
async def track_event(event: EventCreate, db: AsyncSession = Depends(get_db)) -> dict[str, str]:
    # Пока что заглушка, просто возвращаем 201.

    print(f"Logging {event.event_type} for decision {event.decision_id}")

    return {"status": "captured", "event_id": event.event_id}