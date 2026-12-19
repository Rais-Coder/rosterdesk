# Production deployment preparation

Status: dedicated Supabase roles, production migration, reviewer provisioning and initial Render/Vercel deployments completed. The first hosted QA run verified core scheduling and retired its isolated workspaces; browser and logout repairs require a reviewed release revision. Obtain explicit authorization before further external changes. The steps below also document the original setup procedure.

## 1. Supabase project and database

Use a dedicated Supabase project exclusively for fictional RosterDesk reviewer data. Verify the project has PostgreSQL 17 or later, asymmetric Auth signing keys (ES256 or RS256), and SSL enforcement. Disable open self-registration and create an individual reviewer Auth account. Never send passwords or secret keys through chat or commit them.

Download the project CA certificate from the Supabase database settings. Use the project's actual direct connection or its shared **session** pooler on port 5432. The runtime and migration roles must be different. Transaction pooling on 6543 is not supported by the production startup guard. The application's TLS mode is verify-full. See [Supabase connection modes and certificate setup](https://supabase.com/docs/guides/database/connecting-to-postgres), [PSQL connection guidance](https://supabase.com/docs/guides/database/psql) and [JWT signing keys](https://supabase.com/docs/guides/auth/signing-keys).

After deployment/production migration approval, the operator performs these steps using the dedicated project's database administrator:

1. Verify project identity, server version, connection mode and CA certificate before issuing any SQL. Use psql with the confirmed host, database postgres, administrator username and a private password prompt. Set PGSSLMODE=verify-full and PGSSLROOTCERT to the downloaded certificate path in the private terminal.
2. Review and run [production-roles.sql](../backend/migrations/production-roles.sql) with psql -v ON_ERROR_STOP=1 -f, on that one dedicated project. It creates the fresh restricted roles and private rosterdesk schema. It does not grant application roles ownership of other schemas or elevated privileges. Set two different strong passwords using psql's interactive password prompts. Do not add rosterdesk to Supabase Data API exposed schemas.
3. Reconnect as the migration identity (rosterdesk_migrator for direct or rosterdesk_migrator.<project-ref> for the session pooler). Review and apply [production-initial-review.sql](../backend/migrations/production-initial-review.sql), generated offline from the frozen revision. Example command structure:

```powershell
psql -h <verified-session-pooler-host> -p 5432 -d postgres -U rosterdesk_migrator.<project-ref> -W -v ON_ERROR_STOP=1 -f backend/migrations/production-initial-review.sql
```

Alternatively, once the administrator has created the two roles and private schema and stored the confirmed URLs in an ignored backend-only .env.production file, use the guarded operator runner. It compares the checked-in SQL with the frozen revision before executing and performs schema drift verification inside the same transaction.

```powershell
.\.venv\Scripts\python.exe -m scripts.apply_production_migration upgrade --project-ref <project-ref> --env-file .env.production --confirm-production
.\.venv\Scripts\python.exe -m scripts.apply_production_migration check --project-ref <project-ref> --env-file .env.production --confirm-production
```

The first guard checks production identity, restricted roles, schema ownership, private access and empty application schema. It permits the project's pre-existing Supabase auth/system schemas. It applies the unchanged initial schema and runtime grants in one transaction, then checks the 24 tables including the Alembic revision and verifies protected grants. The original local migration runner continues to reject production. No destructive downgrade is available. If any guard or statement fails, stop and examine the isolated target privately; do not stamp or reset.

4. Verify the restricted runtime user can access only its authorized application tables, owns no schema/database, cannot modify memberships or audit history and cannot access the migration revision. The backend performs an additional production startup role and project preflight. Confirm the private schema remains outside the Data API.
5. Create one reviewer Auth account using the Supabase dashboard, copy the subject UUID privately, and provision two separate expiring fictional demo workspaces. The operator's ignored private environment (or an explicit .env.production file using only backend settings) must contain both the runtime and migration URLs plus production identity and CORS settings. The app hosting environment receives only the runtime URL.

```powershell
.\.venv\Scripts\python.exe -m scripts.provision_production_reviewer --project-ref <project-ref> --auth-user-id <reviewer-subject-uuid> --fixture intended-feasible --ttl-hours <approved-review-window> --env-file .env.production --confirm-production
.\.venv\Scripts\python.exe -m scripts.provision_production_reviewer --project-ref <project-ref> --auth-user-id <reviewer-subject-uuid> --fixture intentionally-incomplete --ttl-hours <approved-review-window> --env-file .env.production --confirm-production
```

The script verifies exact project and session-role targets, restricted migration identity, schema and revision, then creates the selected fictional dataset plus a manager membership in one transaction. Distinct reviewer subjects get isolated workspace namespaces. Existing workspaces are not overwritten or renewed. The active demo cap is ten and expiry is enforced on every membership resolution. Use an explicit TTL between 1 and 168 hours that covers the verified reviewer window. No public reset or administrator registration is enabled.

For separate role acceptance accounts, create distinct Auth users, then link their subject UUIDs to the manager's existing demonstration workspace and fictional employee codes.

```powershell
.\.venv\Scripts\python.exe -m scripts.link_production_role --project-ref <project-ref> --env-file .env.production --manager-subject <manager-uuid> --auth-user-id <lead-uuid> --fixture intended-feasible --role pod_lead --employee-code E01 --confirm-production
.\.venv\Scripts\python.exe -m scripts.link_production_role --project-ref <project-ref> --env-file .env.production --manager-subject <manager-uuid> --auth-user-id <employee-uuid> --fixture intended-feasible --role employee --employee-code E02 --confirm-production
```

The role linker checks the active, unexpired manager-owned demo, validates the assigned pod lead or employee and refuses to change any existing mismatched membership.

## 2. Render backend

Create a Python web service from the reviewed repository after approval. Use the **repository root** and the checked-in [render.yaml](../render.yaml). Verify the actual Render URL before configuring the frontend. The blueprint disables automatic deploy triggers and does not include a pre-deploy migration command.

| Setting | Value |
|---|---|
| Python | 3.12.6 |
| Architecture | Linux x86-64, glibc 2.28+ |
| Build | python -m pip install --disable-pip-version-check --require-hashes --only-binary=:all: -r backend/requirements.linux.lock |
| Start | python -m uvicorn backend.app.main:app --host 0.0.0.0 --port $PORT --workers 1 --no-proxy-headers --limit-concurrency 32 --timeout-keep-alive 5 |
| Health | /health |
| Plan | Free initially; verify actual memory and cold-start behavior |

Render supports a fully qualified PYTHON_VERSION and expects web services to bind to PORT. The current Free tier advertises 512 MiB RAM. The Windows 100-employee peak measured 184.48 MiB, but actual Linux host memory and cold-start behavior require measurement. See [FastAPI on Render](https://render.com/docs/deploy-fastapi), [Python versions](https://render.com/docs/python-version), [blueprint configuration](https://render.com/docs/blueprint-spec) and [free hosting](https://render.com/docs/free).

Configure the following Render environment variables. Use the actual project and exact frontend HTTPS origin, with no wildcard or development origins:

| Name | Value / source |
|---|---|
| APP_ENV | production |
| APP_DEBUG | false |
| DATABASE_URL | private restricted runtime PostgreSQL URL, with sslmode=verify-full and sslrootcert |
| SUPABASE_URL | actual HTTPS project URL |
| SUPABASE_PUBLISHABLE_KEY | public publishable key |
| SUPABASE_JWT_ISSUER | project URL plus /auth/v1 |
| SUPABASE_JWKS_URL | issuer plus /.well-known/jwks.json |
| SUPABASE_JWT_AUDIENCE | authenticated |
| CORS_ALLOWED_ORIGINS | JSON array with exact verified Vercel HTTPS origin, e.g. ["https://your-app.vercel.app"] |
| PYTHON_VERSION | 3.12.6 |
| BACKEND_WORKERS | 1 |
| SOLVER_NUM_WORKERS | 1 |
| MAX_CONCURRENT_SOLVES | 1 |
| SOLVER_MAX_TIME_SECONDS | 10 |
| DEMO_ENABLED | false (no public self-serve reset) |

Upload the Supabase CA to a Render secret-file location such as /etc/secrets/supabase-ca.crt and point sslrootcert to that file in the runtime URL. Percent-encode reserved password characters. Never add MIGRATION_DATABASE_URL, test URLs, administrator password or service role key to the hosted backend. Supabase session pooling uses the role name suffixed with the project reference and port 5432. Runtime pool size is three, no overflow, and the solver is globally bounded. If startup preflight fails, investigate the target, certificate, provider pooler behavior or grants; keep TLS and authorization enabled.

## 3. Vercel frontend

Create a Vercel project using the authorized source repository. Set Root Directory to frontend, framework preset Vite, Node.js 22.x (minimum 22.12), and the checked-in [vercel.json](../frontend/vercel.json). It installs via npm ci --ignore-scripts, builds using npm run build:production, serves dist, and rewrites SPA paths to index.html. See [Vercel configuration](https://vercel.com/docs/project-configuration/vercel-json).

Set only these public values for Production:

| Name | Value / source |
|---|---|
| VITE_API_BASE_URL | verified Render HTTPS service URL ending /api/v1 |
| VITE_SUPABASE_URL | same verified Supabase HTTPS project URL |
| VITE_SUPABASE_PUBLISHABLE_KEY | public sb_publishable_ key |

The production build checks all three required public values and the Vite configuration rejects secret-like VITE_ environment names. Do not upload the backend .env to the frontend. CSP restricts executable scripts to the application origin and outbound connections to HTTPS Supabase and Render origins; tighten those service domains to the exact project/service URLs before final release when known. Verify the actual Vercel HTTPS origin exactly matches backend CORS.

Coordinate actual URLs during the approved deployment: reserve the Vercel project domain, deploy the backend with that exact origin, configure its verified service URL in Vercel, and if the deployment domain differs update the backend allowlist to the exact final value.

## 4. Authorized deployment smoke and rollback

- Verify the backend health response, TLS, startup role preflight and expected CORS.
- Open the deployed app in a clean browser. Sign in using the provisioned individual account and run the [reviewer walkthrough](reviewer-guide.md). Ensure sign-out and expired workspace access denial, inspect all five views, edit and validate, and export.
- Observe memory and cold start during the 32-person solve. Verify actual hosted Linux package import and CP-SAT smoke. Record deployment URL only after successful validation.
- Roll back Render to the prior reviewed deployment and Vercel to the prior reviewed production version if regressions arise. For an initial failed release disable the failing service and preserve the database. Never run an unreviewed downgrade, drop schema or overwrite a published roster. A failed initial SQL transaction should roll back; otherwise use an approved backup and recovery procedure on a dedicated target.
- The initial migration is prepared only; its actual Supabase execution, role login, Linux native runtime and hosted health are unverified until approved external deployment.

## Remaining approvals

Authorize external project/account configuration, production role setup and the initial production migration, fictional reviewer provisioning, Git commit/push and actual hosting deployment together. Confirm repository visibility, exact project identities and review-window TTL. Submission is separately authorized after the public URL, reviewer access, GitHub and LinkedIn links are verified.
