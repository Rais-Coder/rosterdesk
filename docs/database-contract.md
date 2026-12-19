# PostgreSQL physical database contract

G1 approved design; G2-C implements the SQLAlchemy metadata in `backend/app/models/`. All 23 tables are registered under the `rosterdesk` schema. PostgreSQL DDL compilation and metadata tests run offline; no migration or table creation was executed. Requirements E02, E03, S04, S10–S19 and scheduling inputs M02–M19.

## Common physical conventions

Every table has id UUID primary key (application-generated UUIDv4, no SQL default). Every table except workspaces has non-null workspace_id UUID FK workspaces(id) ON DELETE RESTRICT and UNIQUE(workspace_id,id); all dependent references below are composite (workspace_id, referenced_id) → (workspace_id,id), ON DELETE RESTRICT and ON UPDATE RESTRICT. Nullable reference uses MATCH SIMPLE, workspace always non-null. Each mutable table (including workspaces and rosters, excluding immutable snapshots/audit and derived conflicts) has version bigint NOT NULL DEFAULT 1 CHECK version>=1, incremented on update. Mutable rows have created_at and updated_at timestamptz NOT NULL DEFAULT now(); updated_at maintained transactionally. Immutable snapshots and audit have only their explicit created_at; derived conflicts have no version/timestamps and are replaced within a draft transaction. Every column is NOT NULL without default unless marked ? (nullable, default NULL) or =value. All varchar fields require nonblank trimmed strings when present; UUID foreign keys are indexed by workspace and referencing column, unless already covered by another leading index. All date ranges inclusive. Runtime grants R=SELECT, I=INSERT, U=UPDATE, D=DELETE; application authorization is additionally required. All tables use private schema rosterdesk. No physical deletion of business entities or published history by ordinary runtime; active flags archive, leave cancelled, roster draft archived. Draft allocation/conflict replacement scoped to locked draft; no deletion from historical snapshots. No cascades; teardown/purging expired isolated demo performed only by separately authorized maintenance owner with ordered deletes and retention decision, never ordinary runtime. Defaults and checks below augment common conventions.

## Table definitions

### `workspaces`

- Purpose: Tenant, policy and revision.
- Columns: name varchar(120); is_demo boolean=false; expires_at timestamptz?; input_revision bigint=1; rest_minutes smallint=660; active boolean=true.
- Foreign keys: —.
- Additional checks: demo expiry required iff demo; revision ≥1; rest 0..1440.
- Unique constraints: —.
- Indexes: (active,expires_at).
- Runtime permissions: R/U policy and revision; I only trusted provisioning.

### `memberships`

- Purpose: Trusted identity and role.
- Columns: auth_user_id uuid; role varchar(20); employee_id uuid?; active boolean=true.
- Foreign keys: employee_id→employees.
- Additional checks: role in ops_manager/pod_lead/employee; employee_id required for lead/employee.
- Unique constraints: (workspace_id,auth_user_id); (workspace_id,employee_id) where nonnull.
- Indexes: (auth_user_id,active).
- Runtime permissions: R only; I/U restricted to separate authorized provisioning operator.

### `pods`

- Purpose: Organization.
- Columns: name varchar(120); lead_employee_id uuid?; active boolean=true.
- Foreign keys: lead_employee_id→employees.
- Additional checks: lead must belong to same pod; active pod lead set before use.
- Unique constraints: (workspace_id,name).
- Indexes: (workspace_id,lead_employee_id).
- Runtime permissions: R/I/U.

### `employees`

- Purpose: Staff and capacity.
- Columns: pod_id uuid; code varchar(32); name varchar(120); capacity smallint=100; max_weekly_days smallint=6; active boolean=true; holiday_work_allowed boolean=false; comp_off_eligible boolean=false.
- Foreign keys: pod_id→pods.
- Additional checks: capacity 0..100; max_weekly_days in (5,6).
- Unique constraints: (workspace_id,code).
- Indexes: (workspace_id,pod_id,active).
- Runtime permissions: R/I/U.

### `brands`

- Purpose: Client accounts.
- Columns: pod_id uuid; name varchar(120); active boolean=true.
- Foreign keys: pod_id→pods.
- Additional checks: —.
- Unique constraints: (workspace_id,name).
- Indexes: (workspace_id,pod_id,active).
- Runtime permissions: R/I/U.

### `processes`

- Purpose: Process catalog.
- Columns: code varchar(32); name varchar(120); active boolean=true.
- Foreign keys: —.
- Additional checks: —.
- Unique constraints: (workspace_id,code).
- Indexes: (workspace_id,active).
- Runtime permissions: R/I/U.

### `brand_processes`

- Purpose: Per-client processes.
- Columns: brand_id uuid; process_id uuid; coverage_mode varchar(16); min_allocation smallint=20; active boolean=true.
- Foreign keys: brand_id→brands; process_id→processes.
- Additional checks: coverage_mode fractional/dedicated; min 1..100; dedicated=100.
- Unique constraints: (workspace_id,brand_id,process_id).
- Indexes: (workspace_id,process_id).
- Runtime permissions: R/I/U.

### `employee_skills`

- Purpose: Explicit skill eligibility.
- Columns: employee_id uuid; process_id uuid; active boolean=true.
- Foreign keys: employee_id→employees; process_id→processes.
- Additional checks: —.
- Unique constraints: (workspace_id,employee_id,process_id).
- Indexes: (workspace_id,process_id).
- Runtime permissions: R/I/U.

### `assignments`

- Purpose: Explicit primary and backup eligibility.
- Columns: employee_id uuid; brand_process_id uuid; capacity_points smallint=100; is_backup boolean=false; active boolean=true.
- Foreign keys: employee_id→employees; brand_process_id→brand_processes.
- Additional checks: capacity_points 1..100.
- Unique constraints: (workspace_id,employee_id,brand_process_id).
- Indexes: (workspace_id,brand_process_id,active).
- Runtime permissions: R/I/U.

### `shifts`

- Purpose: Shift catalog.
- Columns: name varchar(80); start_time time; end_time time; timezone varchar(64)='Asia/Kolkata'; active boolean=true.
- Foreign keys: —.
- Additional checks: start ≠ end; timezone Asia/Kolkata.
- Unique constraints: (workspace_id,name).
- Indexes: (workspace_id,active).
- Runtime permissions: R/I/U.

### `coverage_rules`

- Purpose: Effective demand per slot.
- Columns: brand_process_id uuid; shift_id uuid; weekday_mask smallint; holiday_policy varchar(16); required_capacity integer; minimum_headcount integer; effective_from date; effective_to date?; active boolean=true.
- Foreign keys: brand_process_id→brand_processes; shift_id→shifts.
- Additional checks: mask 1..127 Mon bit 0; holiday include/exclude; demand/headcount >0; effective_to ≥ effective_from.
- Unique constraints: (workspace_id,brand_process_id,shift_id,effective_from,weekday_mask).
- Indexes: (workspace_id,brand_process_id,shift_id,effective_from,effective_to).
- Runtime permissions: R/I/U.

### `holidays`

- Purpose: Local public holiday.
- Columns: date date; name varchar(120); active boolean=true.
- Foreign keys: —.
- Additional checks: —.
- Unique constraints: (workspace_id,date).
- Indexes: (workspace_id,date).
- Runtime permissions: R/I/U.

### `availability`

- Purpose: Date capacity override.
- Columns: employee_id uuid; date date; available_capacity smallint; active boolean=true.
- Foreign keys: employee_id→employees.
- Additional checks: capacity 0..100.
- Unique constraints: (workspace_id,employee_id,date).
- Indexes: (workspace_id,date).
- Runtime permissions: R/I/U.

### `leave_requests`

- Purpose: Leave and explicit approved comp-off.
- Columns: employee_id uuid; start_date date; end_date date; type varchar(16); status varchar(16)='pending'; decided_by uuid?; decided_at timestamptz?; reason varchar(500)?; comp_off_source_date date?.
- Foreign keys: employee_id→employees; decided_by→memberships.
- Additional checks: start≤end; type leave/comp_off; status pending/approved/rejected/cancelled; approved/rejected decision actor+time required; comp-off source date required for approved comp-off.
- Unique constraints: —.
- Indexes: (workspace_id,employee_id,start_date,end_date); (workspace_id,status).
- Runtime permissions: R/I/U.

### `weekly_off_rules`

- Purpose: Fixed weekday restrictions.
- Columns: employee_id uuid; weekday smallint; effective_from date; effective_to date?; active boolean=true.
- Foreign keys: employee_id→employees.
- Additional checks: weekday 0..6; effective date order.
- Unique constraints: (workspace_id,employee_id,weekday,effective_from).
- Indexes: (workspace_id,employee_id,effective_from,effective_to).
- Runtime permissions: R/I/U.

### `employee_preferences`

- Purpose: Soft preferred off.
- Columns: employee_id uuid; weekday smallint; effective_from date; effective_to date?; active boolean=true.
- Foreign keys: employee_id→employees.
- Additional checks: weekday 0..6; date order.
- Unique constraints: (workspace_id,employee_id,weekday,effective_from).
- Indexes: (workspace_id,employee_id,effective_from,effective_to).
- Runtime permissions: R/I/U.

### `boundary_context`

- Purpose: Explicit fictional or confirmed work/off context.
- Columns: employee_id uuid; date date; state varchar(12); shift_id uuid?; start_at timestamptz?; end_at timestamptz?; source varchar(16); active boolean=true.
- Foreign keys: employee_id→employees; shift_id→shifts.
- Additional checks: state work/off/unknown; work requires shift and start/end ordered; off/unknown have no shift/times; source fictional/confirmed.
- Unique constraints: (workspace_id,employee_id,date).
- Indexes: (workspace_id,date).
- Runtime permissions: R/I/U.

### `rosters`

- Purpose: Versioned monthly draft and publication metadata.
- Columns: month date; status varchar(16)='draft'; input_revision bigint; solver_status varchar(16)?; published_at timestamptz?; published_by uuid?; superseded_at timestamptz?; coverage_stale boolean=false; stale_at timestamptz?; previous_roster_id uuid?; revision_no integer.
- Foreign keys: published_by→memberships; previous_roster_id→rosters.
- Additional checks: month first day; revision_no≥1; input_revision≥1 (G2-C clarification: copied workspace revisions must obey the same positive-counter invariant as workspaces and snapshots); status draft/published/superseded/archived; solver enum OPTIMAL/FEASIBLE/INFEASIBLE/UNKNOWN/MODEL_INVALID or null; published/superseded require published_at/by; superseded requires superseded_at; stale requires stale_at.
- Unique constraints: (workspace_id,month,revision_no); partial (workspace_id,month) where status='published'.
- Indexes: (workspace_id,month,status).
- Runtime permissions: R/I/U metadata and draft only.

### `roster_input_snapshots`

- Purpose: Immutable validation context by roster and revision.
- Columns: roster_id uuid; input_revision bigint; snapshot_no integer; schema_version integer=1; purpose varchar(16); payload jsonb; created_at timestamptz=now().
- Foreign keys: roster_id→rosters.
- Additional checks: revision/snapshot/schema ≥1; purpose generated/edited/published; payload object.
- Unique constraints: (workspace_id,roster_id,snapshot_no); partial (workspace_id,roster_id) where purpose='published'.
- Indexes: (workspace_id,roster_id,input_revision).
- Runtime permissions: R/I; immutable.

### `roster_entries`

- Purpose: One employee/date per roster.
- Columns: roster_id uuid; employee_id uuid; date date; work_status varchar(16).
- Foreign keys: roster_id→rosters; employee_id→employees.
- Additional checks: status work/off/leave/comp_off/holiday/unavailable; date in roster month transactionally.
- Unique constraints: (workspace_id,roster_id,employee_id,date).
- Indexes: (workspace_id,roster_id,date); (workspace_id,employee_id,date).
- Runtime permissions: R/I/U draft only.

### `roster_allocations`

- Purpose: Positive actual allocation.
- Columns: roster_entry_id uuid; brand_process_id uuid; shift_id uuid; capacity_points smallint.
- Foreign keys: roster_entry_id→roster_entries; brand_process_id→brand_processes; shift_id→shifts.
- Additional checks: capacity_points 1..100.
- Unique constraints: (workspace_id,roster_entry_id,brand_process_id,shift_id).
- Indexes: (workspace_id,brand_process_id,shift_id).
- Runtime permissions: R/I/U/D draft only.

### `conflicts`

- Purpose: Structured validation findings.
- Columns: roster_id uuid; date date?; type varchar(64); severity varchar(16); details jsonb; employee_id uuid?; brand_process_id uuid?; shift_id uuid?.
- Foreign keys: roster_id→rosters; employee_id→employees; brand_process_id→brand_processes; shift_id→shifts.
- Additional checks: severity critical/warning/info; details object.
- Unique constraints: —.
- Indexes: (workspace_id,roster_id,severity,date).
- Runtime permissions: R/I/D draft recalculation only.

### `audit_logs`

- Purpose: Append-only actor event.
- Columns: actor_id uuid?; action varchar(80); entity_id uuid?; entity_type varchar(64); before jsonb?; after jsonb?; created_at timestamptz=now(); request_id uuid.
- Foreign keys: actor_id→memberships.
- Additional checks: actor null only trusted system event; before/after redacted objects if present.
- Unique constraints: —.
- Indexes: (workspace_id,created_at); (workspace_id,entity_type,entity_id).
- Runtime permissions: R/I only.

## Cross-row invariants and migration order

Create workspaces, pods without lead FK, employees, then add composite pod lead FK after both tables exist. Initially lead nullable during creation, set before activation in same transaction; enforce lead employee.pod_id equals pod.id under workspace lock (deferred constraint trigger or service+trigger). Membership lead must match active pod lead. Archive employees/pods with dependent scheduling inputs atomically or reject until reassigned. Membership roles mutated only by trusted provisioning/admin workflow outside public API; runtime uses SELECT and no direct membership I/U in initial reviewer-account design. For self-service later, separately scoped provisioning identity/function with fixed server-assigned role; never grant arbitrary runtime membership writes. Leave decision actor is membership, enforce employee_id differs from target employee, role/pod scope and approved comp-off explicit eligibility/source worked holiday and no duplicate approved claim for same source date. G1 does not implement accrual ledger.

Reject contradictory or overlapping active effective coverage rules for same brand_process/shift when date ranges overlap and weekday masks intersect (even if demand equal, require canonical single rule). Distinct weekdays may have overlapping date ranges. Use transactional workspace lock for concurrent rule edits and validator check; G2 tests concurrent inserts. Reject overlapping active weekly-off/preference duplicates for same employee/day. Demand and model caps in scheduling specification enforced at service boundary. Ensure roster_entry date matches roster month, allocation eligibility/current restrictions and cross-row totals at service transaction and independent validation. Add DB triggers protecting published entries, allocations, conflicts, immutable snapshots and published roster immutable metadata; allow only status published→superseded and operational stale markers/version on published rows. Restrict grant columns for mutable state where feasible; runtime cannot disable triggers or own schema. Historical snapshot JSON contains canonical input schema/version, employee names/codes and rules, skills, assignments, shift timestamps, leave/availability/holiday/comp-off restrictions, effective demand, rest and weekly policy, boundary context and adjacent published roster IDs/versions, validator version/results, actual derived totals and solver metadata. Include only required fictional/operational context, exclude tokens and private reasons. Append snapshot after generation/edit and final validation at publication. Snapshot never mutated; historical displays use snapshot rather than current mutable labels. Published conflicts and entries remain immutable. Stale operational assessment computed separately from current inputs, preserving original findings.

## Transaction and concurrency policy

1. Authenticate and authorize workspace, resource and requested operation. Begin transaction and lock workspace first; recheck active membership/role within lock for mutations.
2. Lock target roster second (all affected rosters sorted by UUID), then dependent rows in stable table/UUID order. Expected version checks return 409 on mismatch. For input change, increment workspace input_revision once per committed logical change, including employee/pod/skill/assignment/rules/shifts/preferences/holiday/availability/leave or boundary edits; increment even when pending leave does not change capacity, conservatively. No increment for rejected operations. Mark affected published coverage stale transactionally; conservative all active published rosters in workspace allowed initially if precise impact unavailable.
3. Generation snapshots inputs and revision in short consistent transaction under workspace lock, releases lock before solver, then reacquires workspace/target roster and compares revision/version before writing validated draft, entries, allocations, conflicts and input snapshot atomically. New draft version number allocated under workspace lock. Reject concurrent stale results.
4. Publication checks manager role, expected roster version, current input_revision and current adjacent boundary versions; independently validates actual allocations and current restrictions/demand, rejects unresolved mandatory checks or shortages. Acquire target and affected active published roster locks together in stable order at step 2, including adjacent context; new candidate must also satisfy adjacent published schedules' weekly/rest constraints. Mark prior active same-month roster superseded, then publish target, snapshot original validation context and audit in same transaction. Partial unique index prevents two active published versions. A new publication changes boundary context for neighbors, so increment input_revision atomically and set target revision to resulting value; mark affected neighbors stale if boundary context changed. Historical previous snapshots retained.
5. Leave approval and draft edit follow same locks; approval before publish invalidates candidate revision, approval after publish preserves history and marks affected coverage stale. Audit before/after redacted record in same commit. Rollback means no revision bump, partial allocation or audit event. Runtime DB role cannot alter audit row. No claim of protection from schema owners.

## Roles and grants

| Environment | Database | Migration identity | Runtime identity |
|---|---|---|---|
| Development | rosterdesk_dev | rosterdesk_migrator | rosterdesk_app |
| Testing | rosterdesk_test | rosterdesk_test_migrator | rosterdesk_test_app |

Separate credentials for each. Administrative provisioning revokes PUBLIC CONNECT/TEMPORARY where unnecessary and PUBLIC schema CREATE/USAGE and grants CONNECT only to matching roles (test/development identities cannot connect to one another; verify against all other databases, including cloud credentials). Migration role owns private rosterdesk schema and objects; runtime gets schema USAGE, table-specific privileges above, no CREATE, ALTER, ownership, role creation, bypass RLS or superuser. Explicitly revoke unnecessary Supabase Data API roles/grants and keep private schema out of exposed schemas. Default privileges for migration owner revoke PUBLIC access and grant no blanket DML to runtime; migrations grant reviewed table rights explicitly, including audit SELECT/INSERT only. No runtime ability to modify/delete audits/snapshots, truncate tables or disable triggers. No sequences needed for UUIDs; migration-only schema changes, connection TLS verification for cloud. Runtime queries parameterized and workspace/resource scoped; composite FK enforces references only. Testing credentials and target guard must fail closed if wrong database/role or remote target. Use actual PostgreSQL constraint, role, concurrent commit/rollback and cross-tenant FK tests in G2, extend through G5/G6. Deployment identity grants and database connection mode require provider verification in G8.

## G2-C model implementation and enforcement boundary

- Central registration is `backend/app/models/__init__.py`, importing typed declarative classes grouped into workspace, organization, clients, eligibility, calendar, restrictions, rosters and audit. Import performs no database I/O.
- Shared metadata defines deterministic constraint/index names, UUIDv4 application insert defaults, positive versions, timezone-aware timestamps, workspace parent keys and composite foreign keys with explicit MATCH SIMPLE and restrictive update/delete. The named circular pod lead constraint uses `use_alter=True`; G2-D must create it after employees. Self-reference from roster to previous version is workspace-scoped.
- All 54 declared foreign keys have explicit ORM relationships. These are read-only navigation to avoid implicit synchronization of the shared workspace key or cascading writes. Repositories and authorized transaction services must set the intended workspace and dependent IDs explicitly. Relationship navigation does not perform authorization.
- Versioned entities configure SQLAlchemy's `version_id_col` for row-level ORM optimistic checks; bulk SQL and API expected-version checks, input revision bumps, and update timestamps outside the ORM still require explicit transaction controls. Immutable snapshots, audit records and derived conflicts omit mutable version columns as specified.
- PostgreSQL string checks use whitespace-aware regular expressions. JSONB payload checks require objects; optional audit before/after Python `None` uses SQL NULL. Conflict `details` stores structured shortage quantities and reasons; G3 defines and validates the payload from actual allocations. No additional columns were introduced. The only clarified check is positive copied `rosters.input_revision` (already the source and snapshot invariant).
- G2-D will materialize all named columns, keys, CHECK constraints, indexes and partial unique indexes. Offline compilation alone cannot establish actual PostgreSQL enforcement. Role/table grants, publication and history-protection triggers, append-only audit/snapshot permissions, same-pod lead integrity, conflicting effective-rule checks and transaction concurrency must be implemented/tested in G2-D and the relevant service gates. Historical data cannot be presumed immutable merely because read-only ORM relationships are present.
- Live local identity verification passed in G2-B according to the user-supplied 71-test report and scoped authentication evidence in [database setup](database-setup.md). G2-C adds only model metadata and offline tests; no direct database access or migration occurred during this gate.

## G2-D lifecycle clarifications

No physical columns or constraints from G2-C are changed. Draft roster content uses stable identity and parent keys; moving an allocation to another employee/date is a scoped delete and insert within the draft transaction, rather than reparenting an existing history row. This closes a parent-switch bypass of history protection. A published snapshot is appended during the locked publication transaction, either immediately before or immediately after the status transition; a deferred consistency constraint requires exactly one published snapshot for published/superseded rosters and none for drafts/archived drafts at transaction completion. Published rosters may transition only to superseded or update operational stale metadata, incrementing version. Stale markers cannot be cleared on the published record; replacement uses a new version. Superseded/archived roster content and historical snapshots are immutable. The migration owner may delete a never-published draft and its own draft-only test fixtures; ordinary runtime has no roster DELETE privilege. No downgrade or blanket cleanup is authorized. Database triggers lock the relevant parent roster and entry while validating draft content; transaction services still lock workspace then roster then dependents, and retry a transaction on serialization/deadlock failure.

Testing revision `20261218_01` was applied by the user and drift check returned no new operations. The final G2-D user-run suite passed 270/270, including 25 credentialed integration tests, with no skips. Development uses the identical frozen revision and a target-specific preflight; live development results remain pending. These results establish the tested PostgreSQL enforcement and grants, while independent scheduling validation, application RBAC and transaction service checks remain future gates.

G2-E provisioning is a single owner-authorized bootstrap transaction because creation of workspaces and inactive provenance memberships requires that identity. It establishes revision 1 and records one append-only bootstrap audit event without producing a roster. Stable UUIDv5 fixture identities and an exact workspace-scoped comparison permit unchanged reruns; inconsistent or augmented existing fixtures are rejected rather than overwritten. No runtime role privileges change. See [seed data](seed-data.md).
