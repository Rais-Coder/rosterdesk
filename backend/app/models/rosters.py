"""Rosters models."""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING, Any
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Index,
    Integer,
    SmallInteger,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import MutableTenantRow, TenantRow, nonblank, table_constraints, workspace_fk

if TYPE_CHECKING:
    from .calendar import Shift
    from .clients import BrandProcess
    from .organization import Employee
    from .workspace import Membership


class Roster(MutableTenantRow):
    __tablename__ = "rosters"
    __table_args__ = table_constraints(
        workspace_fk("published_by", "memberships"),
        workspace_fk("previous_roster_id", "rosters"),
        UniqueConstraint("workspace_id", "month", "revision_no"),
        Index(None, "workspace_id", "month", "status"),
        Index(None, "workspace_id", "published_by"),
        Index(None, "workspace_id", "previous_roster_id"),
        nonblank("status"),
        nonblank("solver_status"),
        CheckConstraint("EXTRACT(DAY FROM month) = 1", name="month_first_day"),
        CheckConstraint("revision_no >= 1", name="revision_no_positive"),
        CheckConstraint("input_revision >= 1", name="input_revision_positive"),
        CheckConstraint(
            "status IN ('draft','published','superseded','archived')", name="status_valid"
        ),
        CheckConstraint(
            "solver_status IS NULL OR solver_status IN "
            "('OPTIMAL','FEASIBLE','INFEASIBLE','UNKNOWN','MODEL_INVALID')",
            name="solver_status_valid",
        ),
        CheckConstraint(
            "status NOT IN ('published','superseded') "
            "OR (published_at IS NOT NULL AND published_by IS NOT NULL)",
            name="publication_required",
        ),
        CheckConstraint(
            "status <> 'superseded' OR superseded_at IS NOT NULL", name="superseded_time"
        ),
        CheckConstraint("NOT coverage_stale OR stale_at IS NOT NULL", name="stale_time"),
        Index(
            "uq_rosters_active_published_month",
            "workspace_id",
            "month",
            unique=True,
            postgresql_where=text("status = 'published'"),
        ),
    )

    month: Mapped[dt.date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="draft")
    input_revision: Mapped[int] = mapped_column(BigInteger, nullable=False)
    solver_status: Mapped[str | None] = mapped_column(String(16), nullable=True)
    published_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    published_by: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), nullable=True)
    superseded_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    coverage_stale: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    stale_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    previous_roster_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), nullable=True)
    revision_no: Mapped[int] = mapped_column(Integer, nullable=False)

    publisher: Mapped[Membership | None] = relationship(
        "Membership",
        foreign_keys="[Roster.workspace_id, Roster.published_by]",
        viewonly=True,
    )
    previous_roster: Mapped[Roster | None] = relationship(
        "Roster",
        foreign_keys="[Roster.workspace_id, Roster.previous_roster_id]",
        remote_side="[Roster.workspace_id, Roster.id]",
        viewonly=True,
    )


class RosterInputSnapshot(TenantRow):
    __tablename__ = "roster_input_snapshots"
    __table_args__ = table_constraints(
        workspace_fk("roster_id", "rosters"),
        UniqueConstraint("workspace_id", "roster_id", "snapshot_no"),
        Index(None, "workspace_id", "roster_id", "input_revision"),
        nonblank("purpose"),
        CheckConstraint("input_revision >= 1", name="input_revision_positive"),
        CheckConstraint("snapshot_no >= 1", name="snapshot_no_positive"),
        CheckConstraint("schema_version >= 1", name="schema_version_positive"),
        CheckConstraint("purpose IN ('generated','edited','published')", name="purpose_valid"),
        CheckConstraint("jsonb_typeof(payload) = 'object'", name="payload_object"),
        Index(
            "uq_roster_input_snapshots_published",
            "workspace_id",
            "roster_id",
            unique=True,
            postgresql_where=text("purpose = 'published'"),
        ),
        mutable=False,
    )

    roster_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    input_revision: Mapped[int] = mapped_column(BigInteger, nullable=False)
    snapshot_no: Mapped[int] = mapped_column(Integer, nullable=False)
    schema_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    purpose: Mapped[str] = mapped_column(String(16), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB(none_as_null=True), nullable=False)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    roster: Mapped[Roster] = relationship(
        "Roster",
        foreign_keys="[RosterInputSnapshot.workspace_id, RosterInputSnapshot.roster_id]",
        viewonly=True,
    )


class RosterEntry(MutableTenantRow):
    __tablename__ = "roster_entries"
    __table_args__ = table_constraints(
        workspace_fk("roster_id", "rosters"),
        workspace_fk("employee_id", "employees"),
        UniqueConstraint("workspace_id", "roster_id", "employee_id", "date"),
        Index(None, "workspace_id", "roster_id", "date"),
        Index(None, "workspace_id", "employee_id", "date"),
        nonblank("work_status"),
        CheckConstraint(
            "work_status IN ('work','off','leave','comp_off','holiday','unavailable')",
            name="work_status_valid",
        ),
    )

    roster_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    employee_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    work_status: Mapped[str] = mapped_column(String(16), nullable=False)

    roster: Mapped[Roster] = relationship(
        "Roster",
        foreign_keys="[RosterEntry.workspace_id, RosterEntry.roster_id]",
        viewonly=True,
    )
    employee: Mapped[Employee] = relationship(
        "Employee",
        foreign_keys="[RosterEntry.workspace_id, RosterEntry.employee_id]",
        viewonly=True,
    )


class RosterAllocation(MutableTenantRow):
    __tablename__ = "roster_allocations"
    __table_args__ = table_constraints(
        workspace_fk("roster_entry_id", "roster_entries"),
        workspace_fk("brand_process_id", "brand_processes"),
        workspace_fk("shift_id", "shifts"),
        UniqueConstraint("workspace_id", "roster_entry_id", "brand_process_id", "shift_id"),
        Index(None, "workspace_id", "brand_process_id", "shift_id"),
        Index(None, "workspace_id", "shift_id"),
        CheckConstraint("capacity_points BETWEEN 1 AND 100", name="capacity_range"),
    )

    roster_entry_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    brand_process_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    shift_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    capacity_points: Mapped[int] = mapped_column(SmallInteger, nullable=False)

    roster_entry: Mapped[RosterEntry] = relationship(
        "RosterEntry",
        foreign_keys="[RosterAllocation.workspace_id, RosterAllocation.roster_entry_id]",
        viewonly=True,
    )
    brand_process: Mapped[BrandProcess] = relationship(
        "BrandProcess",
        foreign_keys="[RosterAllocation.workspace_id, RosterAllocation.brand_process_id]",
        viewonly=True,
    )
    shift: Mapped[Shift] = relationship(
        "Shift",
        foreign_keys="[RosterAllocation.workspace_id, RosterAllocation.shift_id]",
        viewonly=True,
    )
