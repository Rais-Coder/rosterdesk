# RosterDesk

A workforce planning and roster management application built for the Datastraw AI + Tech internship assessment. It generates monthly schedules across fictional client brands, processes, employees and pods, independently validates coverage and helps managers resolve shortages.

**Live application:** Pending verified deployment.

**Repository:** [Rais-Coder/rosterdesk](https://github.com/Rais-Coder/rosterdesk) (reviewer access pending).

## Features

- Monthly CP-SAT generation, draft versions, manual allocation edits, revalidation and manager-controlled publication.
- Five roster views (company, pod, brand, process and employee) across six workspaces.
- Day-specific availability, leave, compensatory offs, weekly offs, public holidays and process operating calendars.
- Capacity and distinct headcount coverage, critical conflicts, eligible backups and CSV export.
- Three-role authorization (Operations Manager, Pod Lead, Employee), scoped fictional workspaces and append-only audit records.

The two December 2026 datasets each contain 32 employees, 25 brands, four pods and five processes. Twenty brands have one primary staff member; five have two or three. One dataset is independently feasible, while the other deliberately reveals shortages.

## Architecture and stack

```mermaid
flowchart LR
    UI[React / TypeScript] -->|Bearer JWT| API[FastAPI]
    Auth[Supabase Auth] -->|Access token| UI
    API --> RBAC[JWT and workspace authorization]
    RBAC --> Service[Scheduling services]
    Service --> Solver[OR-Tools CP-SAT]
    Service --> Validator[Independent validator]
    Service --> DB[(PostgreSQL)]
```

- Frontend: React, TypeScript, Vite, Tailwind CSS, Radix UI, TanStack Query and Table.
- Backend: FastAPI, Pydantic, SQLAlchemy 2, Alembic and Psycopg.
- Data and identity: PostgreSQL private schema, Supabase Auth asymmetric JWT signing.
- Optimization: OR-Tools CP-SAT, single solver worker, bounded generation.
- Hosting preparation: Vercel frontend, Render backend, Supabase PostgreSQL.

## Local setup

Use Python 3.12.6, Node.js 22.x (minimum 22.12; tested 22.20.0) and the approved Windows x64 dependency lock.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --require-hashes --only-binary=:all: -r backend/requirements.lock
npm ci --ignore-scripts --prefix frontend
```

1. Provision dedicated local development and testing PostgreSQL databases and their separate runtime/migration roles. Follow [database setup](docs/database-setup.md) and [migrations](docs/migrations.md).
2. Create your ignored root .env using .env.example. Set local database URLs and public identity configuration. Do not place database credentials in frontend configuration.
3. Apply the explicitly selected development migration, then seed the two fictional datasets using [seed instructions](docs/seed-data.md).
4. Create pre-provisioned Supabase Auth users. Configure asymmetric signing keys, project URL, issuer, JWKS and the public publishable key. Link each chosen account to the appropriate fictional workspace with the operator-only local provisioning script. See [local application setup](docs/local-application.md).
5. Copy frontend/.env.example to frontend/.env.local and configure the public API base URL, Supabase project URL and publishable key.
6. Start the backend and frontend in separate terminals.

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --workers 1 --env-file .env
npm run dev --prefix frontend
```

Open http://localhost:5173 and sign in with your individually provisioned account. Database setup and reviewer linking are operator operations. The application itself does not migrate or create accounts during startup.

For production, see [deployment preparation](docs/deployment.md). Linux CPython 3.12 x86-64 has a separate, hash-pinned 38-package runtime lock.

## Scheduling approach

Each eligible employee–brand-process–date–shift allocation is an integer number of capacity points. A full shift is 100 points. The optimizer assigns work only within hard capacity, eligibility, availability, rest, shift and weekly limits. It computes capacity shortage and distinct-employee headcount shortage independently for every open requirement.

Five sequential CP-SAT objectives prioritize headcount shortage, capacity shortage, disruption from the previous roster, backup assignments, and fairness/preferred offs. Each proven optimum is frozen before the next stage. The solver is limited to one search worker and a shared ten-second maximum optimization budget, including model construction. An independent validator reconstructs coverage and mandatory checks directly from actual allocations before draft persistence and publication.

The manager controls input changes, leave approvals, edits and publication. A hard-valid roster with unresolved shortages can remain a draft. Critical conflicts prevent publication. New input revisions mark older coverage stale and require regeneration or revalidation; existing published content is preserved.

## Demonstration

Public application: [RosterDesk](https://rosterdesk-demo.vercel.app). Backend health: [Render](https://rosterdesk-api.onrender.com/health). Both endpoints responded successfully during the final acceptance audit. Use your privately supplied reviewer credentials and the [five-minute reviewer guide](docs/reviewer-guide.md).

- In the intended-feasible workspace, select December 2026, generate and inspect the five views. The full roster has 992 employee-date entries and zero critical conflicts.
- In the intentionally-incomplete workspace, B01 has uncovered days because its sole qualified staff member is off. B03 has an explicitly eligible fractional backup. B13 has two available staff on December 15 meeting 200 points, but the increased December 16 demand of 300 points and three people cannot be satisfied.
- Edit a draft, revalidate, and inspect residual coverage. Approve a fictional leave and regenerate using the earlier roster as the disruption baseline. Export authorized schedule data as CSV.

## Security

The backend verifies asymmetric Supabase JWT signatures, issuer, audience, expiry and subject. Roles and workspace membership come from the database. The frontend keeps sessions in memory, and the backend filters workspace and pod/person resources. The database uses private schema and composite workspace-aware foreign keys, dedicated restricted runtime roles, an independent migration identity and transactional revision checks. Published roster content and historical snapshots are immutable through runtime operations.

Input validation, bounded payloads and rate limits, parameterized SQL, exact CORS, HTTPS, CSP, HSTS, safe error responses and CSV formula neutralization protect the application. Production startup verifies the configured project and runtime identity/grants before accepting requests. Reviewer workspaces are isolated and expiring, with no public self-service role assignment.

## Verification and performance

The final testing-only suite passed **347 tests** (315 credential-free, 32 live PostgreSQL) in 30.80 seconds. Four legacy connectivity probes involving the development database were excluded; their G2 verification remains recorded. No tests were disabled. Python and npm audits reported zero known vulnerabilities. Frontend typechecking, lint and production build, Ruff, formatting, Bandit, Git whitespace, and targeted source secret checks passed. The actual built sign-in page was inspected in Chrome at 1440px and 390px widths without horizontal overflow. The fresh final audit subsequently passed 349 Python cases (315 credential-free and 34 dedicated testing database checks), the dependency audits, and public browser checks at 1440, 768 and 390 pixels. Actual hosted QA passed both fixture generations, validation, role scoping, publication gates, manual editing, leave approval, regeneration, CSV export and retirement. Final hosted feasible and incomplete generation took 14.25 s and 14.05 s end-to-end, regeneration 20.81 s. The first employee request took 24.39 s; its cold-start contribution is unverified. The real local browser regression passed all 15 view/layout and 24 mutation checks with 109 API requests under the unchanged subject rate limit. Final hosted release `d8629ae` passed **all 129 acceptance checks**, including all 15 five-view/viewport assertions, CRUD, independent validation, role scoping, publishing, CSV, session revocation and retirement. Optimization/model preparation measured 6.814 s, 6.514 s and 9.507 s for feasible, incomplete and regeneration cases, respectively, under the 10-second budget. The final full local regression passed 372 Python cases; additional targeted tests passed. See the [final acceptance report](docs/final-acceptance-report.md) and [matrix](docs/final-test-matrix.md).

| Fixture / employees | Solver status | Total time | Validation | Windows peak working set |
|---|---|---:|---:|---:|
| Feasible / 32 | OPTIMAL | 2.171 s | 0.140 s | 134.74 MiB |
| Feasible / 64 | OPTIMAL | 6.750 s | 0.391 s | 161.95 MiB |
| Feasible / 100 | OPTIMAL | 9.609 s | 0.563 s | 184.48 MiB |
| Incomplete / 32 | OPTIMAL | 1.218 s | 0.078 s | 135.15 MiB |

All four were independently hard-valid. The incomplete fixture had 163 headcount shortage units and 7,530 capacity shortage points. Earlier stress execution returned a feasible incumbent after four proven priorities. Timing and optimality depend on input and machine capacity. See [G3 benchmark evidence](docs/g3-verification.md), [release verification](docs/release-verification.md) and [traceability](docs/requirements-traceability.md).

Run credential-free tests and frontend checks:

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests -m "not integration"
.\.venv\Scripts\python.exe -m ruff check backend scripts
.\.venv\Scripts\python.exe -m ruff format --check backend scripts
.\.venv\Scripts\python.exe -m bandit -r backend/app scripts -q
npm run typecheck --prefix frontend
npm run lint --prefix frontend
npm run build --prefix frontend
```

## Datastraw reasoning questions

### 1. How did you model employees, brands, processes, pods, and their relationships?

Pods contain employees and brands; each pod has a designated lead. A brand-process join defines the process responsibilities of a client. Employee skills and assignments define qualifications, primary/backup eligibility and capacity. Coverage rules attach demand, shift and operating calendar to each brand-process. Leave, holidays, availability and weekly-off rules govern employee capacity. Rosters hold one employee-day entry plus positive allocations to brand-process and shift. UUIDs, scoped foreign keys and revisions preserve relationships and history.

### 2. How does your system generate a roster and determine whether it satisfies the required constraints?

It loads an immutable, workspace-scoped monthly snapshot and constructs eligible allocation variables. CP-SAT enforces hard employee constraints while optimizing the five ordered objectives. After solving, a separate validator recomputes capacity, distinct headcount, eligibility, overlaps, rest, weekly days and boundaries using actual allocations. Only hard-valid solutions can be saved as drafts. Publication requires zero critical conflicts and current transactional input/roster versions.

### 3. How did you handle the difference between single-resource brands and brands with multiple employees?

Assignments model many-to-many relationships independently of the brand's primary staffing count. Single-resource brands can split one employee's 100 daily points among compatible processes in one shift. Shared or split multi-resource processes can require several distinct employees and greater than 100 total points. Dedicated work requires a 100-point allocation. Backups must have explicit skills and assignments and available residual capacity.

### 4. What happens when an employee manages all processes for a brand but is unavailable on a required working day?

Approved leave, fixed off or other hard unavailability removes that employee's eligible work for the affected dates. The engine evaluates other explicitly eligible employees, respecting their existing workloads, shifts and weekly/rest limits. If no backup can cover demand, the validator records capacity and headcount shortages. In B01's demonstrated case, mandatory offs produce unresolved gaps; the draft cannot publish.

### 5. How does your system handle conflicting requirements or insufficient staffing?

Hard constraints remain binding. Separate headcount and capacity shortage variables allow the optimizer to find the best possible draft when staffing is insufficient. Conflict records explain which date and process are short, expected versus actual coverage, severity and the next action. B13 verifies that two workers can satisfy 200 points but cannot meet a revised 300-point/three-person requirement. The manager may approve changes or regenerate, and critical conflicts block publication.

### 6. Which parts of the process did you automate, and which did you leave under human control? Why?

The system automates calendar evaluation, eligible allocation generation, constraint checks, objective optimization, coverage calculations, conflict reporting and backup analysis. Managers configure relationships and policies, approve or reject leave, decide manual edits, review conflicts and explicitly publish a roster. These choices reflect business tradeoffs and accountability; automation should never silently override personal availability or publish a schedule with unresolved requirements.

### 7. If the company doubled its team and brand count, what would you change about your solution?

The schema supports additional brands and staff without changing the relationships. Model limits, indexed workspace queries and sparse eligibility variables avoid a full Cartesian product. A 64-employee scaled fixture with the same 25-brand demand completed in 6.750 seconds, and 100 employees completed in 9.609 seconds; doubling both employees and demand has not been benchmarked. I would profile that combined workload, improve eligibility indexing and partition/regenerate affected pods where cross-pod eligibility permits, then tune time and resource limits using real measurements.

### 8. If you had one additional week to work on this, what would you improve first?

I would prioritize richer impact previews and focused partial regeneration, a comprehensive authenticated browser regression suite and deployment/load monitoring. I would refine candidate explanations, accessibility and event-driven stale-coverage handling, then benchmark more diverse employee/brand configurations on the actual hosting tier. The largest fixture's validator exceeded the aspirational 500 ms edit target, so profiling and indexing that path would also be a priority.

## Known limitations

- Public deployment, live identity configuration and authenticated browser walkthrough are pending explicit authorization and configuration.
- Persisted assignment effective-date and employee-specific allowed-shift fields require an approved schema extension; domain inputs support these optional restrictions, and persisted eligibility currently uses active assignments and coverage rules.
- Changes use full monthly regeneration with previous allocations as a disruption baseline. Targeted partial regeneration is deferred.
- Linux wheel hashes and compatibility are verified, but native hosted startup, memory, latency and Supabase grants require authorized deployment checks.
- Gitleaks is not available locally; targeted secret-pattern checks passed with synthetic test fixtures reviewed. ESLint 9 and the Starlette httpx test-client path have upstream deprecation notices. A future reviewed upgrade is recommended.

All sample data is fictional. No real external credentials are included in this repository.
