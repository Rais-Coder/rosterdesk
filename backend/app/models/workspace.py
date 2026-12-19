"""Workspace identity and membership models."""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Index,
    SmallInteger,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import (
    Base,
    IdentityMixin,
    MutableMixin,
    MutableTenantRow,
    nonblank,
    table_constraints,
    workspace_fk,
)

if TYPE_CHECKING:
    from .organization import Employee


class Workspace(MutableMixin, IdentityMixin, Base):
    __tablename__ = "workspaces"
    __table_args__ = table_constraints(
        Index(None, "active", "expires_at"),
        nonblank("name"),
        CheckConstraint("is_demo = (expires_at IS NOT NULL)", name="demo_expiry"),
        CheckConstraint("input_revision >= 1", name="input_revision_positive"),
        CheckConstraint("rest_minutes BETWEEN 0 AND 1440", name="rest_range"),
        tenant=False,
    )

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    expires_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    input_revision: Mapped[int] = mapped_column(
        BigInteger, nullable=False, server_default=text("1")
    )
    rest_minutes: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, server_default=text("660")
    )
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))


class Membership(MutableTenantRow):
    __tablename__ = "memberships"
    __table_args__ = table_constraints(
        workspace_fk("employee_id", "employees"),
        UniqueConstraint("workspace_id", "auth_user_id"),
        Index(None, "workspace_id", "auth_user_id", "active"),
        nonblank("role"),
        CheckConstraint("role IN ('ops_manager','pod_lead','employee')", name="role_valid"),
        CheckConstraint(
            "role = 'ops_manager' OR employee_id IS NOT NULL", name="employee_required"
        ),
        Index(
            "uq_memberships_workspace_employee",
            "workspace_id",
            "employee_id",
            unique=True,
            postgresql_where=text("employee_id IS NOT NULL"),
        ),
    )

    auth_user_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    employee_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))

    employee: Mapped[Employee | None] = relationship(
        "Employee",
        foreign_keys="[Membership.workspace_id, Membership.employee_id]",
        viewonly=True,
    )
