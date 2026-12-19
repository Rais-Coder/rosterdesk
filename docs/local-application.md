# Local authenticated application setup

The existing Windows Python 3.12.6 virtual environment and Node 22.20.0 are supported by the reviewed dependency locks. G4/G5/G6 implementation uses the G3 PostgreSQL schema without a new migration.

## 1. Supabase identity

Use a dedicated Supabase project with asymmetric ES256 or RS256 JWT signing keys. Restrict account creation to the administrator-provisioned reviewer workflow. Create individual fictional reviewer accounts using Supabase Auth. Copy each user's UUID from the Auth user list and keep passwords private. See [Supabase signing keys](https://supabase.com/docs/guides/auth/signing-keys) and [JWT verification](https://supabase.com/docs/guides/auth/jwts).

Set the following in the existing private root .env file alongside the previously configured local database URLs. Fill the placeholder with your actual project URL locally.

```dotenv
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_JWT_ISSUER=https://your-project.supabase.co/auth/v1
SUPABASE_JWKS_URL=https://your-project.supabase.co/auth/v1/.well-known/jwks.json
SUPABASE_JWT_AUDIENCE=authenticated
SUPABASE_PUBLISHABLE_KEY=
CORS_ALLOWED_ORIGINS=["http://localhost:5173"]
```

Do not include a Supabase service-role/secret key or database URL in frontend configuration. Copy frontend/.env.example to frontend/.env.local and set the public project URL and publishable key. Use the same project on both sides.

## 2. Provision local fictional membership

The two seed workspaces contain deliberately inactive provenance memberships. After creating an Auth account, link its subject to a local fictional workspace. This command changes only the pre-existing named local fixture and requires operator authorization. Do not run the seed again after adding memberships or roster history, because the seed is an exact input verification operation.

```powershell
.\.venv\Scripts\python.exe -m scripts.link_reviewer --fixture intended-feasible --auth-user-id <SUPABASE_USER_UUID> --env-file .env
.\.venv\Scripts\python.exe -m scripts.link_reviewer --fixture intentionally-incomplete --auth-user-id <SUPABASE_USER_UUID> --env-file .env
```

For an isolated local role demonstration, provision a different account with --role pod_lead --employee-code E01 or --role employee --employee-code E02. The script will reject a changed existing membership. Public deployment uses separately provisioned expiring reviewer workspaces and is pending approval.

## 3. Start the application

From D:\RosterDesk, in two separate terminals:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --workers 1 --env-file .env
```

```powershell
npm run dev --prefix frontend
```

Open http://localhost:5173 and sign in with the provisioned account. The API verifies the access token using trusted JWKS and resolves role membership on each relevant request. Only the application backend connects to PostgreSQL.

## 4. Demonstration

Select December 2026 and the intended-feasible workspace, generate a roster, inspect the five views and coverage; publish only after current inputs validate without critical conflicts. In the intentionally-incomplete workspace, generate a draft, examine B01 gaps, B03 and B13 demand/headcount conflicts, inspect backup candidates, and edit an eligible employee-date allocation. The validator rejects hard violations and accepts incomplete drafts with explicit shortages. Following leave approval or an input change, Revalidate displays current-input conflicts; regenerate using the prior roster as the disruption baseline. The draft's revision and snapshot fingerprint protect against stale publication and editing.

## Current verification status

Final testing-only suite completed with 334 passed, four legacy cross-database connectivity cases deselected, and one Starlette test-client deprecation warning in 21.21 seconds. This includes 303 credential-free tests and 31 live testing PostgreSQL checks. The initial disk-full error was resolved after free space recovered. The restricted-runtime API workflow verified generation, incomplete-draft edit and publication denial, corrected publication, export, and stale edit rejection. The full incomplete fictional fixture API workflow additionally verified 992 entries, manager/pod lead/employee visibility, outsider denial, B13 remaining capacity and demand change, B03 residual backup, leave approval, current-input revalidation, and regeneration. All live test changes were rolled back or removed by the established isolated fixture cleanup.

Backend and frontend dependency locks passed their audits (74 Python packages and 259 npm lock entries; zero known vulnerabilities). All installed Python versions verified, pip check passed, and all 223 installed npm package entries match the lock (36 platform-optional entries absent). npm ci completed with lifecycle scripts disabled. Frontend typecheck, lint, production build, backend Ruff, formatting, Bandit, Git whitespace and targeted source credential-pattern scans passed. ESLint 9 and the Starlette httpx test-client path emit upstream deprecation notices; no unapproved dependency was installed. Gitleaks remains unavailable.

External Supabase sign-in and authenticated visual browser demonstrations are pending local project/user configuration. No external account was created, no development database migration or modification was performed, and nothing was deployed.
