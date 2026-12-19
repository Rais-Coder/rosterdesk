"""Calendar models."""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    Index,
    Integer,
    SmallInteger,
    String,
    Time,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import MutableTenantRow, nonblank, table_constraints, workspace_fk

if TYPE_CHECKING:
    from .clients import BrandProcess
    from .organization import Employee


class Shift(MutableTenantRow):
    __tablename__ = "shifts"
    __table_args__ = table_constraints(
        UniqueConstraint("workspace_id", "name"),
        Index(None, "workspace_id", "active"),
        nonblank("name"),
        nonblank("timezone"),
        CheckConstraint("start_time <> end_time", name="shift_duration"),
        CheckConstraint("timezone = 'Asia/Kolkata'", name="timezone_valid"),
    )

    name: Mapped[str] = mapped_column(String(80), nullable=False)
    start_time: Mapped[dt.time] = mapped_column(Time(timezone=False), nullable=False)
    end_time: Mapped[dt.time] = mapped_column(Time(timezone=False), nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, server_default="Asia/Kolkata")
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))


class CoverageRule(MutableTenantRow):
    __tablename__ = "coverage_rules"
    __table_args__ = table_constraints(
        workspace_fk("brand_process_id", "brand_processes"),
        workspace_fk("shift_id", "shifts"),
        UniqueConstraint(
            "workspace_id", "brand_process_id", "shift_id", "effective_from", "weekday_mask"
        ),
        Index(
            None, "workspace_id", "brand_process_id", "shift_id", "effective_from", "effective_to"
        ),
        Index(None, "workspace_id", "shift_id"),
        nonblank("holiday_policy"),
        CheckConstraint("weekday_mask BETWEEN 1 AND 127", name="weekday_mask_range"),
        CheckConstraint("holiday_policy IN ('include','exclude')", name="holiday_policy_valid"),
        CheckConstraint("required_capacity > 0", name="capacity_positive"),
        CheckConstraint("minimum_headcount > 0", name="headcount_positive"),
        CheckConstraint(
            "effective_to IS NULL OR effective_to >= effective_from", name="effective_dates"
        ),
    )

    brand_process_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    shift_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    weekday_mask: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    holiday_policy: Mapped[str] = mapped_column(String(16), nullable=False)
    required_capacity: Mapped[int] = mapped_column(Integer, nullable=False)
    minimum_headcount: Mapped[int] = mapped_column(Integer, nullable=False)
    effective_from: Mapped[dt.date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))

    brand_process: Mapped[BrandProcess] = relationship(
        "BrandProcess",
        foreign_keys="[CoverageRule.workspace_id, CoverageRule.brand_process_id]",
        viewonly=True,
    )
    shift: Mapped[Shift] = relationship(
        "Shift",
        foreign_keys="[CoverageRule.workspace_id, CoverageRule.shift_id]",
        viewonly=True,
    )


class Holiday(MutableTenantRow):
    __tablename__ = "holidays"
    __table_args__ = table_constraints(
        UniqueConstraint("workspace_id", "date"),
        Index(None, "workspace_id", "date"),
        nonblank("name"),
    )

    date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))


class Availability(MutableTenantRow):
    __tablename__ = "availability"
    __table_args__ = table_constraints(
        workspace_fk("employee_id", "employees"),
        UniqueConstraint("workspace_id", "employee_id", "date"),
        Index(None, "workspace_id", "date"),
        CheckConstraint("available_capacity BETWEEN 0 AND 100", name="capacity_range"),
    )

    employee_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    available_capacity: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))

    employee: Mapped[Employee] = relationship(
        "Employee",
        foreign_keys="[Availability.workspace_id, Availability.employee_id]",
        viewonly=True,
    )
