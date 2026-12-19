"""Clients models."""

from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import Boolean, CheckConstraint, Index, SmallInteger, String, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import MutableTenantRow, nonblank, table_constraints, workspace_fk

if TYPE_CHECKING:
    from .organization import Pod


class Brand(MutableTenantRow):
    __tablename__ = "brands"
    __table_args__ = table_constraints(
        workspace_fk("pod_id", "pods"),
        UniqueConstraint("workspace_id", "name"),
        Index(None, "workspace_id", "pod_id", "active"),
        nonblank("name"),
    )

    pod_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))

    pod: Mapped[Pod] = relationship(
        "Pod",
        foreign_keys="[Brand.workspace_id, Brand.pod_id]",
        viewonly=True,
    )


class Process(MutableTenantRow):
    __tablename__ = "processes"
    __table_args__ = table_constraints(
        UniqueConstraint("workspace_id", "code"),
        Index(None, "workspace_id", "active"),
        nonblank("code"),
        nonblank("name"),
    )

    code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))


class BrandProcess(MutableTenantRow):
    __tablename__ = "brand_processes"
    __table_args__ = table_constraints(
        workspace_fk("brand_id", "brands"),
        workspace_fk("process_id", "processes"),
        UniqueConstraint("workspace_id", "brand_id", "process_id"),
        Index(None, "workspace_id", "process_id"),
        nonblank("coverage_mode"),
        CheckConstraint("coverage_mode IN ('fractional','dedicated')", name="coverage_mode_valid"),
        CheckConstraint("min_allocation BETWEEN 1 AND 100", name="min_allocation_range"),
        CheckConstraint(
            "coverage_mode <> 'dedicated' OR min_allocation = 100", name="dedicated_allocation"
        ),
    )

    brand_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    process_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    coverage_mode: Mapped[str] = mapped_column(String(16), nullable=False)
    min_allocation: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, server_default=text("20")
    )
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))

    brand: Mapped[Brand] = relationship(
        "Brand",
        foreign_keys="[BrandProcess.workspace_id, BrandProcess.brand_id]",
        viewonly=True,
    )
    process: Mapped[Process] = relationship(
        "Process",
        foreign_keys="[BrandProcess.workspace_id, BrandProcess.process_id]",
        viewonly=True,
    )
