"""Common physical schema conventions for the RosterDesk PostgreSQL contract."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    MetaData,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import DeclarativeBase, Mapped, declared_attr, mapped_column, relationship

if TYPE_CHECKING:
    from .workspace import Workspace

SCHEMA = "rosterdesk"
NAMING_CONVENTION = {
    "pk": "pk_%(table_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(schema=SCHEMA, naming_convention=NAMING_CONVENTION)


class IdentityMixin:
    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)


class MutableMixin:
    version: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default=text("1"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    @declared_attr.directive
    def __mapper_args__(cls):
        # ORM row updates use optimistic version checks. Bulk writes need explicit service checks.
        return {"version_id_col": cls.version}


class TenantRow(IdentityMixin, Base):
    __abstract__ = True

    workspace_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey(f"{SCHEMA}.workspaces.id", ondelete="RESTRICT", onupdate="RESTRICT"),
        nullable=False,
    )

    @declared_attr
    def workspace(cls) -> Mapped[Workspace]:
        return relationship("Workspace", foreign_keys=[cls.workspace_id], viewonly=True)


class MutableTenantRow(MutableMixin, TenantRow):
    __abstract__ = True


def workspace_fk(column: str, parent: str, *, use_alter: bool = False) -> ForeignKeyConstraint:
    """Require references to resolve inside the same workspace."""
    return ForeignKeyConstraint(
        ["workspace_id", column],
        [f"{SCHEMA}.{parent}.workspace_id", f"{SCHEMA}.{parent}.id"],
        ondelete="RESTRICT",
        onupdate="RESTRICT",
        match="SIMPLE",
        use_alter=use_alter,
    )


def table_constraints(*constraints, tenant: bool = True, mutable: bool = True) -> tuple:
    """Common unique parent key and positive optimistic version constraint."""
    common = []
    if tenant:
        common.append(UniqueConstraint("workspace_id", "id"))
    if mutable:
        common.append(CheckConstraint("version >= 1", name="positive_version"))
    return (*common, *constraints)


def nonblank(column: str) -> CheckConstraint:
    """Require nonempty trimmed strings; nullable fields may remain SQL NULL."""
    return CheckConstraint(
        f"{column} ~ '[^[:space:]]' AND {column} !~ '^[[:space:]]|[[:space:]]$'",
        name=f"{column}_trimmed",
    )
