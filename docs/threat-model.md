# Threat model and authorization contract

G1 design, 18 December 2026. Based on MASTER_SPEC §4, G0 S01–S25 and OWASP principles referenced by the project documents. No certification or implemented control evidence. Likelihood L/M/H and impact L/M/H are qualitative design estimates. P0 blocks release when unresolved; P1 must be reviewed before release. STRIDE categories S spoofing, T tampering, R repudiation, I information disclosure, D denial of service, E elevation of privilege.

## Architecture and trust boundaries

```mermaid
flowchart LR
    B[Untrusted browser] -->|HTTPS login| A[Supabase Auth]
    A -->|Signed access token| B
    B -->|HTTPS bearer API| F[FastAPI trust boundary]
    A -->|Configured JWKS HTTPS| F
    F --> R[Membership and resource policy]
    R --> V[Business services and independent validator]
    V --> Q[Bounded solver worker]
    Q --> V
    V -->|Parameterized SQL over verified TLS in cloud| DB[(Private PostgreSQL schema)]
    M[Separate migration operator] --> DB
```

External dependencies: Vercel static frontend, Render API process, Supabase Auth/JWKS/PostgreSQL, GitHub repository and reviewed package registries. Trust boundaries are browser/API, API/identity provider, API/database, solver inputs/results, workspace and pod scope, migration/runtime identity, and CI/deployment secrets. Assets include identity tokens, membership and role, private employee/leave details, fictional workspace records, historical snapshots and audit, database credentials, source and lockfiles, scheduling integrity and service availability. Threat actors include unauthenticated attackers, malicious employees/leads/managers, abusive reviewers, compromised browser/dependency, accidental developer or administrator and concurrent legitimate managers.

Entry points: login/refresh/logout, /api/v1 resource list/read/create/update/deactivate, generation, validation, edit, publish, impact preview, backup, export, audit, demo reset if enabled, health, external JWKS fetch and separately authorized migration/CI. Treat all path/query/body values and token metadata as untrusted. No frontend DB credentials.

## Authentication and authorization flow

Supabase Auth issues asymmetric JWT. API expects Authorization Bearer. Configure an exact trusted issuer, audience, JWKS URL and allowlist after verifying actual signing algorithm at G4. Verify signature with trusted key ID, exp, nbf when present, issuer, audience, UUID subject and reject missing required claims or unknown algorithms/keys. Cache JWKS bounded with controlled refresh on unknown kid; never follow arbitrary token-supplied URLs. Fail closed when required verification unavailable. Prefer in-memory session; no ambient cookie authentication, no localStorage token persistence. If cookies introduced require secure/HttpOnly/SameSite and CSRF token/origin checks. Exact CORS allowed origins; HTTPS only production. Short-lived tokens; membership checked each request so revoked/expired workspace denies access even with valid token. User metadata never authorizes roles.

Repository queries include workspace_id and resource policy, including filters, nested IDs, joins, counts, exports and audit. Derive scope from verified membership; authorize target before mutation and validate subordinate references. Cross-pod allocations expose only process, date, required/actual points/headcount and minimum necessary anonymized operational status; no unrelated identity/private leave reason. Manager may read full authorized workspace. Lead can edit only own-pod employee allocations to own-pod brands; cross-pod edits require manager. Employee can view own allocations including brand/process labels needed to understand schedule. No public role-change endpoint; trusted administrative provisioning manages memberships outside app API.

## Resource authorization matrix

R read, C create, U update, D deactivate/archive, A approve/reject/cancel approved leave, V validate/preview, G generate, P publish, X export, Z reset; dash means denied. All permissions require active membership and workspace scope; all unlisted operations denied. Deactivation requires dependency checks. Validate and previews read-only within scope, and cannot disclose unscoped data.

| Resource / action | Ops Manager | Pod Lead | Employee |
|---|---|---|---|
| Workspace settings | R/U authorized workspace policy, no identity/expiry edits | R limited display | R own display |
| Membership and roles | R workspace roster membership; no C/U/D role | R own membership | R own membership |
| Pods | R/C/U/D | R own pod | R own pod label |
| Employees | R/C/U/D | R/U own pod scheduling fields, no pod/identity/role changes | R own |
| Processes | R/C/U/D | R relevant catalog | R labels on own allocations |
| Brands/brand processes | R/C/U/D | R own pod; minimal cross-pod coverage | R own allocation labels |
| Skills | R/C/U/D | R/C/U/D own employees for authorized process | R own skills |
| Assignments | R/C/U/D | R/C/U/D own employee and own brand/process only | R own allocations/assignments |
| Coverage rules and shifts | R/C/U/D | R relevant | R own schedule shift |
| Holidays | R/C/U/D | R | R |
| Availability, weekly offs, preferences | R/C/U/D | R/C/U/D own pod employees | R own |
| Leave and comp-off | R/C/U/A own workspace; own pending request only for self; no self approval | R/C/U/A own pod; own pending request only for self; no self approval | R/C/U own pending request; cancel own pending request |
| Boundary context | R/C/U/D | R own pod scoped | R own dates |
| Roster versions | R/G/V/P; archive draft | R/V own pod; no G/P | R own authorized schedule (published only) |
| Draft entries/allocations | R/C/U/D/V | R/C/U/D/V own employee and own brand allocations; no cross-pod writes | — |
| Published entries and historical snapshots | R | R permitted own pod projected view | R own published schedule; no raw snapshot |
| Conflicts, impact and backup | R/V | R/V own pod, anonymized cross-pod impact | R own schedule status only |
| Audit | R authorized workspace, redacted | — | — |
| CSV export | X authorized workspace | X own pod projected data | X own published schedule |
| Demo provisioning/reset | Z only own authorized demo if enabled | — | — |
| Health | Public minimal health response | Public | Public |

Lead changes to employee capacity, weekly policy and own assignments follow same workspace lock, revision and actor auditing as manager changes. Leave approval/rejection and cancellation of approved leave requires authorized decision-maker different from requester employee (including manager own leave); no second identity available means remain pending. Approved requests immutable except authorized cancellation and new request. No destructive delete exposed. Users may not change identity mapping, role, workspace or version via arbitrary fields. HTTP 401 missing/invalid auth; 403 authenticated but forbidden operation or inactive membership where workspace existence is already known; 404 inaccessible/unknown resource with indistinguishable response; 409 stale version/revision or active solve/reset; 422 invalid strict request, inconsistent rule or model cap; 429 rate limit; 413 oversized body. Errors safe, no stack/secret. Use 404 on unknown or unauthorized workspace IDs to avoid enumeration.

## Database and scheduling flow

Runtime receives authorized HTTP request, scoped query, transaction workspace→roster→dependents, version/revision checks, audit atomic commit. Separate migration role owns private schema; runtime grants per database contract. Generation snapshots inputs under lock, releases database transaction during solver, bounded one permit off event loop, then locks and compares revision/version before independently validated persistence. Publication revalidates persisted allocations, actual restrictions, boundary context and current input revision under locks. No critical conflict can publish. See [database contract](database-contract.md) and [scheduling specification](scheduling-specification.md).

## Demo design

Initial minimal delivery uses individually provisioned Supabase reviewer identities with one isolated fictional workspace per reviewer, 24-hour expiration, server-controlled membership assigned by authorized operator, no shared global admin and no public self-service provisioning/reset in fallback. Reviewer account may be workspace Ops Manager with privileges confined to its demo. Provision fictional seed in transactional workspace scope, cap active demos at 10 initially, expire access on every request, disable membership at expiration; authorized maintenance cleanup after expiry only by separate operator under workspace lock, preserving audit according to documented retention. Initial retention proposal 7 days after expiry, then authorized scoped deletion. No production data.

If self-service reset is safely implemented in G5/G8, require authenticated active manager, own demo membership, explicit confirmation and expected revision. Workspace lock plus per-workspace reset/generation exclusion; check active generation before reset, prevent new generation during reset, reject 409 concurrent reset/solve. Atomic reseed of demo data with new revision, keep audit provenance; do not hard-delete published history within reset, archive prior demo records or create new workspace with revoked old membership via trusted operator. No reset on ordinary workspace. Rate limit 1 reset/minute and 5/day per demo, provisioning 1/hour per identity and global active cap; use pre-provisioned fallback if any control unverified.

Initial in-process rate ceilings for single worker: unauthenticated 30 requests/minute/IP, authenticated 120/minute/identity and 240/minute/workspace, generation 2/minute/workspace, global one active solve; body 256 KiB, page max 100, CSV max 10,000 rows, bounded token/JWKS size and connection/request timeouts. Apply before resource-heavy work; do not trust arbitrary forwarded IP; configure trusted proxy. In-memory limiter resets on restart, residual risk documented; G7/G8 validate rates/memory and host constraints. No unbounded result queue.

## STRIDE risk register

Every row is planned, with positive and adversarial verification at indicated gates.

| ID | STRIDE | Attack scenario | Asset | Likelihood | Impact | Priority | Prevention | Detection | Positive test | Negative test | Module | G0 IDs | Residual risk | Gate |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| T01 | S | Forged JWT signature/claims | identity | H | H | P0 | trusted asymmetric JWKS, exact claims | 401 metrics | valid signed token | bad signature, expired, wrong issuer/audience, missing subject | core/auth | S01 | issuer compromise | G4 |
| T02 | S | Algorithm confusion or attacker JWKS URL | identity | M | H | P0 | algorithm allowlist and configured URL | invalid-token reason code | trusted key rotation | alg none, HS confusion, untrusted jku rejected | core/auth | S01 | key rotation outage | G4 |
| T03 | E | User metadata grants manager role | membership | H | H | P0 | trusted membership lookup | denied role event | valid membership | metadata role ignored; revoked membership denied | core/auth | S01,S02 | admin compromise | G4 |
| T04 | E | Broken function authorization, employee publish | roster | H | H | P0 | action permission matrix | 403 audit | manager publish | employee/lead publish denied | api/services | S02,S17 | policy omission | G4,G5 |
| T05 | I | IDOR/BOLA foreign resource UUID | employee records | H | H | P0 | scoped resource lookup | 404 counters | own record | foreign UUID same response as unknown | repositories | S03,S04 | query omission | G4,G5 |
| T06 | I | Cross-workspace join/list/count leakage | tenant data | H | H | P0 | composite FK and scoped queries | isolation tests | own workspace totals | foreign reference/join/export denied | models/repositories | S04 | new route error | G2,G4,G5 |
| T07 | I | Cross-pod private leave details exposed via allocation | employee privacy | H | H | P0 | projected minimal scope | response schema tests | own pod coverage | other pod name/reason excluded | api/services | S03,S04 | inference from small aggregates | G5 |
| T08 | T | SQL injection through search/sort | database | M | H | P0 | parameterized queries allowlisted sort | DB error metrics | normal search | SQL metacharacters inert | repositories | S05 | unsafe future raw SQL | G2,G5 |
| T09 | T | Stored XSS in employee/brand name | session | H | H | P0 | escaped React text, CSP | CSP report/test | normal name | stored script inert | frontend/core | S06 | browser extension | G5,G8 |
| T10 | T | Reflected XSS in search/error | session | M | H | P0 | safe response and CSP | browser testing | normal filter | HTML payload inert | api/frontend | S06,S24 | third-party frontend dependency | G5 |
| T11 | T | CSRF via ambient cookie or untrusted origin | mutations | M | H | P0 | bearer only, exact CORS; cookie CSRF if introduced | origin tests | authorized bearer | cross-site request without token rejected | core/auth | S07 | stolen token | G4,G5 |
| T12 | E | Mass assignment changes role/workspace/status | authorization | H | H | P0 | strict schemas and immutable fields | 422/403 metrics | valid update | extra role/workspace/status rejected | schemas/services | S08,S02 | new schema field | G4,G5 |
| T13 | E | Unauthorized role change via direct membership route | membership | H | H | P0 | no public role mutation; trusted operator | membership audit | provisioned reviewer | arbitrary role update denied | core/auth | S02,S10 | operator misuse | G4 |
| T14 | I | Secrets committed or bundled | credentials | M | H | P0 | ignored files, safe frontend vars, scan | Gitleaks and bundle review | public config only | fake secret detection | core/config | S09,S12 | history leak | G2,G4,G7 |
| T15 | T | Unsafe package install/typosquat | source/runtime | M | H | P0 | review source, names, versions, lockfiles before approval | lockfile diff | reviewed install | unexpected package/source blocked | dependency workflow | S12 | registry compromise | G2,G5 |
| T16 | E | Known dependency vulnerability | runtime | M | H | P0 | pin reviewed versions, vulnerability remediation | pip-audit/npm audit | verified audit run | critical unresolved finding blocks release | dependency workflow | S12 | zero-day | G2,G5,G7 |
| T17 | T | Unsafe AI-generated code omits scope or disables test | integrity | H | H | P0 | human review, gate-specific negative tests, no bypass | diff and test review | scoped feature passes | cross-tenant/stale tests catch omission | all modules | E10,S04,S17 | review gaps | G2–G7 |
| T18 | T | Stale generation saved after input edit | roster integrity | H | H | P0 | snapshot and atomic revision recheck | 409/audit | unchanged snapshot saved | edit during solve rejects stale result | services/scheduling | S14,S21 | contention | G3 |
| T19 | T | Concurrent draft edits overwrite changes | roster | H | H | P0 | expected version, lock | 409 metrics | fresh edit | two same version writers one succeeds | services/repositories | S13 | client retry mistake | G2,G5 |
| T20 | T | Stale publication vs leave approval | coverage | H | H | P0 | workspace lock, revision and validator | audit and stale flag | valid publication | race serializes both orderings | services | S15,S17,S18 | later operational change | G5,G6 |
| T21 | T | Tampered solver output or slack hides shortage | coverage | M | H | P0 | independent actual allocation validation | critical conflict report | valid candidate | wrong slack/phantom allocations rejected | scheduling | S16,S17,E05 | shared bug in policy | G3,G5 |
| T22 | D | Oversize body/page/query exhaustion | availability | H | M | P0 | request size, pagination, rates, timeouts | 429/413 metrics | within limit | oversize/burst rejected | core/api | S20 | distributed flood | G4,G5,G7 |
| T23 | D | Solver abuse concurrent or huge model | CPU/memory | H | H | P0 | caps, one permit/worker, shared deadline | solve metrics/RSS | bounded fixture | second solve and huge model denied | scheduling | S21 | native peak memory | G3,G7,G8 |
| T24 | D | Demo workspace proliferation/reset race | availability/history | H | H | P0 | preprovisioned fallback, TTL caps, reset lock | expired access/reset audit | own demo access | cross-demo reset/expired/active solve denied | core/services | S22,S20 | operator cleanup delay | G4,G5,G8 |
| T25 | T | CSV formula injection with whitespace/control prefix | reviewer device | M | H | P0 | neutralize dangerous prefixes after whitespace/control | CSV fixture tests | normal export | formula values inert | api/services | S23 | spreadsheet parser variations | G5 |
| T26 | I | Sensitive token/leave details in logs | privacy/secrets | M | H | P0 | redaction, safe structured events | log assertions | correlation id present | token/DB URL absent on fault | core/logging | S09,S24 | provider logs | G4,G5 |
| T27 | I | Unsafe error stack or SQL response | secrets/schema | M | H | P0 | safe envelope/debug off | error tests | 422 safe message | DB exception no stack/token | api/core | S24,S25 | host proxy errors | G4,G5,G8 |
| T28 | R | Audit modification or missing audit on rollback | accountability | M | H | P0 | append-only grants and atomic event | DB tests | mutation+audit commit | update/delete denied, rollback no event | models/services | S19 | owner can alter | G2,G5 |
| T29 | I | Unauthorized export by lead/employee | tenant privacy | H | H | P0 | same permissions as views, row cap | export audit | own schedule export | foreign pod/user/tenant denied | api/services | S03,S23 | authorized recipient redistributes | G5 |
| T30 | E | Unsafe cloud config, public schema, debug or no TLS | all data | M | H | P0 | private schema, TLS verify, exact origins, headers, one worker | deployment smoke/grant checks | HTTPS and health safe | bad cert, public Data API grant, debug rejected | core/config | S10,S25 | provider compromise | G8 |
| T31 | E | Runtime database role alters schema or audit | database integrity | M | H | P0 | separate roles, restricted grants/ownership | privilege negative tests | valid app DML | DDL, audit update/delete, test→dev denied | models/migrations | S10,S11,S19 | migration credential compromise | G2 |
| T32 | T | Archived history overwritten after rule change | historical evidence | M | H | P0 | immutable snapshots, supersede metadata, trigger | history assertions | new draft and snapshot | published allocation mutation denied | models/services | S18 | owner privileges | G2,G5,G6 |

## Verification and residual risk

G2 verifies grants, composite keys and transaction rollback; G3 independent schedule integrity and bounded execution; G4 JWT/RBAC and demo membership; G5 every protected API route, XSS/CSV, edits/publication; G6 leave/publication races and history; G7 integrated audits/performance; G8 authorized deployment smoke. Risks remain from compromised providers, dependencies, operator access, in-memory limits and unknown hosting behavior. Track failures by threat ID; P0 failures block release. No external probes until authorized.
