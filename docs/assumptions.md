# Modeling assumptions and decisions

G1 design contract, 18 December 2026. Sources: MASTER_SPEC.md, research PDF, assessment and approved G1 request. All controls and fixtures remain planned. See [mathematics](scheduling-specification.md), [database contract](database-contract.md) and [threat model](threat-model.md).

## Operational policies

| Policy | Decision |
|---|---|
| Time zone | Asia/Kolkata; store instant timestamps with time zone and local roster dates separately |
| Working week | ISO Monday–Sunday, configurable 5 or 6 days, default 6 |
| Fixed weekly off | Hard prohibition on work |
| Preferred weekly off | Soft penalty; required coverage takes priority |
| Leave and comp-off | Approved inclusive date range prohibits work; pending requests remain visible but do not remove capacity; rejected/cancelled requests do not restrict work |
| Holiday eligibility | Client calendars and employee eligibility independent. Employee must explicitly be eligible for holiday work; default false. Holiday work may make employee eligible for manager-approved comp-off under configurable employee holiday-work/comp-off eligibility flags; no automatic leave approval or entitlement accounting |
| Availability | Default employee capacity when no date override exists; override is an upper bound, combined using min; any hard prohibition overrides capacity to zero |
| Capacity | Integer 0–100 employee/day; positive allocation 1–100; 100 equals a full shift. Fractional minimum defaults 20, configurable 1–100; dedicated exactly 100 |
| Headcount | Distinct eligible employees meeting minimum allocation per brand-process-date-shift; separately evaluated from capacity |
| Shift catalog | Morning 09:00–18:00, Mid 12:00–21:00, Evening 14:00–23:00 IST; all overlap |
| Shift policy | At most one shift per employee per roster date. Compatible processes on that shift may share daily capacity. Default minimum rest 11 hours, configurable workspace business policy, legal applicability unverified |
| Overnight shifts | End earlier than start means next local date; equal times invalid. Attribute workday to start date; overlap/rest and availability restrictions evaluated over every touched local date and actual timestamps. Capacity for overnight work uses minimum applicable available capacity across touched dates, while only start date contributes a working day; prohibit actual overlapping shifts even across dates |
| Boundary context | Adjacent active published schedules are fixed facts; explicit work/off history for missing dates needed for partial ISO weeks and neighboring shifts. Unknown remains unknown, never interpreted as off. Block publication if unresolved mandatory checks remain |
| Rule precedence | Effective dates inclusive, weekday mask, holiday policy. Holiday excluded closes slot even if weekday open. Including holidays still requires selected weekday. No applicable rule means closed; reject conflicting overlapping effective rules and duplicate overlapping slots at write/validation. Adjacent nonoverlapping intervals permitted |
| Closed slots | No allocation. Zero open demand is represented by closure, not positive headcount with zero capacity |
| Objective | Headcount shortage first, capacity shortage second, disruption third, backup fourth, fairness/preferences last. This is an internal business assumption |
| Severity | Critical: hard violations, unknown mandatory boundary, any open-slot shortage or stale inputs at publication. Warning: preferred off/fairness tradeoff. Informational: closed slots, pending requests, validated coverage and solver nonoptimal status |
| Published history | Immutable allocations and validation input snapshot. Operational impact marks published version stale; new draft and publication supersede prior version without rewriting history |
| Backup | Explicit eligibility and skills, actual residual capacity on same shift, rest, holiday/leave/weekly budget and minimum allocation; revalidate before apply |
| Changes | Manager-controlled preview/apply and publication; preserve unaffected allocations where feasible; document full regeneration fallback |
| Privacy | Fictional data only; minimum necessary cross-pod coverage information, no employee personal leave details across pods |

## Deterministic demo policy

Use December 2026. For every employee provide explicit boundary records for November 30 and January 1–3 (partial ISO weeks), plus any earlier/later dates necessary for rest checks at actual shift timestamps. January 1–3 and November 30 are fictional fixed schedules, with explicit off/work and shifts; seed off context where policy permits, then independently validate. Published adjacent-month records take precedence over synthetic context. If a real adjacent month is subsequently published, validate both neighbors against its actual schedule.

Primary staffing follows MASTER_SPEC §7: North E01–08/B01–07, Growth E09–16/B08–13, Retention E17–24/B14–19, Support E25–32/B20–25. Leads E01/E09/E17/E25. 20 single, 3 double, 2 triple brands. Processes CS/ACC/NDR/RET/OPS. Primary assignment counts exclude backups.

Explicit calendar groups for the intentionally incomplete baseline:

- Daily including holidays: B01, B03, B06, B09, B12, B15, B18, B21, B24.
- Daily except holidays: B04, B07, B10, B13, B16, B19, B22, B25.
- Sunday and holidays off: B02, B05, B08, B11, B14, B17, B20, B23.
- B07 CS uses its brand calendar; ACC uses Sunday and holidays off.

Default single-brand CS 50/NDR 30/RET 20. B02/B04/B09/B11/B15/B17/B21/B23 use CS 40/NDR 20. B07/B24 split CS/ACC; B25 shared CS; B13 shared dedicated CS demand 200/headcount 2; B19 split NDR/RET/OPS. Dedicated demand 100 per split process. B25 initial demand 200/headcount 2. Fictional holiday December 25. Explicit holiday eligibility for staff assigned to holiday coverage and at least one ineligible employee. Include approved leave, approved comp-off, preferred/fixed offs and variable capacity.

Provide separate test fixtures:
- Intentionally incomplete: B01 daily with no backup; hard weekly offs create shortage. B03 on selected open day with eligible E02 backup and 40 actual residual points, NDR need 30; other uncovered process demand remains visible. B13 on selected nonholiday day with one absent, two available, each 100, verified weekly/rest budget; 200 satisfied, 300/3 shortfall after change.
- Feasible: independently constructed separate workspace with same primary staffing counts, operating days aligned to hard availability and sufficient eligible staff for each required slot. For example, all primary-only full-demand brands close on a common fixed weekly off, and approved leaves occur on closed days or have verified substitute capacity. Select fixtures with explicit boundary context and separate all-three-calendar demonstration in incomplete baseline. Feasibility remains unverified until G3 solve plus independent validation.

## Environment and compatibility

Retain Python 3.12.6 and Node 22.20.0 provisionally, Docker optional. Before dependency installation in G2, verify local PostgreSQL server version using an authorized local connection, compare cloud target major version and supported SQL features, psycopg/SQLAlchemy/Alembic compatibility, OR-Tools Windows x64 Python 3.12 wheel availability, transitive dependencies, supported Python versions and package sources. Before G5 verify Node engine constraints for Vite, React, TypeScript, Tailwind, Radix and TanStack and Vercel runtime. Select reviewed versions, lock direct/transitive dependencies and test clean install. Network/installation requires approval; no replacement absent demonstrated incompatibility. Provider limits, cloud PostgreSQL connection mode, JWKS/signing algorithm and TLS verification remain G4/G8 prerequisites. No cloud claims verified in G1.

## Scope and remaining validation

G1 defines policy, not implementation evidence. One backend worker, one global concurrent solve, one search worker and ten-second shared optimization budget. Initial request/model/rate limits are specified in the threat model and mathematical contract; measure and tune in G7. Defer alternative comparisons, AI explanations, notifications, MFA, advanced analytics, microservices, Kubernetes, Redis, styled Excel and complex approval workflows. Deadline estimated 21 December 2026; target 20 December subject to verification. Exact cutoff and submission CC require original email confirmation.
