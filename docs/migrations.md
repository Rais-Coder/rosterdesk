# G2-D — PostgreSQL migration and integrity verification

Initial revision `20261218_01`, with no parent revision. The frozen Alembic revision uses explicit `op.create_table`, `op.create_index` and a deferred `op.create_foreign_key`, rather than importing mutable model definitions into the revision. Alembic's current centrally registered `Base.metadata` is used for scoped comparison. All objects and the `alembic_version` table belong to the pre-existing private `rosterdesk` schema.

## Offline review checkpoint

The generated [testing upgrade SQL](../backend/migrations/initial-review.sql) contains one transaction, a target/empty-state guard before DDL, 23 business tables (235 columns) plus the version table, 54 business FKs (32 composite), 41 business unique constraints, 96 CHECK constraints, 39 indexes (3 partial unique), four invoker functions and eight triggers. The pod lead FK appears after both parent tables. Offline tests compare every frozen table/index declaration against PostgreSQL-compiled model metadata and verify table ordering, grants, trigger structure, target guards and the committed review artifact (36 tests passed). No DROP, TRUNCATE, CREATE SCHEMA or CREATE EXTENSION operation appears in upgrade SQL. No automatic table creation path was added.

Regenerate for review without a credential file or database connection:

```powershell
.\.venv\Scripts\python.exe -m alembic -c backend/alembic.ini -x environment=testing -x database=rosterdesk_test upgrade head --sql
```

Testing and development are the only approved local migration targets under the G2-D closure/G2-E approval. The frozen revision is unchanged. SQL review files are not the authorized execution path. The online preflight checks database and role identity, schema ownership, restricted migration/runtime identities and memberships, privileges, migration state and unexpected objects before Alembic can run DDL. Development additionally requires database ownership by `rosterdesk_migrator`. It takes a transaction advisory lock and uses a single transactional upgrade. Autogenerate comparison is scoped to registered tables and the `rosterdesk` schema. The reviewed initial upgrade requires no pre-existing non-system application tables or schema objects; it refuses a rerun rather than overwriting them. Production remains blocked.

## Explicit runtime grants

| Tables | Runtime permissions | Reason |
|---|---|---|
| workspaces | SELECT; UPDATE only name, rest_minutes, input_revision, version, updated_at | Scoped workspace policy and atomic revision; provisioning via owner |
| memberships | SELECT | Trusted membership provisioning remains separate |
| pods, employees, brands, processes, brand_processes, employee_skills, assignments, shifts, coverage_rules, holidays, availability, leave_requests, weekly_off_rules, employee_preferences, boundary_context | SELECT, INSERT, UPDATE | Configure and archive scheduling inputs; no generic deletes |
| rosters, roster_entries | SELECT, INSERT, UPDATE | Draft creation, edit, publication metadata; protected history cannot mutate |
| roster_allocations | SELECT, INSERT, UPDATE, DELETE | Replace draft allocations only |
| conflicts | SELECT, INSERT, DELETE | Recompute draft conflicts only |
| roster_input_snapshots, audit_logs | SELECT, INSERT | Append-only event and snapshot history |
| alembic_version | None | Migration identity exclusively |

The migration role owns its objects. The revision revokes schema CREATE and unnecessary PUBLIC/runtime grants, applies explicit privileges, removes blanket default grants to PUBLIC and runtime for the dedicated migration owner in this database and schema, and revokes direct function execution. Privileges are distinct from application authorization; API workspace and resource scope checks remain required. Migration owners retain the ability to alter their own objects, so these controls are not tamper-proof against the owner.

## History protection

- `guard_roster_lifecycle`: new roster starts as draft; draft may archive or publish; published may mark stale or supersede, incrementing its optimistic version. Protected roster content and original validation context cannot be rewritten. Archived and superseded rows cannot be reopened.
- `guard_draft_content`: entries, allocations and conflicts lock the parent roster (`FOR UPDATE`); allocations also lock their parent entry. Reject changes unless parent remains draft and reject changing parent/identity on updates. Move an allocation by deleting/inserting within a locked draft. Concurrent publication and content mutation serialize or fail with a retryable lock/deadlock error; no trigger bypass.
- `guard_append_only_history`: rejects snapshot/audit updates or deletes, including through ordinary migration-owner DML. Snapshot inserts lock their roster and require draft state, except the final published snapshot can be inserted after its atomic publication transition.
- `check_publication_snapshot`: two deferred constraint triggers ensure a published/superseded roster and its unique published validation snapshot exist together at transaction completion. Both publication orders (snapshot first or status first) are supported in one transaction.

All functions use `SECURITY INVOKER` and fixed `pg_catalog` search path, with schema-qualified table references. Runtime has no direct function execute grant or ownership. Table checks and triggers are distinct from independent roster validation, manager authorization, input revision bumps, same-pod leadership, effective-rule overlap rejection and other cross-row scheduling services; those remain future implementation gates. The migration adds no columns beyond G2-C. The lifecycle clarifications are recorded in the [database contract](database-contract.md).

## User-run testing upgrade and drift check

From `D:\RosterDesk`, with privately configured four identities in the ignored local `.env` file:

```powershell
.\.venv\Scripts\python.exe -m scripts.migrate_database upgrade --environment testing --database rosterdesk_test --env-file .env
.\.venv\Scripts\python.exe -m scripts.migrate_database check --environment testing --database rosterdesk_test --env-file .env
```

Run the second command only if the first succeeds. Omit `--env-file` only when credentials are already supplied in your private process environment. The runner never implicitly reads `.env`, never uses the runtime URL for a migration, and returns sanitized output. Share the two output lines only. If the initial migration fails, stop and review the sanitized error, identity and migration state before any retry. Do not reset or stamp the database. Transactional DDL rolls back on failure; a successful upgrade must have exactly the intended version and schema. The read-only drift check verifies current revision, application table inventory and Alembic column/type/default/key/index comparison; live tests additionally check CHECK constraint names, grants and triggers.

## Live integration verification

```powershell
$env:ROSTERDESK_RUN_DB_INTEGRATION = '1'
$env:ROSTERDESK_RUN_G2D_INTEGRATION = '1'
$env:ROSTERDESK_INTEGRATION_ENV_FILE = '.env'
try {
    .\.venv\Scripts\python.exe -m pytest backend/tests -c backend/pyproject.toml -p no:cacheprovider -ra --tb=short
} finally {
    Remove-Item Env:ROSTERDESK_RUN_DB_INTEGRATION, Env:ROSTERDESK_RUN_G2D_INTEGRATION, Env:ROSTERDESK_INTEGRATION_ENV_FILE -ErrorAction SilentlyContinue
}
```

Expected total: 270 cases, including four prior connectivity and 21 migrated PostgreSQL checks. Live checks use the dedicated testing database, verify identity/revision before work, use transaction rollbacks and savepoints, and create only uniquely scoped fictional test fixtures. Where multi-connection visibility is needed, a small never-published workspace/draft is committed for that test and explicitly cleaned by its migration owner after rollback of protected writes. Cleanup verifies no committed history exists and deletes only rows of that uniquely created workspace. Concurrent tests use lock timeouts to prove publication blocks competing edits and duplicate active publication, rolling both transactions back; protected-row rejection and legitimate supersession are tested within isolated transactions. Runtime DROP denial is verified through table ownership, role attributes and memberships; no DROP TABLE statement is executed. The negative TRUNCATE attempt is limited to the initially empty audit table in an isolated testing transaction with savepoint protection. No SQLite substitute or database reset is used.

User-executed live evidence: `upgrade succeeded for rosterdesk_test`; drift check reported `No new upgrade operations detected` and `check succeeded for rosterdesk_test`. The initial integration-enabled run collected 269, passed 250 and raised 19 setup errors (2.69s), all caused by the fixture helper's `name` parameter colliding with the real `name` column. After the parameter correction and regression test, the final user-executed integration-enabled run collected **270 and passed 270 in 3.53s**, with zero failed, errors or skips. All 25 credentialed tests passed (21 PostgreSQL integrity and four connectivity); temporary environment flags were removed. The revision, constraints, triggers and privileges were unchanged. Testing migration and integrity verification are complete; do not repeat the initial testing upgrade.

## Recovery and next gate

If a migration fails, inspect only the intended testing schema and Alembic state under the migration role. A failed transactional upgrade should leave the initial schema empty; verify this before any approved retry. If unexpected objects or data exist, stop and investigate. Do not stamp, drop or reset the database. The revision deliberately rejects downgrade; destructive downgrade verification requires a separately approved disposable testing database. Any discovered discrepancy after a successful migration requires a reviewed forward revision (or independently approved disposable restoration). No destructive downgrade was executed.

Development migration is now explicitly approved. From the repository root, run privately with the dedicated owner credentials. Run the second command only after the first succeeds:

```powershell
.\.venv\Scripts\python.exe -m scripts.migrate_database upgrade --environment development --database rosterdesk_dev --env-file .env
.\.venv\Scripts\python.exe -m scripts.migrate_database check --environment development --database rosterdesk_dev --env-file .env
```

Development migration and drift results were confirmed successful by the user. Preserve the Python 3.12 Windows hash-pinned dependency lock; Linux hosting compatibility will require separate verification. G2-E [seed provisioning](seed-data.md) requires a migrated local target, and G2-F reuses the PostgreSQL integrity suite plus rollback-only seed checks.

## G2 final verification

The user reported successful development upgrade and clean development/testing drift checks, successful creation of both fictional datasets, unchanged repeat runs, and all 295 integration-enabled tests passed (28 live). G2 is closed. No repeat migration is required.
