# G3 scheduling verification

19 December 2026. G3 implements scheduling, independent validation and draft persistence. The G4 API and publication workflow require separate approval.

## Dependencies

OR-Tools 9.15.6755, absl-py 2.5.1, immutabledict 4.3.1, numpy 2.5.5, pandas 3.1.2, protobuf 6.33.6 and python-dateutil 4.0.0 were installed using the approved Windows Python 3.12 AMD64 hash-pinned lock. All 53 prior package versions and hashes were preserved; 60 installed versions verified. Official PyPI release hashes matched before installation. Proposed and installed pip-audit scans both reported zero known vulnerabilities among all 60 packages, without skipped packages. pip check and an optimal CP-SAT smoke test passed. The selected version is pinned in the manifest; Linux x86-64 deployment needs a separately verified binary-wheel lock and installation verification. OR-Tools and NumPy identified wheels require glibc 2.27 or newer.

## Scheduling

The immutable domain and calendar evaluate inclusive effective dates, weekday masks, independent client holidays and employee eligibility, approved leave and comp-off, fixed and preferred weekly offs, date-level capacity, explicit skills and assignments. CP-SAT uses positive integer allocations, binary work and shift coupling, one shift per date, daily/overnight capacity, minimum allocation, dedicated 100 points, ISO weekly limits, timestamp overlap/rest and known adjacent work. Missing mandatory history remains critical. Independent validation reconstructs coverage and distinct headcount from allocations.

Objective levels are headcount, capacity, baseline disruption, backup assignments, preferences and fairness. Each proven level is frozen before the next. One search worker, random seed 42, one global solve permit and a shared ten-second optimization budget including model preparation. An async generation entry point uses one bounded worker and retains its permit until actual completion after cancellation. A later UNKNOWN preserves the previous candidate; FEASIBLE is disclosed. Independent validation occurs after optimization and is timed separately. Candidate generation creates new draft versions; it cannot publish.

Database reads use workspace-scoped rows and manager authorization, a short workspace lock, immutable snapshot and canonical SHA-256 fingerprint. The solver runs after the load transaction closes. Persistence re-locks the workspace, rechecks current revision, baseline version and fingerprint, independently validates and writes the roster, employee-day entries, allocations, conflicts, snapshot and audit record atomically. Adjacent published schedules take precedence, using the historical shift catalog from the publication snapshot; missing relevant history is unknown. G4 must enforce authenticated caller identity and all mutations must follow the shared workspace-first locking protocol.

The approved SQL schema stores active assignments and capacity, with no assignment effective-date or per-employee allowed-shift columns. The domain supports those optional restrictions for explicit input; persisted assignments currently use their active status and coverage rules. Any database extension requires separate approval. No migration or development database write occurred in G3.

## Benchmarks

Command: from the repository root, run `.\.venv\Scripts\python.exe -m scripts.benchmark_scheduling --employees 32` (repeat for 64 and 100, or add `--fixture intentionally-incomplete`). Each benchmark is a separate process. Scaled fixtures clone employee eligibility, calendar restrictions and boundary context, preserving the 25-brand, four-pod, five-process demand. Windows process peak working set includes native solver memory and Python runtime. These are local fictional input benchmarks, not hosted performance tests.

| Fixture | Employees | Status | Total seconds | Optimization seconds | Validation seconds | Peak MiB | Model vars / constraints | Objective values (ordered) |
|---|---:|---|---:|---:|---:|---:|---|---|
| Intended feasible | 32 | OPTIMAL | 2.171 | 2.031 | 0.140 | 134.74 | 8740 / 14133 | 0, 0, 0, 0, 150 |
| Intended feasible | 64 | OPTIMAL | 6.750 | 6.359 | 0.391 | 161.95 | 14254 / 25040 | 0, 0, 0, 0, 145 |
| Intended feasible | 100 | OPTIMAL | 9.609 | 9.046 | 0.563 | 184.48 | 20516 / 37403 | 0, 0, 0, 0, 145 |
| Intentionally incomplete | 32 | OPTIMAL | 1.218 | 1.140 | 0.078 | 135.15 | 9076 / 14492 | 163, 7530, 0, 1, 154 |

All four independently hard-valid; the three intended-feasible cases had zero critical conflicts, and the incomplete case had explicit critical shortages. All five objective passes proven in these runs. An earlier 100-employee run returned FEASIBLE after four proven levels (10.906 seconds total, 0.859 validation seconds); timing and optimality can vary. Standard dataset met five-second target. B01 uncovered on forced off days; B03 December 10 NDR backup candidate can supply 30 points from available residual capacity; B13 December 15 meets 200 points/two people, December 16 demand 300/three produces a shortage. Shared allocations remain within employee capacity. Changed inputs reject stale draft persistence.

## Verification

Final test-only integration-enabled command:

```powershell
$env:ROSTERDESK_RUN_G2D_INTEGRATION='1'
$env:ROSTERDESK_RUN_G2F_INTEGRATION='1'
$env:ROSTERDESK_INTEGRATION_ENV_FILE='.env'
try {
    .\.venv\Scripts\python.exe -m pytest backend/tests -q --tb=short -k 'not test_local_postgresql_identity_and_privileges'
} finally {
    Remove-Item Env:ROSTERDESK_RUN_G2D_INTEGRATION,Env:ROSTERDESK_RUN_G2F_INTEGRATION,Env:ROSTERDESK_INTEGRATION_ENV_FILE -ErrorAction SilentlyContinue
}
```

316 passed, 4 deselected in 19.30 seconds; 287 credential-free and 29 testing PostgreSQL checks. Four legacy connectivity cases excluded because their cross-database connection probes include rosterdesk_dev. Existing G2 connectivity evidence remains valid. No tests were removed. The live suite uses the restricted runtime identity for snapshot and draft writes, stale rejection after a separate committed change, isolation and rollback. Full 32-employee datasets were additionally provisioned and persisted inside owner rollback-only test transactions, with 992 entries each and independently validated critical conflict state. All temporary workspace/roster records were rolled back or existing approved fixture cleanup ran.

Ruff lint/format, Bandit, pip check and Git whitespace checks passed. Existing Gitleaks executable unavailable; targeted ripgrep pattern scan of new scheduling source, tests, benchmark and dependency files found no credential patterns. Full repository secret scan remains pending with approved tooling. No credentials printed or inspected interactively. No commits or push.

## G4 handoff

G3 functionality is verified against fictional data and local testing PostgreSQL. G4 remains subject to explicit approval. Remaining work includes authenticated API integration, editable rule and leave paths using consistent locks, publication with current boundary validation, API response codes, user-facing impact previews, Linux wheel lock verification and deployment resource measurements. The measured 100-employee validator time exceeds the aspirational 500 ms edit-validation target; G7 must measure actual edit workloads and refine as needed.
