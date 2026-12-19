"""Organization models."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import Boolean, CheckConstraint, Index, SmallInteger, String, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import MutableTenantRow, nonblank, table_constraints, workspace_fk


class Pod(MutableTenantRow):
    __tablename__ = "pods"
    __table_args__ = table_constraints(
        workspace_fk("lead_employee_id", "employees", use_alter=True),
        UniqueConstraint("workspace_id", "name"),
        Index(None, "workspace_id", "lead_employee_id"),
        nonblank("name"),
    )

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    lead_employee_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))

    lead_employee: Mapped[Employee | None] = relationship(
        "Employee",
        foreign_keys="[Pod.workspace_id, Pod.lead_employee_id]",
        viewonly=True,
    )


class Employee(MutableTenantRow):
    __tablename__ = "employees"
    __table_args__ = table_constraints(
        workspace_fk("pod_id", "pods"),
        UniqueConstraint("workspace_id", "code"),
        Index(None, "workspace_id", "pod_id", "active"),
        nonblank("code"),
        nonblank("name"),
        CheckConstraint("capacity BETWEEN 0 AND 100", name="capacity_range"),
        CheckConstraint("max_weekly_days IN (5,6)", name="weekly_days"),
    )

    pod_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    capacity: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default=text("100"))
    max_weekly_days: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, server_default=text("6")
    )
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    holiday_work_allowed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    comp_off_eligible: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )

    pod: Mapped[Pod] = relationship(
        "Pod",
        foreign_keys="[Employee.workspace_id, Employee.pod_id]",
        viewonly=True,
    )
