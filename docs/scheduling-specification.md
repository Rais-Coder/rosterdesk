# Mathematical scheduling specification

G1, proposed implementation contract for G3. Policies in [assumptions](assumptions.md). G0 M07, M09–M22, M28–M31, E03–E07, S16–S17, S21. No solver run has occurred.

## Sets and parameters

- E: active employees; D: local dates of selected month; B: brands; P: processes; S: shifts. K: open coverage slots k=(b,p,d,s) after effective calendar and holiday evaluation. W: ISO weeks intersecting D.
- A ⊆ E × K: eligible employee-slot pairs with active assignment, skill, active resources and permitted shift/day. Closed/ineligible pairs have no variable and are treated as zero.
- C[e,d] ∈ [0,100]: available daily points after hard restrictions. C[e,d,s] ≤ C[e,d] also applies touched-date holiday/leave/availability restrictions for overnight shifts.
- m[e,k] ∈ [1,100]: slot minimum allocation (default fractional 20); dedicated m=100. M[e,k] ≤ 100: assignment cap and employee shift capacity; omit pair if M<m.
- Dcap[k]>0 and H[k]>0: required points and distinct headcount (may exceed 100 points); demand is minimum coverage, not maximum. Default slot headcount one if explicitly configured; all resolved rules carry both values.
- L[e] ∈ {5,6}: weekly limit; R: rest policy in minutes, default 660; start/end timestamps from shift catalog and roster date.
- F[e,W]: fixed working days in known adjacent context; context includes explicit work/off and shift intervals; unknown context flagged.
- a0[e,k], x0[e,k]: previous schedule reference, zero for newly absent pair only when an actual baseline exists; include union of old/new eligible pairs for disruption, with removed pairs fixed at zero.
- backup[e,k] flag; preferredOff[e,d] flag. All inputs versioned and validated before modeling.

## Decision variables

| Symbol | Domain | Meaning |
|---|---|---|
| w[e,d] | binary | employee works on date |
| y[e,d,s] | binary | shift selected |
| x[e,k] | binary | positive allocation to slot |
| a[e,k] | integer 0..M | allocation points |
| u[k] | integer 0..Dcap[k] | capacity shortage |
| h[k] | integer 0..H[k] | distinct headcount shortage |
| z[e,k] | integer 0..100 | absolute allocation change from baseline |

## Hard constraints

For every eligible pair k=(b,p,d,s):

```text
m[e,k] * x[e,k] <= a[e,k] <= M[e,k] * x[e,k]
x[e,k] <= y[e,d,s] <= w[e,d]
sum(k on d) a[e,k] <= C[e,d] * w[e,d]
sum(k on d,s) a[e,k] <= C[e,d,s] * y[e,d,s]
y[e,d,s] <= sum(k on d,s) x[e,k]
w[e,d] <= sum(k on d) x[e,k]
sum(s) y[e,d,s] <= 1
```

Empty sums equal zero; working/shift variables cannot be active without positive allocations. Dedicated allocation has m=M=100; daily cap precludes any other positive allocation. Approved leave, comp-off, fixed offs, unavailable or ineligible holiday days set C=0 or eliminate affected overnight pair. Pending leave has no hard effect. No variables for closed slots or ineligible pairs. Validate that assignments and employee skills are explicit. Each employee has at most one x per slot, so headcount cannot be double-counted.

For each ISO week W:

```text
sum(d in D intersect W) w[e,d] + F[e,W] <= L[e]
```

When context is missing, use known working days as a lower bound for draft planning only; mark every unresolved constraint critical. For candidate shifts i,j whose actual intervals overlap or whose chronological gap is less than R, impose y[i]+y[j]<=1. For overlap/rest conflict against fixed outside-month work impose y[i]=0. Compute actual timestamps including overnight end on next date. Example Morning/Mid overlap 12–18, Morning/Evening overlap 14–18, Mid/Evening overlap 14–21. Evening ending 23:00 followed by 09:00 next day gives 10h (<11), while 12:00 gives 13h. Midnight is not a reset of availability or rest. Check neighboring published months before publication; update affected neighbor stale flags if operational inputs change.

## Coverage shortages

For each open slot k:

```text
A[k] = sum(e) a[e,k]
N[k] = sum(e) x[e,k]
u[k] = max(0, Dcap[k] - A[k])
h[k] = max(0, H[k] - N[k])
```

Use exact integer max equalities (CP-SAT AddMaxEquality with bounded integer expressions or equivalent), not solely relaxed inequalities. Positive shortages are allowed in drafts. Physical constraints remain hard. Validator reconstructs A and distinct eligible headcount independently from persisted allocations and never trusts slack values or solver claims. Closed slot allocations are critical violations even if demand is zero.

## Objective and execution

Use sequential lexicographic CP-SAT passes, minimizing in order:
1. sum(h[k]).
2. sum(u[k]).
3. sum(z[e,k]), where z=abs(a-a0); use exact absolute equality across union of baseline/new pairs. For initial generation without baseline, disruption objective is zero.
4. sum(x[e,k] for backup pairs).
5. sum(preferredOff[e,d]*w[e,d]) plus fairness penalty. For comparable employees (same configured weekly pattern), fairness uses absolute deviations of weekend working-day counts from a shared integer group target (floor of total group weekend work / group count), expressed with bounded integer variables. Fixed/approved absences remain hard; fairness affects only ties in earlier objectives.

Use one monotonic deadline of 10 seconds from solve start inclusive of all optimization passes; each pass receives remaining time. Freeze a level only if proven OPTIMAL; if FEASIBLE but unproven, retain incumbent and stop lower priorities. If budget expires during a later pass, retain last independently validated candidate consistent with previously proven levels; report actual last status and proven levels separately. First pass UNKNOWN with no verified candidate produces no roster. No weighted dominance constants are needed. Bounds for all variables and aggregates must fit signed 64-bit integer; check before model construction. Initial proposed caps: 100 active employees, 100 brands, 20 processes, 31 days, 10 shifts, 100,000 eligible allocation pairs, 50,000 open slots; reject model exceeding any cap with 422 before allocating large arrays. Limit total modeled variable/constraint counts to 500,000 each, estimate before build and enforce on constructed model. G7 measures and adjusts caps if needed.

One backend worker, one concurrent solve globally (fail 409 for another active job), one search worker, off-event-loop execution with bounded worker thread/process and deadline; never release permit until actual worker terminates. No detached unlimited queue. Snapshot inputs under workspace lock and consistent transaction, release DB lock during optimization, then re-lock and check revision and target draft version before saving. Reject stale results with 409. Abort/timeout cannot persist invented schedules.

| Solver status | Behavior |
|---|---|
| OPTIMAL | Independently validate candidate; only proved passes marked optimal |
| FEASIBLE | Independently validate candidate; disclose unproved priorities |
| INFEASIBLE | No roster from failed pass; report hard contradiction; if later pass contradicts frozen prior solution treat as internal inconsistency |
| UNKNOWN | No new verified candidate; prior verified candidate may be retained with explicit status and proven levels |
| MODEL_INVALID | Internal error, safe response, no new candidate |

Independent validator accepts only hard-valid allocations; reports shortage and unknown boundary critical conflicts on incomplete draft. Publication requires zero critical conflicts, current input revision, current boundary snapshot and authorized actor. Persist one employee-date entry per active employee, derive statuses from policy and actual allocations, and calculate coverage from same roster version. For manual edits re-evaluate all hard constraints and affected slots across dates; reject hard-invalid edit, allow incomplete draft with disclosed shortage. Verify real PostgreSQL and independent tests for phantom work/shift, duplicate headcount, partial capacities, overtime/week, boundary uncertainty, invalid eligibility, overnight availability, timeout/status, lexicographic precedence, and both seed scenarios.
