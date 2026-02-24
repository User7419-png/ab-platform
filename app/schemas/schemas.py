from typing import Any
from pydantic import BaseModel, Field, model_validator, ConfigDict
from app.models.models import ExperimentStatus

shared_config = ConfigDict(from_attributes=True)

# === Схемы для Флагов (Flags) ===
class FlagCreate(BaseModel):
    key: str = Field(...,min_length=1,pattern=r"^[a-z0-9_\-]+$")
    description: str = Field(default="", description="Описание флага")
    default_value: str = Field(default="off")

    model_config = shared_config


# === Схемы для вариантов ===
class VariantBase(BaseModel):
    variant_name: str = Field(..., json_schema_extra={"example": "B"})
    value: str = Field(..., json_schema_extra={"example": "red"})
    weight: float = Field(..., ge=0, le=1.0, description="Вес внутри эксперимента (0..1)")
    is_control: bool = Field(default=False)

    model_config = shared_config

class VariantCreate(VariantBase):
    pass


# === Схема для версий эксперимента ===
class ExperimentVersionCreate(BaseModel):
    traffic_share: float = Field(default=1.0, ge=0, le=1.0, description="Доля аудитории, попадающая в тест")
    status: ExperimentStatus = Field(default=ExperimentStatus.DRAFT)
    variants: list[VariantCreate]
    targeting_rules: dict[str, Any] | None = None
    metrics_config: dict[str, Any] | None = None

    model_config = shared_config

    @model_validator(mode='after')
    def validate_logic(self) -> 'ExperimentVersionCreate':
        if not self.variants:
            raise ValueError("В эксперименте должен быть хотя бы один вариант")

        controls = [v for v in self.variants if v.is_control]
        if len(controls) != 1:
            raise ValueError("В эксперименте должен быть ровно один контрольный вариант")

        # Проверка суммы весов == 1.0
        total_weight = sum(v.weight for v in self.variants)
        if abs(total_weight - 1.0) > 1e-6:
            raise ValueError(
                f"Сумма весов вариантов должна быть равна 1.0 (сумма весов равна {total_weight})"
            )
        return self


# === Схемы для создания эксперимента ===
class ExperimentCreate(BaseModel):
    flag_key: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1, description="Название эксперимента")
    conflict_domain: str | None = None
    initial_version: ExperimentVersionCreate

    model_config = shared_config


# === Схемы для входящих запросов ===
class DecideRequest(BaseModel):
    entity_id: str = Field(..., min_length=1, json_schema_extra={"example": "user_123"})
    flag_key: str = Field(..., min_length=1, json_schema_extra={"example": "new_button_color"})
    context: dict[str, Any] = Field(default_factory=dict, description="Контекст. Данные пользователя (country, version и т.д.)")


# === Схемы для API ответов ===
class DecideResponse(BaseModel):
    decision_id: str = Field(..., description="ID для связки с событиями Exposure")
    variant_name: str = Field(..., description="Имя выбранного варианта (например, 'A' или 'B')")
    value: Any = Field(..., description="Значение флага")

    # Метаданные
    experiment_id: int | None = None
    version_number: int | None = None

    is_default: bool = Field(..., description="Флаг, если выдано default_value")

    model_config = shared_config
