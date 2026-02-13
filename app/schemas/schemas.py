from pydantic import BaseModel, Field, field_validator, model_validator
from typing import List, Optional, Any, Dict
from app.models.models import ExperimentStatus

# === Схемы для вариантов ===

class VariantBase(BaseModel):
    variant_name: str = Field(..., json_schema_extra={"example": "B"})
    value: str = Field(..., json_schema_extra={"example": "red"})
    weight: float = Field(..., ge=0, le=1.0)
    is_control: bool = Field(default=False)

class VariantCreate(VariantBase):
    pass

# === Схема для версий эксперимента ===

class ExperimentVersionCreate(BaseModel):
    traffic_share: float = Field(default=1.0, ge=0, le=1.0, description="Доля всей аудитории")
    status: ExperimentStatus = Field(default=ExperimentStatus.DRAFT)
    variants: List[VariantCreate]
    targeting_rules: Optional[Dict[str, Any]] = None
    metrics_config: Optional[Dict[str, Any]] = None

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
                f"Сумма весов ({total_weight}) должна совпадать с долей аудитории ({self.traffic_share})"
            )
        return self

# === Схемы для создания эксперимента ===

class ExperimentCreate(BaseModel):
    flag_key: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1, description="Человекочитаемое название")
    conflict_domain: Optional[str] = None
    initial_version: ExperimentVersionCreate

# === Схемы для API ответов ===

class DecideResponse(BaseModel):
    decision_id: str = Field(..., description="ID для связи событий")
    variant_id: str
    value: Any
    is_default: bool
