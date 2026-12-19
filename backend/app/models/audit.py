"""Audit models."""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING, Any
from uuid import UUID

from sqlalchemy import CheckConstraint, Date, DateTime, Index, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import TenantRow, nonblank, table_constraints, workspace_fk

if TYPE_CHECKING:
    from .calendar import Shift
    from .clients import BrandProcess
    from .organization import Employee
    from .rosters import Roster
    from .workspace import Membership


class Conflict(TenantRow):
    __tablename__ = "conflicts"
    __table_args__ = table_constraints(
        workspace_fk("roster_id", "rosters"),
        workspace_fk("employee_id", "employees"),
        workspace_fk("brand_process_id", "brand_processes"),
        workspace_fk("shift_id", "shifts"),
        Index(None, "workspace_id", "roster_id", "severity", "date"),
        Index(None, "workspace_id", "employee_id"),
        Index(None, "workspace_id", "brand_process_id"),
        Index(None, "workspace_id", "shift_id"),
        nonblank("type"),
        nonblank("severity"),
        CheckConstraint("severity IN ('critical','warning','info')", name="severity_valid"),
        CheckConstraint("jsonb_typeof(details) = 'object'", name="details_object"),
        mutable=False,
    )

    roster_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    type: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    details: Mapped[dict[str, Any]] = mapped_column(JSONB(none_as_null=True), nullable=False)
    employee_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), nullable=True)
    brand_process_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), nullable=True)
    shift_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), nullable=True)

    roster: Mapped[Roster] = relationship(
        "Roster",
        foreign_keys="[Conflict.workspace_id, Conflict.roster_id]",
        viewonly=True,
    )
    employee: Mapped[Employee | None] = relationship(
        "Employee",
        foreign_keys="[Conflict.workspace_id, Conflict.employee_id]",
        viewonly=True,
    )
    brand_process: Mapped[BrandProcess | None] = relationship(
        "BrandProcess",
        foreign_keys="[Conflict.workspace_id, Conflict.brand_process_id]",
        viewonly=True,
    )
    shift: Mapped[Shift | None] = relationship(
        "Shift",
        foreign_keys="[Conflict.workspace_id, Conflict.shift_id]",
        viewonly=True,
    )


class AuditLog(TenantRow):
    __tablename__ = "audit_logs"
    __table_args__ = table_constraints(
        workspace_fk("actor_id", "memberships"),
        Index(None, "workspace_id", "created_at"),
        Index(None, "workspace_id", "entity_type", "entity_id"),
        Index(None, "workspace_id", "actor_id"),
        nonblank("action"),
        nonblank("entity_type"),
        CheckConstraint("before IS NULL OR jsonb_typeof(before) = 'object'", name="before_object"),
        CheckConstraint("after IS NULL OR jsonb_typeof(after) = 'object'", name="after_object"),
        mutable=False,
    )

    actor_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), nullable=True)
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    entity_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), nullable=True)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    before: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True), nullable=True)
    after: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    request_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)

    actor: Mapped[Membership | None] = relationship(
        "Membership",
        foreign_keys="[AuditLog.workspace_id, AuditLog.actor_id]",
        viewonly=True,
    )
