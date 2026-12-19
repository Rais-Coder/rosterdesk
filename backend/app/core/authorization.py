"""Workspace membership and resource scopes derived from trusted database rows."""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.engine import Connection

from ..models import Base


class AccessDenied(PermissionError):
    """Resource is absent or outside the caller's permitted scope."""


class RoleForbidden(AccessDenied):
    """Authenticated role lacks permission for this action."""


def table(name: str):
    return Base.metadata.tables[f"rosterdesk.{name}"]


@dataclass(frozen=True, slots=True)
class Principal:
    workspace_id: UUID
    membership_id: UUID
    subject: UUID
    role: str
    employee_id: UUID | None
    pod_id: UUID | None

    def require_manager(self) -> None:
        if self.role != "ops_manager":
            raise RoleForbidden("Manager permission required")

    def can_employee(self, row) -> bool:
        return (
            self.role == "ops_manager"
            or (self.role == "pod_lead" and row["pod_id"] == self.pod_id)
            or (self.role == "employee" and row["id"] == self.employee_id)
        )

    def can_brand(self, row) -> bool:
        return self.role == "ops_manager" or (
            self.role == "pod_lead" and row["pod_id"] == self.pod_id
        )


def active_workspaces(connection: Connection, subject: UUID):
    w, m = table("workspaces"), table("memberships")
    return (
        connection.execute(
            select(w.c.id, w.c.name, m.c.role)
            .join(m, m.c.workspace_id == w.c.id)
            .where(
                m.c.auth_user_id == subject,
                m.c.active.is_(True),
                w.c.active.is_(True),
                (w.c.expires_at.is_(None) | (w.c.expires_at > func.now())),
            )
            .order_by(w.c.name)
            .limit(100)
        )
        .mappings()
        .all()
    )


def resolve_principal(
    connection: Connection, subject: UUID, workspace_id: UUID, *, lock=False
) -> Principal:
    w, m, e, p = (table(n) for n in ("workspaces", "memberships", "employees", "pods"))
    workspace_query = select(w.c.id).where(
        w.c.id == workspace_id,
        w.c.id.in_(
            select(m.c.workspace_id).where(m.c.auth_user_id == subject, m.c.active.is_(True))
        ),
        w.c.active.is_(True),
        (w.c.expires_at.is_(None) | (w.c.expires_at > func.now())),
    )
    if lock:
        workspace_query = workspace_query.with_for_update()
    if connection.execute(workspace_query).scalar_one_or_none() is None:
        raise AccessDenied("Workspace unavailable")
    member = (
        connection.execute(
            select(m).where(
                m.c.workspace_id == workspace_id, m.c.auth_user_id == subject, m.c.active.is_(True)
            )
        )
        .mappings()
        .one_or_none()
    )
    if member is None:
        raise AccessDenied("Workspace unavailable")
    pod_id = None
    if member["employee_id"] is not None:
        employee = (
            connection.execute(
                select(e).where(
                    e.c.workspace_id == workspace_id,
                    e.c.id == member["employee_id"],
                    e.c.active.is_(True),
                )
            )
            .mappings()
            .one_or_none()
        )
        if employee is None:
            raise AccessDenied("Membership unavailable")
        pod = (
            connection.execute(
                select(p).where(
                    p.c.workspace_id == workspace_id,
                    p.c.id == employee["pod_id"],
                    p.c.active.is_(True),
                )
            )
            .mappings()
            .one_or_none()
        )
        if pod is None or (
            member["role"] == "pod_lead" and pod["lead_employee_id"] != employee["id"]
        ):
            raise AccessDenied("Membership unavailable")
        pod_id = pod["id"]
    elif member["role"] != "ops_manager":
        raise AccessDenied("Membership unavailable")
    return Principal(
        workspace_id, member["id"], subject, member["role"], member["employee_id"], pod_id
    )
