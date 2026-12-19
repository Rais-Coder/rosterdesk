"""Workspace-scoped resource reads and transactionally versioned input changes."""

from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import select

from ..core.authorization import AccessDenied, Principal, RoleForbidden, table
from ..scheduling.snapshot import json_value
from .schemas import RESOURCES, Decision, Leave


class ConflictError(RuntimeError):
    """A stale version or incompatible business state."""


def scoped_row(connection, name, workspace, identity, *, lock=False):
    relation = table(name)
    query = select(relation).where(relation.c.workspace_id == workspace, relation.c.id == identity)
    if lock:
        query = query.with_for_update()
    row = connection.execute(query).mappings().one_or_none()
    if row is None:
        raise AccessDenied("Resource unavailable")
    return row


def employee_scope(principal: Principal, relation):
    if principal.role == "ops_manager":
        return True
    if principal.role == "pod_lead":
        return relation.c.pod_id == principal.pod_id
    return relation.c.id == principal.employee_id


def resource_query(principal: Principal, name: str):
    t = table(name)
    query = select(t).where(t.c.workspace_id == principal.workspace_id)
    if principal.role == "ops_manager":
        return query
    e, b, bp, a = (table(n) for n in ("employees", "brands", "brand_processes", "assignments"))
    employee_ids = select(e.c.id).where(
        e.c.workspace_id == principal.workspace_id, employee_scope(principal, e)
    )
    assigned = select(a.c.brand_process_id).where(
        a.c.workspace_id == principal.workspace_id, a.c.employee_id.in_(employee_ids)
    )
    brand_ids = select(b.c.id).where(
        b.c.workspace_id == principal.workspace_id,
        (b.c.pod_id == principal.pod_id)
        if principal.role == "pod_lead"
        else b.c.id.in_(
            select(bp.c.brand_id).where(
                bp.c.workspace_id == principal.workspace_id, bp.c.id.in_(assigned)
            )
        ),
    )
    bp_ids = select(bp.c.id).where(
        bp.c.workspace_id == principal.workspace_id, bp.c.brand_id.in_(brand_ids)
    )
    if name == "employees":
        return query.where(employee_scope(principal, t))
    if name == "pods":
        return query.where(t.c.id == principal.pod_id)
    if name == "brands":
        return query.where(t.c.id.in_(brand_ids))
    if name == "brand_processes":
        return query.where(t.c.id.in_(bp_ids))
    if name == "coverage_rules":
        return query.where(t.c.brand_process_id.in_(bp_ids))
    if name == "assignments":
        return query.where(t.c.employee_id.in_(employee_ids), t.c.brand_process_id.in_(bp_ids))
    if "employee_id" in t.c:
        return query.where(t.c.employee_id.in_(employee_ids))
    if name == "processes":
        return query.where(
            t.c.id.in_(
                select(bp.c.process_id).where(
                    bp.c.workspace_id == principal.workspace_id, bp.c.id.in_(bp_ids)
                )
            )
        )
    if name == "shifts":
        rules = table("coverage_rules")
        return query.where(
            t.c.id.in_(
                select(rules.c.shift_id).where(
                    rules.c.workspace_id == principal.workspace_id,
                    rules.c.brand_process_id.in_(bp_ids),
                )
            )
        )
    if name == "holidays":
        return query
    raise AccessDenied("Resource unavailable")


def list_resources(connection, principal, name, limit=100, offset=0):
    if name not in RESOURCES and name != "leave_requests":
        raise AccessDenied("Resource unavailable")
    query = resource_query(principal, name)
    return [
        dict(r)
        for r in connection.execute(
            query.order_by(table(name).c.id).limit(limit).offset(offset)
        ).mappings()
    ]


def audit(connection, principal, action, name, identity, before=None, after=None):
    connection.execute(
        table("audit_logs").insert(),
        dict(
            id=uuid4(),
            workspace_id=principal.workspace_id,
            actor_id=principal.membership_id,
            action=action,
            entity_type=name,
            entity_id=identity,
            request_id=uuid4(),
            before=json_value(dict(before)) if before is not None else None,
            after=json_value(dict(after)) if after is not None else None,
        ),
    )


def mark_inputs_changed(connection, principal):
    w, r = table("workspaces"), table("rosters")
    now = datetime.now(UTC)
    revision = connection.execute(
        w.update()
        .where(w.c.id == principal.workspace_id)
        .values(input_revision=w.c.input_revision + 1, version=w.c.version + 1, updated_at=now)
        .returning(w.c.input_revision)
    ).scalar_one()
    connection.execute(
        r.update()
        .where(
            r.c.workspace_id == principal.workspace_id,
            r.c.status == "published",
            r.c.coverage_stale.is_(False),
        )
        .values(coverage_stale=True, stale_at=now, version=r.c.version + 1, updated_at=now)
    )
    return revision


def check_employee(connection, principal, identity):
    row = scoped_row(connection, "employees", principal.workspace_id, identity)
    if not row["active"] or not principal.can_employee(row):
        raise AccessDenied("Employee unavailable")
    return row


def check_brand_process(connection, principal, identity):
    bp = scoped_row(connection, "brand_processes", principal.workspace_id, identity)
    brand = scoped_row(connection, "brands", principal.workspace_id, bp["brand_id"])
    if not bp["active"] or not brand["active"] or not principal.can_brand(brand):
        raise AccessDenied("Brand process unavailable")
    return bp


def check_resource_write(connection, principal, name, values, old):
    workspace = principal.workspace_id
    if principal.role != "ops_manager":
        if principal.role != "pod_lead" or name not in {
            "employees",
            "assignments",
            "employee_skills",
            "availability",
            "weekly_off_rules",
            "employee_preferences",
        }:
            raise RoleForbidden("Manager permission required")
        if name == "employees":
            if (
                old is None
                or not principal.can_employee(old)
                or any(
                    values[k] != old[k]
                    for k in ("pod_id", "code", "name", "active", "comp_off_eligible")
                )
            ):
                raise AccessDenied("Employee change outside pod scheduling scope")
        else:
            if old is not None:
                check_employee(connection, principal, old["employee_id"])
                if name == "assignments":
                    check_brand_process(connection, principal, old["brand_process_id"])
            check_employee(connection, principal, values["employee_id"])
            if name == "assignments":
                check_brand_process(connection, principal, values["brand_process_id"])
    if "employee_id" in values:
        check_employee(connection, principal, values["employee_id"])
    if "brand_process_id" in values:
        check_brand_process(connection, principal, values["brand_process_id"])
    if "pod_id" in values:
        scoped_row(connection, "pods", workspace, values["pod_id"])
    if name == "pods" and values.get("lead_employee_id"):
        employee = scoped_row(connection, "employees", workspace, values["lead_employee_id"])
        if old is None or employee["pod_id"] != old["id"] or not employee["active"]:
            raise ValueError("Pod lead must be an active employee of that pod")
    if name == "employees" and old and old["pod_id"] != values["pod_id"]:
        p = table("pods")
        if connection.execute(
            select(p.c.id).where(p.c.workspace_id == workspace, p.c.lead_employee_id == old["id"])
        ).first():
            raise ValueError("Reassign pod lead before moving employee")
    if name == "coverage_rules" and values["active"]:
        r = table(name)
        query = select(r.c.id).where(
            r.c.workspace_id == workspace,
            r.c.active.is_(True),
            r.c.brand_process_id == values["brand_process_id"],
            r.c.shift_id == values["shift_id"],
            r.c.weekday_mask.op("&")(values["weekday_mask"]) != 0,
            (r.c.effective_to.is_(None) | (r.c.effective_to >= values["effective_from"])),
        )
        if values["effective_to"] is not None:
            query = query.where(r.c.effective_from <= values["effective_to"])
        if old:
            query = query.where(r.c.id != old["id"])
        if connection.execute(query).first():
            raise ValueError("Overlapping coverage rule")


def write_resource(connection, principal, name, payload, identity=None, expected_version=None):
    if name not in RESOURCES:
        raise AccessDenied("Resource unavailable")
    values = RESOURCES[name].model_validate(payload).model_dump()
    t = table(name)
    old = (
        scoped_row(connection, name, principal.workspace_id, identity, lock=True)
        if identity
        else None
    )
    check_resource_write(connection, principal, name, values, old)
    if old and old["version"] != expected_version:
        raise ConflictError("Resource version changed")
    if identity:
        result = (
            connection.execute(
                t.update()
                .where(
                    t.c.workspace_id == principal.workspace_id,
                    t.c.id == identity,
                    t.c.version == expected_version,
                )
                .values(**values, version=t.c.version + 1, updated_at=datetime.now(UTC))
                .returning(t)
            )
            .mappings()
            .one()
        )
    else:
        identity = uuid4()
        result = (
            connection.execute(
                t.insert()
                .values(**values, id=identity, workspace_id=principal.workspace_id)
                .returning(t)
            )
            .mappings()
            .one()
        )
    revision = mark_inputs_changed(connection, principal)
    audit(connection, principal, "update" if old else "create", name, identity, old, result)
    return {"resource": dict(result), "input_revision": revision}


def create_leave(connection, principal, request: Leave):
    employee = check_employee(connection, principal, request.employee_id)
    if request.start_date > request.end_date:
        raise ValueError("Invalid leave range")
    if request.type == "comp_off" and (
        not employee["comp_off_eligible"] or request.comp_off_source_date is None
    ):
        raise ValueError("Comp-off eligibility and worked holiday required")
    t = table("leave_requests")
    record = (
        connection.execute(
            t.insert()
            .values(
                **request.model_dump(),
                id=uuid4(),
                workspace_id=principal.workspace_id,
                status="pending",
            )
            .returning(t)
        )
        .mappings()
        .one()
    )
    revision = mark_inputs_changed(connection, principal)
    audit(connection, principal, "request_leave", "leave_requests", record["id"], after=record)
    return {"resource": dict(record), "input_revision": revision}


def decide_leave(connection, principal, identity, request: Decision):
    row = scoped_row(connection, "leave_requests", principal.workspace_id, identity, lock=True)
    employee = check_employee(connection, principal, row["employee_id"])
    if row["version"] != request.expected_version:
        raise ConflictError("Leave version changed")
    own = principal.employee_id == employee["id"]
    if request.status == "cancelled" and row["status"] == "pending":
        pass
    elif (
        principal.role not in {"ops_manager", "pod_lead"}
        or own
        or (
            row["status"] != "pending"
            and not (row["status"] == "approved" and request.status == "cancelled")
        )
    ):
        raise AccessDenied("Leave decision unavailable")
    if request.status == "approved" and row["type"] == "comp_off":
        # An explicit prior published holiday work record or confirmed boundary is required.
        h, b, r, e = (
            table(n) for n in ("holidays", "boundary_context", "rosters", "roster_entries")
        )
        source = row["comp_off_source_date"]
        workspace = principal.workspace_id
        holiday = connection.execute(
            select(h.c.id).where(
                h.c.workspace_id == workspace, h.c.date == source, h.c.active.is_(True)
            )
        ).first()
        worked = connection.execute(
            select(e.c.id)
            .join(r, (r.c.id == e.c.roster_id) & (r.c.workspace_id == e.c.workspace_id))
            .where(
                e.c.workspace_id == workspace,
                e.c.employee_id == employee["id"],
                e.c.date == source,
                e.c.work_status == "work",
                r.c.status == "published",
            )
        ).first()
        confirmed = connection.execute(
            select(b.c.id).where(
                b.c.workspace_id == workspace,
                b.c.employee_id == employee["id"],
                b.c.date == source,
                b.c.state == "work",
                b.c.active.is_(True),
            )
        ).first()
        leave = table("leave_requests")
        duplicate = connection.execute(
            select(leave.c.id).where(
                leave.c.workspace_id == workspace,
                leave.c.employee_id == employee["id"],
                leave.c.comp_off_source_date == source,
                leave.c.type == "comp_off",
                leave.c.status == "approved",
                leave.c.id != identity,
            )
        ).first()
        if duplicate:
            raise ValueError("Comp-off source was already used")
        if not employee["comp_off_eligible"] or not holiday or not (worked or confirmed):
            raise ValueError("Comp-off source work has not been confirmed")
    t = table("leave_requests")
    result = (
        connection.execute(
            t.update()
            .where(
                t.c.workspace_id == principal.workspace_id,
                t.c.id == identity,
                t.c.version == request.expected_version,
            )
            .values(
                status=request.status,
                decided_by=principal.membership_id,
                decided_at=datetime.now(UTC),
                version=t.c.version + 1,
                updated_at=datetime.now(UTC),
            )
            .returning(t)
        )
        .mappings()
        .one()
    )
    revision = mark_inputs_changed(connection, principal)
    audit(connection, principal, "decide_leave", "leave_requests", identity, row, result)
    return {"resource": dict(result), "input_revision": revision}
