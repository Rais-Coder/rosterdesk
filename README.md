# RosterDesk

A browser-based workforce scheduling and coverage-management system for the Datastraw AI + Tech internship assessment.

## Problem and objectives

Operations teams must prepare monthly employee rosters across multiple client brands, processes and pods while respecting employee availability and client-specific demand. RosterDesk will generate schedules, independently validate coverage, explain shortages, support manual changes and assess the impact of new leave or requirements. Scheduling correctness and security are P0 priorities.

## Current development status

Phase 0 audit accepted. G0 provisionally accepted. G1 design contracts prepared for review. Application code, database migrations, seed fixtures, authentication, optimizer, tests and deployment remain pending.

See [requirements traceability](docs/requirements-traceability.md) and [engineering specification](MASTER_SPEC.md).

G1 design documents: [threat model and role permissions](docs/threat-model.md), [assumptions](docs/assumptions.md), [scheduling specification](docs/scheduling-specification.md), [database contract](docs/database-contract.md) and [security policy](SECURITY.md).

## Proposed technology stack

| Area | Technology |
|---|---|
| Frontend | React, strict TypeScript, Vite, Tailwind CSS, Radix UI, TanStack Query and Table |
| Backend | FastAPI, Pydantic, SQLAlchemy 2, Alembic |
| Database and identity | PostgreSQL, Supabase Auth |
| Optimization | OR-Tools CP-SAT |
| Verification | Pytest, Ruff, ESLint, TypeScript, Gitleaks, pip-audit, npm audit |
| Deployment | Vercel frontend, Render backend, Supabase PostgreSQL and Auth |

## Planned architecture

```mermaid
flowchart TD
    UI[React frontend] -->|HTTPS bearer token| API[FastAPI]
    AUTH[Supabase Auth] -->|Identity token| UI
    API --> RBAC[JWT and resource authorization]
    RBAC --> SERVICES[Business services]
    SERVICES --> SOLVER[CP-SAT optimizer]
    SERVICES --> VALIDATOR[Independent validator]
    SERVICES --> REPO[SQLAlchemy repositories]
    REPO --> DB[(PostgreSQL)]
```

A modular monolith will enforce workspace scope, transactional revisions and independent validation. Solver work will execute outside the asynchronous event loop with bounded concurrency.

## Planned core functionality

- Deterministic fictional sample data with 32 employees, 25 brands, four pods, five processes and 80% single-resource brands.
- Configurable staff assignments, process calendars, capacity, headcount, weekly offs, leave, comp-offs, holidays and availability.
- Monthly optimization with explicit coverage shortfalls and hard employee restrictions.
- Five roster views: Company, Pod, Brand, Process and Employee.
- Six application workspaces: Overview, Roster, Conflict Center, Team & Pods, Brands & Rules, Leaves & Holidays.
- Manual editing, versioning, independent validation, controlled publication, leave impact and eligible backup recommendations.
- Scoped CSV export and audit history.
- Industrial Forest interface with compact accessible tables, consistent roster versions and explicit error and stale-data states.

## Security-first engineering

Planned controls include verified asymmetric JWTs, trusted membership and three-role RBAC, server-side resource authorization, workspace-scoped queries and composite foreign keys, restricted database runtime roles, strict schemas, TLS, secure browser headers and redacted logs. Publication will require current revisions and independent validation with zero critical conflicts. Test database credentials will be distinct from development credentials. Demo access will use isolated fictional workspaces or individually provisioned reviewer accounts. Security tests will be introduced alongside their controls.

## Repository structure

Current documentation includes this README, AGENTS.md, MASTER_SPEC.md, .gitignore, .env.example and docs/requirements-traceability.md. The following structure is planned for future gates.

```text
backend/
  app/{api,core,models,schemas,repositories,services,scheduling}/
  migrations/
  tests/
frontend/
  src/{features,components,services,types,styles}/
scripts/seed_demo_data.py
docs/
  requirements-traceability.md
  threat-model.md
  assumptions.md
  scheduling-specification.md
  database-contract.md
  test-report.md
SECURITY.md
```

## Local setup

**Pending G2–G5.** Python 3.12.6 and Node.js 22.20.0 are the current local baselines. Node dependency/hosting compatibility and reported PostgreSQL 19.0/cloud compatibility require verification. Reproducible lockfile installation and startup commands will be documented after implementation.

## Database setup

**Pending G2.** Local development and testing databases will use distinct migration and runtime identities. Database provisioning, connection configuration, Alembic migration and seed commands will be documented once verified. The existing environment template contains placeholders.

## Testing

**Pending implementation.** G2 introduces real PostgreSQL constraint and privilege tests, G3 scheduling and validation tests, G4 authorization tests, G5 API/UI tests and G6 change handling tests. G7 consolidates security, dependency and performance verification. Actual commands, exits and results will be recorded as gates complete.

## Deployment

**Pending G8.** Proposed hosting is Vercel, Render and Supabase. Provider limits, HTTPS, TLS verification, secure configuration and isolated reviewer access must be verified before submission.

## Assumptions and limitations

- Capacity points and headcount are independent. A full shift corresponds to 100 points.
- Separate feasible and intentionally incomplete fixtures will demonstrate both valid scheduling and explicit shortages.
- Unknown adjacent-month history is explicit and blocks publication when mandatory constraints cannot be established.
- Eleven-hour rest is a proposed configurable business policy; legal applicability is unverified.
- Published history and original validation context must be preserved.
- Default six working days per ISO week, configurable five or six; at most one shift per employee/date. Headcount shortage takes priority over capacity shortage.
- The estimated assessment cutoff is 21 December 2026, calculated from the reported 17 December recruitment email. Exact cutoff remains unconfirmed. Target submission is 20 December, subject to verification.

## Development gates

| Gate | Scope | Status |
|---|---|---|
| Phase 0 | Read-only audit | Accepted |
| G0 | Requirements traceability | Provisionally accepted |
| G1 | Threat model and assumptions | Design documents complete; review pending |
| G2 | Schema, migrations, seed data | Pending |
| G3 | Optimizer and validator | Pending |
| G4 | Authentication and authorization | Pending |
| G5 | Backend APIs and frontend workspaces | Pending |
| G6 | Operational changes | Pending |
| G7 | Security and performance verification | Pending |
| G8 | Public deployment | Pending |
| G9 | Documentation | Pending |
| G10 | Final assessment verification | Pending |

## Datastraw reasoning questions

The following questions are reproduced from assessment page 6, section 8. Answers will be completed using implemented and verified behavior.

1. How did you model employees, brands, processes, pods, and their relationships?

   **Pending G2/G9:** Explain actual schema and relationships.

2. How does your system generate a roster and determine whether it satisfies the required constraints?

   **Pending G3/G9:** Explain implemented optimizer, validator and evidence.

3. How did you handle the difference between single-resource brands and brands with multiple employees?

   **Pending G2–G3/G9:** Explain implemented allocation and coverage model.

4. What happens when an employee manages all processes for a brand but is unavailable on a required working day?

   **Pending G6/G9:** Describe verified single-resource absence behavior.

5. How does your system handle conflicting requirements or insufficient staffing?

   **Pending G3/G6/G9:** Explain demonstrated shortages, constraints and publication handling.

6. Which parts of the process did you automate, and which did you leave under human control? Why?

   **Pending G5–G6/G9:** Describe implemented workflows and rationale.

7. If the company doubled its team and brand count, what would you change about your solution?

   **Pending G7/G9:** Use measured performance and observed constraints.

8. If you had one additional week to work on this, what would you improve first?

   **Pending G9:** Prioritize improvements based on verified limitations.

## Submission deliverables

- [ ] Working public application URL with fictional sample data.
- [ ] Reviewer login instructions, if required.
- [ ] Accessible GitHub source repository and verified setup instructions.
- [ ] Safe environment example and reproducible dependency lockfiles.
- [ ] Eight completed reasoning answers.
- [ ] Short approach note (2–3 sentences).
- [ ] Accessible LinkedIn profile link.
- [ ] Mandatory requirements and security verification completed.
- [ ] Deadline, submission recipients and subject verified.
- [ ] Submission authorized and sent.
