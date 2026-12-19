# Local database setup and verification — G2-B

The user reported PostgreSQL 19.0 on Windows, port 5432, with empty `rosterdesk` schemas in `rosterdesk_dev` and `rosterdesk_test` at initial inspection. This is user-reported evidence, not a fresh catalog inspection by the agent. Manual provisioning of distinct identities requires verification. No schema creation, business tables or migrations are part of this gate.

## Intended privileges

| Login | Own DB | Other RosterDesk DB | Own rosterdesk schema | Elevated role attributes |
|---|---|---|---|---|
| rosterdesk_app | rosterdesk_dev CONNECT | Deny CONNECT | USAGE, no CREATE or ownership | None |
| rosterdesk_migrator | rosterdesk_dev CONNECT | Deny CONNECT | Own schema, USAGE/CREATE | None |
| rosterdesk_test_app | rosterdesk_test CONNECT | Deny CONNECT | USAGE, no CREATE or ownership | None |
| rosterdesk_test_migrator | rosterdesk_test CONNECT | Deny CONNECT | Own schema, USAGE/CREATE | None |

Runtime roles must own no databases or schemas, and all four roles must have no unexpected direct or inherited memberships or superuser, CREATEROLE, CREATEDB, REPLICATION, BYPASSRLS attributes. The migration roles may own their designated databases if the administrator's reviewed provisioning procedure establishes ownership; implicit `pg_database_owner` membership is expected only for a database owner. Preserve legacy `rosterdesk_owner` pending a scoped dependency/ownership review. Application configuration rejects that role for local connections. Future migrations must explicitly grant per-table privileges, with audit records append-only for runtime and no blanket default DML grants.

## Private configuration

Keep four distinct URLs in your local ignored `.env` or private process environment, following `.env.example`. Never paste the populated file or connection strings into chat. Local targets must use explicit credentials for the intended role, port 5432 and a literal loopback address or `localhost` (pinned to IPv4 loopback by the engine). Percent-encode reserved URL characters in the password. No local URL query overrides are accepted. Set `APP_ENV` explicitly for the actual application or test process. The verification helper selects development/testing explicitly and requires the correct identities.

The normal application constructs `Settings()` explicitly from process environment or explicit arguments, with no implicit dotenv read. Only an explicitly invoked user verification command with `--env-file .env` loads that file, locally, without interpolation; it prints fixed labels and boolean/numeric evidence only. Credentials remain masked in settings. Do not run this verification against any other database or network host.

## User-run verification

From `D:\RosterDesk`, after the manual provisioning is complete:

```powershell
.\.venv\Scripts\python.exe -m scripts.verify_database_access --env-file .env
```

If credentials are already in the private process environment, omit `--env-file .env`. Share only the four JSON result lines. Each expected identity must connect to its own database, report PostgreSQL version, actual role/database match, schema availability, expected ownership/grants and restricted role attributes. The helper uses read-only catalog queries and checks effective CONNECT on the other RosterDesk database; it then attempts only the other RosterDesk database with the same non-admin identity, immediately closing any unexpectedly successful connection without querying it. A generic connection error is not proof of denied authorization. An unrecognized failure produces a negative result for review. Migration-role `runtime_ownership_restricted` is not applicable (reported true); separate `schema_privileges` proves schema ownership. This checks the four intended identities, not legacy role ownership dependencies or unrelated database grants.

The same checks are available as four opt-in Pytest integration cases. In your own local terminal (ensure the private config file exists first):

```powershell
$env:ROSTERDESK_RUN_DB_INTEGRATION = '1'
$env:ROSTERDESK_INTEGRATION_ENV_FILE = '.env'
try {
    .\.venv\Scripts\python.exe -m pytest backend/tests/test_database_connectivity.py -c backend/pyproject.toml -p no:cacheprovider -ra
} finally {
    Remove-Item Env:ROSTERDESK_RUN_DB_INTEGRATION -ErrorAction SilentlyContinue
    Remove-Item Env:ROSTERDESK_INTEGRATION_ENV_FILE -ErrorAction SilentlyContinue
}
```

Share only the test summary. Without explicit opt-in the four cases skip, and unit tests use synthetic URLs. If a check fails, review only the relevant RosterDesk database's grants and ownership using the previously supplied manual administrative procedure; do not perform blanket `REASSIGN OWNED`, `DROP OWNED` or cluster-wide revocations. Do not remove the legacy role before manually reviewing dependencies. No privileged credentials belong in application settings. No persistent table is created by these checks.

## Engine/session contract

G2-D testing migration and all 270 integration-enabled tests passed in the user-executed run. The [migration procedure](migrations.md) now permits the explicitly approved development identity, with database/schema ownership and empty-state checks; development live results are pending. Owner migrations are explicit; runtime has no access to the Alembic version table. The existing identity verifier is read-only and remains separate from migration execution. The [seed procedure](seed-data.md) uses atomic owner bootstrap in the migrated local workspace; future real reviewer accounts require separate authorized provisioning.

`create_runtime_engine(settings)` and `create_migration_engine(settings)` independently resolve the correct explicit credentials and construct lazy SQLAlchemy Psycopg 3 engines. For development/testing, enforce the exact database/user, port 5432, loopback address, no query overrides and explicit credentials. Production requires a dedicated application or migration login (including the hosted pooler project suffix where applicable), `sslmode=verify-full`, and only TLS query options; provider-specific identity and certificate compatibility remain pending G8. SQL echo and pool echo disabled, bound parameter hiding enabled. Runtime pool size 3, migration pool size 1, zero overflow, checkout timeout 5s, recycle 300s and pre-ping. Connect timeout 5s, statement timeout 15s runtime/60s migration, lock timeout 5s and idle transaction timeout 30s. `search_path=pg_catalog` requires explicit qualification of future `rosterdesk` models and migrations; no schema creation is performed. Local TLS preference is `prefer` for native loopback service; cloud TLS certificate verification is mandatory.

An application owner constructs one runtime engine during lifecycle initialization, reuses it and calls `engine.dispose()` at shutdown. Migration owner constructs/disposes a separate engine only in the explicitly authorized migration process. `session_scope(engine)` opens a session/transaction, commits successful work, rolls back on exceptions and closes on exit; SQLAlchemy failures become a generic `DatabaseOperationError` without original error traceback. Caller must also avoid logging raw driver errors if using low-level engine APIs directly. Never hold a transaction open during solver execution. No automatic metadata creation, bootstrap, credentials fallback or database provisioning.

## Local authentication isolation — user-supplied verification evidence

The initial reported CONNECT privileges included unrelated Crisfood. PostgreSQL effective grants can be inherited through PUBLIC; revoking a grant from a specific login alone does not deny PUBLIC privileges. Neither the verification script nor integration suite connects to Crisfood, inspects its tables or changes any grants.

The user supplied the following reviewed evidence for G2-B closure:

- PostgreSQL 19.0 (`server_version_num=190000`); all four designated identities returned `passed=true`, including database and role match, schema ownership/privileges, membership checks and development/testing cross-connection denial.
- SCRAM-SHA-256 authentication configured. A `pg_hba.conf` backup was created and SHA-256 integrity verified. Nine RosterDesk-specific rules precede the six original rules (15 total); zero parsing errors; `pg_reload_conf()` returned true.
- All four authorized connections passed again after the authentication change. All four IPv4 attempts to connect to the unrelated `postgres` database were explicitly rejected by `pg_hba.conf`. One IPv6 unauthorized attempt as `rosterdesk_app` was explicitly rejected.
- Existing Crisfood authentication rules were preserved and no Crisfood application data was accessed. Existing sessions, direct Crisfood connectivity and the remaining IPv6 identities were not individually tested. The evidence supports the configured local isolation policy and the tested paths, not exhaustive cluster isolation.
- Final user-run full suite: Windows, Python 3.12.6, Pytest 9.2.0, PostgreSQL 19.0; 71 collected, 71 passed, zero failed/skipped in 1.37s (36 configuration, 31 database unit, 4 integration). Both temporary integration environment variables removed. G2-B closure criteria satisfied.

Administrative changes were performed by the user outside the agent's execution. No credentials or actual authentication configuration contents were inspected. The previous unrelated-database connection finding has a user-reported scoped mitigation; its untested paths remain documented limitations. G2-B is closed based on the supplied live evidence and full-suite test report.

Recommended options are a separate local PostgreSQL instance dedicated to RosterDesk, or narrowly scoped `pg_hba.conf` records for the four actual login names. Example for Windows TCP, assuming SCRAM credentials are confirmed, place *before* all broader matching `host`/`hostssl` allow records (including included files):

```text
# Proposed only — separate approval, administrator review and reload required.
host rosterdesk_dev rosterdesk_app,rosterdesk_migrator 127.0.0.1/32 scram-sha-256
host rosterdesk_dev rosterdesk_app,rosterdesk_migrator ::1/128      scram-sha-256
host rosterdesk_test rosterdesk_test_app,rosterdesk_test_migrator 127.0.0.1/32 scram-sha-256
host rosterdesk_test rosterdesk_test_app,rosterdesk_test_migrator ::1/128      scram-sha-256
host all rosterdesk_app,rosterdesk_migrator,rosterdesk_test_app,rosterdesk_test_migrator 0.0.0.0/0 reject
host all rosterdesk_app,rosterdesk_migrator,rosterdesk_test_app,rosterdesk_test_migrator ::/0 reject
```

First matching rule wins. Exact listed role names only; do not change PUBLIC grants or authentication for other projects, including legacy role or Crisfood. On a platform supporting Unix-domain sockets, equivalent `local` allow and reject entries are needed before generic local rules. Roles must have no privilege elevation or replication capability. Review administrator access, actual `hba_file`, include order and SCRAM compatibility before any change; do not weaken current authentication. Save the original config privately, make only approved edits, validate rule parsing, reload by authorized administrator and verify new connections for intended databases and cross-denial between RosterDesk pairs. Existing sessions are unaffected by a reload; drain only the four authorized identities' old sessions in a separately approved maintenance step if required. Rollback restores the saved file and reloads with administrator approval. No probe to Crisfood is needed. No agent-executed `pg_hba.conf` edit/reload or global privilege change occurred.

## Portability and evidence

Preserve G2-A Windows x86-64/Python 3.12 hash-pinned `backend/requirements.lock`. Linux deployment needs independently reviewed compatible binary wheels and dependency verification. No dependency upgrade is required here. The user supplied positive live verification and full-suite execution evidence above.

G2 final closure: the user confirmed successful development migration, clean development/testing drift checks, idempotent provisioning of both fictional fixtures and 295/295 tests passing, including 28 live checks.
