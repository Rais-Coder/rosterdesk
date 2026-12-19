"""Eligibility models."""

from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import Boolean, CheckConstraint, Index, SmallInteger, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import MutableTenantRow, table_constraints, workspace_fk

if TYPE_CHECKING:
    from .clients import BrandProcess, Process
    from .organization import Employee


class EmployeeSkill(MutableTenantRow):
    __tablename__ = "employee_skills"
    __table_args__ = table_constraints(
        workspace_fk("employee_id", "employees"),
        workspace_fk("process_id", "processes"),
        UniqueConstraint("workspace_id", "employee_id", "process_id"),
        Index(None, "workspace_id", "process_id"),
    )

    employee_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    process_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))

    employee: Mapped[Employee] = relationship(
        "Employee",
        foreign_keys="[EmployeeSkill.workspace_id, EmployeeSkill.employee_id]",
        viewonly=True,
    )
    process: Mapped[Process] = relationship(
        "Process",
        foreign_keys="[EmployeeSkill.workspace_id, EmployeeSkill.process_id]",
        viewonly=True,
    )


class Assignment(MutableTenantRow):
    __tablename__ = "assignments"
    __table_args__ = table_constraints(
        workspace_fk("employee_id", "employees"),
        workspace_fk("brand_process_id", "brand_processes"),
        UniqueConstraint("workspace_id", "employee_id", "brand_process_id"),
        Index(None, "workspace_id", "brand_process_id", "active"),
        CheckConstraint("capacity_points BETWEEN 1 AND 100", name="capacity_range"),
    )

    employee_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    brand_process_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    capacity_points: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, server_default=text("100")
    )
    is_backup: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))

    employee: Mapped[Employee] = relationship(
        "Employee",
        foreign_keys="[Assignment.workspace_id, Assignment.employee_id]",
        viewonly=True,
    )
    brand_process: Mapped[BrandProcess] = relationship(
        "BrandProcess",
        foreign_keys="[Assignment.workspace_id, Assignment.brand_process_id]",
        viewonly=True,
    )
