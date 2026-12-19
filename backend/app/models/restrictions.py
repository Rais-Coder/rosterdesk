"""Restrictions models."""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Index,
    SmallInteger,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import MutableTenantRow, nonblank, table_constraints, workspace_fk

if TYPE_CHECKING:
    from .calendar import Shift
    from .organization import Employee
    from .workspace import Membership


class LeaveRequest(MutableTenantRow):
    __tablename__ = "leave_requests"
    __table_args__ = table_constraints(
        workspace_fk("employee_id", "employees"),
        workspace_fk("decided_by", "memberships"),
        Index(None, "workspace_id", "employee_id", "start_date", "end_date"),
        Index(None, "workspace_id", "status"),
        Index(None, "workspace_id", "decided_by"),
        nonblank("type"),
        nonblank("status"),
        nonblank("reason"),
        CheckConstraint("start_date <= end_date", name="leave_dates"),
        CheckConstraint("type IN ('leave','comp_off')", name="type_valid"),
        CheckConstraint(
            "status IN ('pending','approved','rejected','cancelled')", name="status_valid"
        ),
        CheckConstraint(
            "status NOT IN ('approved','rejected') "
            "OR (decided_by IS NOT NULL AND decided_at IS NOT NULL)",
            name="decision_required",
        ),
        CheckConstraint(
            "type <> 'comp_off' OR status <> 'approved' OR comp_off_source_date IS NOT NULL",
            name="comp_off_source_required",
        ),
    )

    employee_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    start_date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    end_date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    type: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="pending")
    decided_by: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), nullable=True)
    decided_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    comp_off_source_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)

    employee: Mapped[Employee] = relationship(
        "Employee",
        foreign_keys="[LeaveRequest.workspace_id, LeaveRequest.employee_id]",
        viewonly=True,
    )
    decision_actor: Mapped[Membership | None] = relationship(
        "Membership",
        foreign_keys="[LeaveRequest.workspace_id, LeaveRequest.decided_by]",
        viewonly=True,
    )


class WeeklyOffRule(MutableTenantRow):
    __tablename__ = "weekly_off_rules"
    __table_args__ = table_constraints(
        workspace_fk("employee_id", "employees"),
        UniqueConstraint("workspace_id", "employee_id", "weekday", "effective_from"),
        Index(None, "workspace_id", "employee_id", "effective_from", "effective_to"),
        CheckConstraint("weekday BETWEEN 0 AND 6", name="weekday_range"),
        CheckConstraint(
            "effective_to IS NULL OR effective_to >= effective_from", name="effective_dates"
        ),
    )

    employee_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    weekday: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    effective_from: Mapped[dt.date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))

    employee: Mapped[Employee] = relationship(
        "Employee",
        foreign_keys="[WeeklyOffRule.workspace_id, WeeklyOffRule.employee_id]",
        viewonly=True,
    )


class EmployeePreference(MutableTenantRow):
    __tablename__ = "employee_preferences"
    __table_args__ = table_constraints(
        workspace_fk("employee_id", "employees"),
        UniqueConstraint("workspace_id", "employee_id", "weekday", "effective_from"),
        Index(None, "workspace_id", "employee_id", "effective_from", "effective_to"),
        CheckConstraint("weekday BETWEEN 0 AND 6", name="weekday_range"),
        CheckConstraint(
            "effective_to IS NULL OR effective_to >= effective_from", name="effective_dates"
        ),
    )

    employee_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    weekday: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    effective_from: Mapped[dt.date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))

    employee: Mapped[Employee] = relationship(
        "Employee",
        foreign_keys="[EmployeePreference.workspace_id, EmployeePreference.employee_id]",
        viewonly=True,
    )


class BoundaryContext(MutableTenantRow):
    __tablename__ = "boundary_context"
    __table_args__ = table_constraints(
        workspace_fk("employee_id", "employees"),
        workspace_fk("shift_id", "shifts"),
        UniqueConstraint("workspace_id", "employee_id", "date"),
        Index(None, "workspace_id", "date"),
        Index(None, "workspace_id", "shift_id"),
        nonblank("state"),
        nonblank("source"),
        CheckConstraint("state IN ('work','off','unknown')", name="state_valid"),
        CheckConstraint("source IN ('fictional','confirmed')", name="source_valid"),
        CheckConstraint(
            "(state = 'work' AND shift_id IS NOT NULL AND start_at IS NOT NULL "
            "AND end_at IS NOT NULL AND end_at > start_at) OR "
            "(state IN ('off','unknown') AND shift_id IS NULL "
            "AND start_at IS NULL AND end_at IS NULL)",
            name="work_interval",
        ),
    )

    employee_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    state: Mapped[str] = mapped_column(String(12), nullable=False)
    shift_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), nullable=True)
    start_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    end_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))

    employee: Mapped[Employee] = relationship(
        "Employee",
        foreign_keys="[BoundaryContext.workspace_id, BoundaryContext.employee_id]",
        viewonly=True,
    )
    shift: Mapped[Shift | None] = relationship(
        "Shift",
        foreign_keys="[BoundaryContext.workspace_id, BoundaryContext.shift_id]",
        viewonly=True,
    )
