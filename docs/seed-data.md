# G2-E fictional scheduling input fixtures

Two deterministic input-only fixtures are available: `intended-feasible` and `intentionally-incomplete`. Both use the approved December 2026 primary staffing and capacity patterns. The intended-feasible name records the design intention only; G3 must establish mathematical feasibility using CP-SAT and independent validation. There are no roster, roster entry, allocation, published snapshot or solver result records in either seed.

## Counts per workspace

| Entity | Intended-feasible | Intentionally-incomplete |
|---|---:|---:|
| Employees | 32 | 32 |
| Brands | 25 | 25 |
| Pods / designated leads | 4 / 4 | 4 / 4 |
| Processes | 5 | 5 |
| Brand processes | 61 | 61 |
| Primary assignments | 64 | 64 |
| Backup assignments | 8 | 8 |
| Employee skill records | 64 | 64 |
| Shifts | 3 | 3 |
| Coverage rules | 61 | 63 |
| Holidays | 2 | 2 |
| Availability overrides | 2 | 2 |
| Approved leave / comp-off | 2 / 1 | 2 / 1 |
| Fixed weekly offs / preferences | 32 / 32 | 32 / 32 |
| Boundary records | 128 | 128 |
| Inactive provenance membership / bootstrap audit event | 1 / 1 | 1 / 1 |

Primary staffing follows G1 and MASTER_SPEC §7 exactly. 20 brands have one primary employee, three have two and two have three (80%/20%). There are eight employees per pod. Names are explicitly fictional and do not identify a real brand or person.

## Scenario mapping

- B01 daily including holidays, no backup, E01 fixed Sunday off; intentionally incomplete coverage on Sundays. Intended-feasible B01 closes Sunday, as do all other brands in that fixture.
- B03 CS/NDR/RET 50/30/20; E03 approved leave on December 10 in the incomplete fixture. E02 is explicitly assigned and skilled as NDR backup with a 40-point cap. E02 has 60 points of own B02 demand and 100 available that day, giving 40 points of potential headroom if own coverage is allocated on the same shift. No actual allocation is claimed. Remaining B03 shortfalls must remain visible.
- B07/B24 split CS and ACC between two employees; B07 CS uses its baseline brand calendar, ACC closes Sundays and holidays. B13/B25 share dedicated CS; B19 splits dedicated NDR/RET/OPS among three employees. Morning, Mid and Evening shifts are 09:00–18:00, 12:00–21:00 and 14:00–23:00 IST respectively.
- B13's approved initial demand is 200 points, headcount 2. In the incomplete fixture E14 has approved leave December 15–16; E15 (Monday off) and E16 (Thursday off) are eligible and available on both dates. December 15 retains 200/2; a nonoverlapping effective-date exception on December 16 requires 300/3, demonstrating different day-specific staffing demand and the intended shortfall when one employee is absent. December 17 restores 200/2. The later same-date operational demand-edit scenario remains for G6.
- Eight approved lighter brands use CS 40/NDR 20. Eight cross-trained employees have explicit fractional NDR backup assignments: E02→B03, E04→B05, E10→B10, E12→B12, E18→B16, E20→B18, E26→B22, E28→B20. B19 dedicated allocations require 100 points; no fractional backup is assumed eligible to cover them.
- Incomplete fixture uses the exact explicit G1 calendar groups. The intended-feasible variant uniformly closes Sunday while preserving brand holiday policy, and places approved leave on closed Sundays. B13's staggered fixed offs and E14's configurable five-day limit remain; all other employees default to six. Preferred offs are explicit soft inputs. Neither fixture is labeled solver-verified.
- Fictional holidays are December 25 (G1) and November 30 (prior context for approved comp-off). E04 has explicit prior holiday working history on November 30 using Morning shift, holiday work eligibility and comp-off eligibility. Approved comp-off on December 27 references that source. Other boundary records on November 30 and January 1–3 explicitly record off, covering partial ISO weeks and adjacent rest boundaries. Actual prior allocation details are deliberately unavailable; boundary records are fictional fixed context, not a fabricated historical roster.
- E02 has an explicit 100-point December 10 availability; E10 has 75 points on December 9. Holiday eligibility is true for primaries on holiday-inclusive brands, relevant backups, and E04 prior holiday work; others may be ineligible.

## Provisioning and ownership

Stable UUIDv5 identities derive from a fixed versioned namespace, fixture kind, entity table and stable key. The two workspace identities and all dependent identities are distinct. The same fixture kind is reproducible across isolated databases. The public CLI has no arbitrary namespace option; integration fixtures use unique ephemeral namespaces within test-only rolled-back transactions.

The complete local workspace bootstrap is executed as the dedicated migration/provisioning identity in one transaction, because workspace and membership INSERT legitimately require that identity. Using a separate runtime transaction for the remaining data would break atomic bootstrap and using SET ROLE would require changing verified role memberships. No privileges are broadened. This is an operator-only provisioning operation, not an application runtime path. The preflight verifies target, actual identity, schema ownership/restricted role and migration revision, and serializes concurrent provision attempts with a transaction advisory lock. Pod leads are assigned after employee insertion to respect the circular FK. Initial workspace input revision and row versions start at 1 for the single coherent bootstrap.

The inactive provenance membership exists solely to satisfy the approved leave decision FK. Its synthetic UUID subject has no corresponding Supabase account, credentials or reviewer access and its membership is inactive. No actual user identity or authentication record is provisioned. The single bootstrap audit event records fixture kind/version and is append-only. Seed workspaces are isolated local fictional inputs, not public expiring demo workspaces; reviewer provisioning is a later authenticated workflow.

Repeated execution verifies all workspace-scoped rows in every registered business table, including expected absence of roster history, excluding server-generated creation/update timestamps. An unchanged fixture returns `unchanged` without writing. Missing, changed or additional records in that stable workspace, or the same name with a different identity, cause rejection. No patching, upserting, deletion, blanket reset or trigger bypass. Any creation failure rolls back the entire bootstrap. Future changes to a provisioned fixture are handled by explicit authorized application operations; rerunning the seed is not a reset mechanism.

## Private execution

After the authorized development migration and drift check both succeed, from `D:\RosterDesk`:

```powershell
.\.venv\Scripts\python.exe -m scripts.seed_demo_data --environment development --database rosterdesk_dev --fixture intended-feasible --env-file .env
.\.venv\Scripts\python.exe -m scripts.seed_demo_data --environment development --database rosterdesk_dev --fixture intentionally-incomplete --env-file .env
```

Run the same two commands a second time for idempotency evidence; each should report `unchanged`. Only sanitized fixture names, target and counts are emitted. Do not paste actual credentials. If the migration or seed fails, stop and review rather than attempting a reset. The runner also supports explicitly selected `--environment testing --database rosterdesk_test`, but keep G2-F's testing database free of persistent seeds while running the full integrity suite: its existing audit TRUNCATE denial probe deliberately requires an empty audit table. Live G2-F tests create uniquely scoped seeds inside rollback-only transactions, verify idempotence and isolation, and verify complete rollback after an injected database constraint failure. They do not delete committed protected history.

## Evidence and limitations

Credential-free structural tests verify exact counts, mapping, workspace-aware references, eligibility, capacity limits, calendar windows and nonoverlap, leave/comp-off provenance, boundary context, deterministic IDs, absence of active authentication and roster results, and read-only idempotence/conflict behavior using mocks. G2 live verification is complete. G3 implemented generation, independent validation and rollback-only full dataset persistence.

G2-E and G2-F are closed based on the user's report: both development fixtures were created, both repeated runs returned unchanged, and all 295 tests passed including 28 live PostgreSQL checks. The intended-feasible dataset solved with zero critical conflicts; the incomplete dataset was hard-valid with critical coverage shortages. See [G3 verification](g3-verification.md).
