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
    weight: float = Field(..., ge=0, le=1.0)
    is_control: bool = Field(default=False)

    model_config = shared_config

class VariantCreate(VariantBase):
    pass


# === Схема для версий эксперимента ===
class ExperimentVersionCreate(BaseModel):
    traffic_share: float = Field(default=1.0, ge=0, le=1.0, description="Доля всей аудитории")
    status: ExperimentStatus = Field(default=ExperimentStatus.DRAFT)
    variants: list[VariantCreate]
    targeting_rules: dict[str, Any] | None = None
    metrics_config: dict[str, Any] | None = None

    model_config = shared_config

    @model_validator(mode='after')
    def validate_logic(self) -> 'ExperimentVersionCreate':
        # Проверка на наличие ровно одного контрольного варианта
        controls = [v for v in self.variants if v.is_control]
        if len(controls) != 1:
            raise ValueError("Только один вариант должен быть контрольным")

        # Проверка суммы весов
        # Сумма весов = доля аудитории
        # traffic_share = 0.2 сумма весов вариантов = 0.2
        total_weight = sum(v.weight for v in self.variants)
        if abs(total_weight - self.traffic_share) > 1e-6:
            raise ValueError(
                f"Сумма весов ({total_weight}) != доле трафика ({self.traffic_share})"
            )
        return self


# === Схемы для создания эксперимента ===
class ExperimentCreate(BaseModel):
    flag_key: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1, description="Человекочитаемое название")
    conflict_domain: str | None = None
    initial_version: ExperimentVersionCreate

    model_config = shared_config


# === Схемы для входящих запросов ===
class DecideRequest(BaseModel):
    entity_id: str = Field(..., min_length=1, json_schema_extra={"example": "user_123"})
    flag_key: str = Field(..., min_length=1, json_schema_extra={"example": "new_button_color"})
    context: dict[str, Any] = Field(default_factory=dict, description="Контекст пользователя для таргетинга")


# === Схемы для API ответов ===
class DecideResponse(BaseModel):
    decision_id: str = Field(..., description="ID для связи событий")
    variant_id: str
    value: Any
    is_default: bool

    model_config = shared_config
