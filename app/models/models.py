from datetime import datetime, UTC
from enum import Enum
from typing import List, Optional

from sqlalchemy import DateTime, String, Float, ForeignKey, JSON, Enum as SQLEnum, BigInteger
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class ExperimentStatus(str, Enum):
    DRAFT = "draft"
    REVIEW = "review"
    APPROVED = "approved"
    ACTIVE = "active"
    PAUSED = "paused"
    FINISHED = "finished"
    ARCHIVED = "archived"
    REJECTED = "rejected"


class Flag(Base):
    __tablename__ = "flags"

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    description: Mapped[Optional[str]] = mapped_column(String(255))
    default_value: Mapped[str] = mapped_column(String(255))


class Experiment(Base):
    __tablename__ = "experiments"

    id: Mapped[int] = mapped_column(primary_key=True)
    flag_id: Mapped[int] = mapped_column(ForeignKey("flags.id"))

    name: Mapped[str] = mapped_column(String(128))
    conflict_domain: Mapped[Optional[str]] = mapped_column(index=True)

    versions: Mapped[List["ExperimentVersion"]] = relationship(back_populates="experiment")


class ExperimentVersion(Base):
    __tablename__ = "experiment_versions"

    id: Mapped[int] = mapped_column(primary_key=True)
    experiment_id: Mapped[int] = mapped_column(ForeignKey("experiments.id"))

    version_number: Mapped[int] = mapped_column(default=1)
    status: Mapped[ExperimentStatus] = mapped_column(SQLEnum(ExperimentStatus))
    traffic_share: Mapped[float] = mapped_column(Float, default=1.0)
    salt: Mapped[str] = mapped_column(String(64))
    targeting_rules: Mapped[Optional[dict]] = mapped_column(JSON)
    metrics_config: Mapped[Optional[dict]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))

    experiment: Mapped["Experiment"] = relationship(back_populates="versions")
    variants: Mapped[List["Variant"]] = relationship(back_populates="version")


class Variant(Base):
    __tablename__ = "variants"

    id: Mapped[int] = mapped_column(primary_key=True)
    version_id: Mapped[int] = mapped_column(ForeignKey("experiment_versions.id"))

    variant_name: Mapped[str] = mapped_column(String(32))
    value: Mapped[str] = mapped_column(String(255))
    weight: Mapped[float] = mapped_column(Float)
    is_control: Mapped[bool] = mapped_column(default=False)

    version: Mapped["ExperimentVersion"] = relationship(back_populates="variants")


class Exposure(Base):
    """
    Таблица для фиксации факта показа варианта пользователю.
    Используется для связки кликов/конверсий с конкретным решением.
    """
    __tablename__ = "exposures"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    decision_id: Mapped[str] = mapped_column(String(64), index=True, unique=True)
    entity_id: Mapped[str] = mapped_column(String(128), index=True)

    experiment_id: Mapped[int] = mapped_column(ForeignKey("experiments.id"), index=True)
    variant_id: Mapped[int] = mapped_column(ForeignKey("variants.id"), index=True)

    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        index=True
    )

class Event(Base):
    __tablename__ = "events"

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    decision_id: Mapped[str] = mapped_column(String(64), index=True)
    event_type: Mapped[str] = mapped_column(String(32)) # exposure / conversion
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))
    properties: Mapped[dict] = mapped_column(JSON, default=dict)


class MetricConfig(Base):
    __tablename__ = "metric_configs"

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(128))
    event_type: Mapped[str] = mapped_column(String(32))
