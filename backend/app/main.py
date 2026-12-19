"""Authenticated RosterDesk HTTP application."""

import csv
import io
import unicodedata
from contextlib import asynccontextmanager
from dataclasses import asdict
from datetime import date
from threading import Lock
from time import monotonic
from typing import Annotated
from uuid import UUID

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from starlette.concurrency import run_in_threadpool

from .api import resources, rosters
from .api.schemas import BackupRequest, Decision, EntryEdit, Generate, Leave, VersionRequest
from .core.auth import AuthenticationError, TokenVerifier
from .core.authorization import (
    AccessDenied,
    RoleForbidden,
    active_workspaces,
    resolve_principal,
    table,
)
from .core.config import Settings
from .core.database import create_runtime_engine, verify_production_runtime
from .scheduling.optimizer import SolveBusyError
from .scheduling.persistence import (
    StaleSnapshotError,
    generate_draft_async,
    load_locked,
    roster_allocations,
)
from .scheduling.validator import validate


class RateLimiter:
    def __init__(self):
        self._lock = Lock()
        self._counts = {}

    def check(self, key, limit):
        minute = int(monotonic() // 60)
        with self._lock:
            if len(self._counts) > 4096:
                self._counts = {k: v for k, v in self._counts.items() if v[0] == minute}
            old, count = self._counts.get(key, (minute, 0))
            if old != minute:
                count = 0
            if count >= limit or len(self._counts) >= 8192 and key not in self._counts:
                raise HTTPException(429, "Request limit exceeded")
            self._counts[key] = (minute, count + 1)


class RequestLimits:
    def __init__(self, app, *, hsts=False):
        self.app = app
        self.hsts = hsts

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def headers(message):
            if message["type"] == "http.response.start":
                message.setdefault("headers", []).extend(
                    [
                        (b"x-content-type-options", b"nosniff"),
                        (b"x-frame-options", b"DENY"),
                        (b"referrer-policy", b"no-referrer"),
                        (b"cache-control", b"no-store"),
                        (b"content-security-policy", b"default-src 'none'; frame-ancestors 'none'"),
                    ]
                )
                if self.hsts or scope.get("scheme") == "https":
                    message["headers"].append((b"strict-transport-security", b"max-age=31536000"))
            await send(message)

        size = 0
        messages = []
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            size += len(message.get("body", b""))
            if size > 262144 or len(messages) >= 4096:
                await JSONResponse({"detail": "Request body too large"}, status_code=413)(
                    scope, receive, headers
                )
                return
            messages.append(message)
            if not message.get("more_body", False):
                break

        async def replay():
            return messages.pop(0) if messages else await receive()

        await self.app(scope, replay, headers)


def csv_cell(value):
    text = str(value if value is not None else "")
    start = 0
    while start < len(text) and (
        text[start].isspace() or unicodedata.category(text[start]) in {"Cc", "Cf"}
    ):
        start += 1
    prefix = text[start:]
    if prefix.startswith(("=", "+", "-", "@")) or text.startswith(("\t", "\r", "\n")):
        return "'" + text
    return text


def create_app(settings: Settings | None = None, *, engine=None, verifier=None):
    config = settings or Settings()
    limiter = RateLimiter()

    @asynccontextmanager
    async def lifespan(app):
        app.state.engine = engine or create_runtime_engine(config)
        try:
            app.state.verifier = verifier or TokenVerifier(config)
            if engine is None and config.app_env == "production":
                await run_in_threadpool(verify_production_runtime, app.state.engine, config)
            yield
        finally:
            if engine is None:
                app.state.engine.dispose()

    app = FastAPI(
        title="RosterDesk API",
        version="1.0.0",
        debug=False,
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.add_middleware(RequestLimits, hsts=config.app_env == "production")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(config.cors_allowed_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.exception_handler(AuthenticationError)
    async def authentication_error(_request, _error):
        return JSONResponse(
            {"detail": "Invalid or expired credentials"},
            401,
            headers={"WWW-Authenticate": "Bearer"},
        )

    @app.exception_handler(RoleForbidden)
    async def role_error(_request, _error):
        return JSONResponse({"detail": "Action forbidden for this role"}, 403)

    @app.exception_handler(AccessDenied)
    async def access_error(_request, _error):
        return JSONResponse({"detail": "Resource unavailable"}, 404)

    @app.exception_handler(resources.ConflictError)
    @app.exception_handler(StaleSnapshotError)
    @app.exception_handler(SolveBusyError)
    async def conflict_error(_request, _error):
        return JSONResponse({"detail": str(_error)}, 409)

    @app.exception_handler(RequestValidationError)
    @app.exception_handler(ValidationError)
    async def validation_error(_request, _error):
        return JSONResponse({"detail": "Invalid request fields"}, 422)

    @app.exception_handler(ValueError)
    async def business_error(_request, _error):
        return JSONResponse({"detail": "Invalid scheduling or resource input"}, 422)

    @app.exception_handler(IntegrityError)
    async def database_conflict(_request, _error):
        return JSONResponse({"detail": "Resource constraint violated"}, 409)

    @app.exception_handler(SQLAlchemyError)
    async def database_error(_request, _error):
        return JSONResponse({"detail": "Database operation unavailable"}, 503)

    def authenticate(request: Request, authorization: Annotated[str | None, Header()] = None):
        ip = request.client.host if request.client else "unknown"
        if not authorization:
            limiter.check(("anonymous", ip), 30)
        try:
            subject = request.app.state.verifier.verify(authorization)
        except AuthenticationError:
            if authorization:
                limiter.check(("anonymous", ip), 30)
            raise
        limiter.check(("subject", subject), 120)
        return subject

    Subject = Annotated[UUID, Depends(authenticate)]

    def principal(connection, subject, workspace, *, lock=False):
        actor = resolve_principal(connection, subject, workspace, lock=lock)
        limiter.check(("workspace", workspace), 240)
        return actor

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/api/v1/workspaces")
    def workspaces(request: Request, subject: Subject):
        with request.app.state.engine.connect() as connection:
            return [dict(r) for r in active_workspaces(connection, subject)]

    prefix = "/api/v1/workspaces/{workspace_id}"

    @app.get(prefix + "/rosters")
    def list_rosters(
        request: Request, workspace_id: UUID, subject: Subject, month: date | None = None
    ):
        with request.app.state.engine.connect() as connection:
            p = principal(connection, subject, workspace_id)
            return rosters.list_rosters(connection, p, month)

    @app.post(prefix + "/rosters/generate")
    async def generate(request: Request, workspace_id: UUID, body: Generate, subject: Subject):
        def authorize():
            with request.app.state.engine.connect() as connection:
                p = principal(connection, subject, workspace_id)
                p.require_manager()
                return p.membership_id

        actor = await run_in_threadpool(authorize)
        limiter.check(("generate", workspace_id), 2)
        result, rid = await generate_draft_async(
            request.app.state.engine,
            workspace_id,
            actor,
            body.month,
            body.baseline_id,
            config.solver_max_time_seconds,
        )
        return {
            "roster_id": rid,
            "status": result.status,
            "proven": result.proven,
            "objectives": result.objectives,
            "elapsed": result.elapsed,
            "optimization_seconds": result.optimization_seconds,
            "validation_seconds": result.validation_seconds,
            "publishable": result.validation.publishable if result.validation else False,
        }

    @app.get(prefix + "/rosters/{roster_id}")
    def get_roster(request: Request, workspace_id: UUID, roster_id: UUID, subject: Subject):
        with request.app.state.engine.connect() as connection:
            return rosters.roster_view(
                connection, principal(connection, subject, workspace_id), roster_id
            )

    @app.post(prefix + "/rosters/{roster_id}/edit")
    def edit(
        request: Request, workspace_id: UUID, roster_id: UUID, body: EntryEdit, subject: Subject
    ):
        with request.app.state.engine.begin() as connection:
            return rosters.edit_entry(
                connection, principal(connection, subject, workspace_id, lock=True), roster_id, body
            )

    @app.post(prefix + "/rosters/{roster_id}/publish")
    def publish(
        request: Request,
        workspace_id: UUID,
        roster_id: UUID,
        body: VersionRequest,
        subject: Subject,
    ):
        with request.app.state.engine.begin() as connection:
            return rosters.publish(
                connection, principal(connection, subject, workspace_id, lock=True), roster_id, body
            )

    @app.get(prefix + "/rosters/{roster_id}/validate")
    def validate_roster(request: Request, workspace_id: UUID, roster_id: UUID, subject: Subject):
        with request.app.state.engine.begin() as connection:
            p = principal(connection, subject, workspace_id, lock=True)
            if p.role == "employee":
                raise RoleForbidden("Roster validation unavailable")
            roster = rosters.roster_row(connection, p, roster_id)
            snapshot = load_locked(
                connection,
                workspace_id,
                p.membership_id,
                roster["month"],
                manager_only=p.role == "ops_manager",
            )
            actual = roster_allocations(connection, workspace_id, roster_id)
            checked = validate(snapshot, actual)
            stale = roster["input_revision"] != snapshot.revision
            if p.role == "pod_lead":
                employees, bps = table("employees"), table("brand_processes")
                own = set(
                    connection.execute(
                        resources.resource_query(p, "employees").with_only_columns(employees.c.id)
                    ).scalars()
                )
                brands = set(
                    connection.execute(
                        resources.resource_query(p, "brand_processes").with_only_columns(bps.c.id)
                    ).scalars()
                )
                conflicts = [
                    c
                    for c in checked.conflicts
                    if c.employee_id in own
                    or (c.employee_id is None and c.brand_process_id in brands)
                ]
                return {
                    "publishable": False,
                    "conflicts": [asdict(c) for c in conflicts],
                    "hard_valid": all(c.category not in {"hard", "input"} for c in conflicts),
                    "stale": stale,
                }
            records_valid = checked.hard_valid
            if records_valid:
                try:
                    rosters.validate_records(connection, p, roster, snapshot, actual)
                except ValueError:
                    records_valid = False
            return {
                "publishable": records_valid and checked.publishable and not stale,
                "conflicts": [asdict(c) for c in checked.conflicts],
                "hard_valid": records_valid,
                "stale": stale,
            }

    @app.post(prefix + "/rosters/{roster_id}/backups")
    def backups(
        request: Request, workspace_id: UUID, roster_id: UUID, body: BackupRequest, subject: Subject
    ):
        with request.app.state.engine.begin() as connection:
            return rosters.backup(
                connection, principal(connection, subject, workspace_id, lock=True), roster_id, body
            )

    @app.get(prefix + "/rosters/{roster_id}/export")
    def export(request: Request, workspace_id: UUID, roster_id: UUID, subject: Subject):
        with request.app.state.engine.connect() as connection:
            view = rosters.roster_view(
                connection, principal(connection, subject, workspace_id), roster_id
            )
        lookup = {r["id"]: r for r in view["entries"]}
        if len(view["allocations"]) > 10000:
            raise HTTPException(422, "Export exceeds row limit")
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["Employee", "Date", "Brand", "Process", "Shift", "Capacity"])
        for a in view["allocations"]:
            e = lookup[a["roster_entry_id"]]
            writer.writerow(
                [
                    csv_cell(v)
                    for v in (
                        e["employee_name"],
                        e["date"],
                        a["brand_name"],
                        a["process_name"],
                        a["shift_name"],
                        a["capacity_points"],
                    )
                ]
            )
        return Response(
            output.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=roster.csv"},
        )

    @app.post(prefix + "/leave_requests")
    def leave(request: Request, workspace_id: UUID, body: Leave, subject: Subject):
        with request.app.state.engine.begin() as connection:
            return resources.create_leave(
                connection, principal(connection, subject, workspace_id, lock=True), body
            )

    @app.post(prefix + "/leave_requests/{identity}/decision")
    def decide(
        request: Request, workspace_id: UUID, identity: UUID, body: Decision, subject: Subject
    ):
        with request.app.state.engine.begin() as connection:
            return resources.decide_leave(
                connection, principal(connection, subject, workspace_id, lock=True), identity, body
            )

    @app.get(prefix + "/{resource}")
    def list_resource(
        request: Request,
        workspace_id: UUID,
        resource: str,
        subject: Subject,
        limit: Annotated[int, Query(ge=1, le=100)] = 100,
        offset: Annotated[int, Query(ge=0, le=10000)] = 0,
    ):
        with request.app.state.engine.connect() as connection:
            return resources.list_resources(
                connection, principal(connection, subject, workspace_id), resource, limit, offset
            )

    @app.post(prefix + "/{resource}")
    def create_resource(
        request: Request, workspace_id: UUID, resource: str, body: dict, subject: Subject
    ):
        with request.app.state.engine.begin() as connection:
            return resources.write_resource(
                connection, principal(connection, subject, workspace_id, lock=True), resource, body
            )

    @app.put(prefix + "/{resource}/{identity}")
    def update_resource(
        request: Request,
        workspace_id: UUID,
        resource: str,
        identity: UUID,
        body: dict,
        subject: Subject,
        expected_version: Annotated[int, Query(ge=1)],
    ):
        with request.app.state.engine.begin() as connection:
            return resources.write_resource(
                connection,
                principal(connection, subject, workspace_id, lock=True),
                resource,
                body,
                identity,
                expected_version,
            )

    return app


app = create_app()
