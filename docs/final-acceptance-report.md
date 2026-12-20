# Final production acceptance report

**Verdict: NOT READY.** The release is reachable and fresh automated local results are strong. Exact-origin production CSP failed, and mandatory authenticated production and hosted mutation acceptance remain open. Do not submit an unconditional acceptance claim.

## Scope and version

- Repository: https://github.com/Rais-Coder/rosterdesk (private at last authorized repository verification; intended reviewer access remains unverified).
- GitHub visibility and remote main were rechecked during this audit. Last verified remote release commit: `507430e341dd49283f48cbe85017256f9b1999ab`. Hosting dashboard build commit identities have not been independently checked.
- Canonical frontend: https://rosterdesk-demo.vercel.app. Backend: https://rosterdesk-api.onrender.com. Both returned HTTP 200.
- Production role setup, migration upgrade and reviewer provisioning were completed before this audit according to the operator. This audit repeated only guarded read-only production checks, with actual successful runtime and migration drift results. No production role, reviewer workspace, migration, commit, push or deployment was modified.
- Original assessment requirements are preserved in [the 85-row final test matrix](final-test-matrix.md). The repository contains the original assessment PDF; direct PDF extraction was unavailable. The existing page-level requirements traceability is the assessment source for this audit.

## Initial audit check totals (before authenticated QA follow-up)

| Scope | PASS | FAIL | SKIP | BLOCKED |
|---|---:|---:|---:|---:|
| Local tests, tool checks and benchmarks | 364 | 0 | 1 | 2 |
| Production HTTP, guarded DB checks, public and candidate-CSP browser | 27 | 1 | 0 | 4 |
| Total | 391 | 1 | 1 | 6 |

392 distinct executed checks, plus seven skipped or blocked checks. Repeated infrastructure requests and aggregate pytest command results are counted once. Additional manual release evidence (hosting dashboard, warnings, reviewer access, review period) is described separately, not counted as executed tests.

## Fresh local results

| Check | Result | Duration |
|---|---|---:|
| Credential-free Python tests | 315 PASS | 11.512 s |
| Dedicated test database integration | 32 PASS | 27.162 s |
| Additional dedicated test role identity checks | 2 PASS, 2 development cases deliberately deselected | 0.92 s pytest time |
| Frontend typecheck | PASS | 3.242 s |
| Frontend lint | PASS | 2.009 s |
| Frontend production build | PASS | 2.915 s |
| Ruff | PASS | 0.17 s |
| Bandit (backend application) | PASS | 0.647 s |
| Bandit supplemental acceptance runner scan | BLOCKED, scan timed out | ? |
| Exact CSP candidate local config validation | PASS | ? |
| Git whitespace | PASS | 0.035 s |
| Python Windows lock audit | PASS, exit 0 | 32.954 s |
| Python Linux lock audit | PASS, exit 0 | 1.168 s |
| npm audit (all severities) | PASS, zero vulnerabilities (original run plus stricter follow-up) | 2.662 s |
| Targeted tracked/index/reachable history secret patterns | PASS, zero matching scans | 1.396 s |
| Existing frontend automated suite | SKIP, no test script | — |
| Gitleaks | BLOCKED, unavailable | — |

349 Python test cases passed. Ten additional initial local tool checks passed, plus four fresh benchmark checks and the candidate CSP configuration check. The supplemental Bandit scan including newly created acceptance scripts stalled and was stopped; backend application Bandit passed. No Python failures. The earlier standalone runner output counted 347 individual pytest cases and two successful pytest commands separately. Do not sum those aggregate commands as additional test cases. The separate two testing-only identity checks bring the distinct Python case total to 349.

The targeted secret scan checks known sensitive-key and JWT patterns, non-ignored working-tree files and staging, and all reachable revisions. Earlier release review also examined database URL matches, which were synthetic test fixtures. It does not provide generic entropy scanning, comprehensive credential detectors, or ignored local-file inspection. No real environment files or secrets were printed. The audit intentionally did not access development database tests or unrelated projects.

## Production observations

| Check | Result |
|---|---|
| Canonical frontend public HTTPS | PASS, HTTP 200, no Vercel account sign-in required |
| Backend health | PASS, HTTP 200, expected JSON |
| Frontend security headers present | PASS |
| Backend security headers present | PASS |
| Public entry bundle secret patterns | PASS, HTTP 200, no matching patterns |
| Exact frontend-origin CORS | PASS, HTTP 200 |
| Unapproved origin CORS | PASS, HTTP 400 without allowed origin |
| Missing/invalid JWT | PASS, HTTP 401 for each |
| Restricted runtime guard and verified TLS configuration | PASS, 3.29 s |
| Production migration drift and revision guard | PASS, 6.74 s |
| Exact provider-origin CSP | FAIL, wildcard provider allowlist |
| Actual hosted runtime environment and memory | BLOCKED, Render dashboard access required |
| Expiry, authenticated roles, hosted functional operations | BLOCKED, private accounts and QA run required |
| Five Vercel build warnings | BLOCKED, dashboard build log unavailable |
| Reviewer GitHub access and reviewer expiry vs assessment window | BLOCKED, reviewer identity and dashboard confirmation required |

Initial first health response 2.504 s, warm response 0.559 s. A later request measured 0.57 s followed by 0.15 s. Cold-start status was not observed directly, so the first timings cannot be attributed to a true cold start. Frontend initial HTTPS response 3.835 s; subsequent production probe 0.43 s. These are client-observed wall times, not server-only measurements.

## Browser evidence

Playwright 1.66.1 installed using a SHA-256-pinned Windows wheel lock; pip check passed. Installed Chrome opened the production login page in clean contexts at 1440×900, 768×1024 and 390×844. All 12 assertions passed (load, horizontal viewport, keyboard focus, no uncaught JavaScript/request failure in each viewport). Page load to enabled sign-in measured 1.15 s, 0.87 s and 1.01 s respectively. Public login screenshots are saved locally in the ignored `.dist/final-acceptance-browser/` directory, named `public-login-1440.png`, `public-login-768.png` and `public-login-390.png`. They contain no credentials. Authenticated navigation, five roster views, filters, export, sign-out and persisted editing remain pending on the hosted application.

## Fresh local scheduling benchmarks

| Fixture | Employees | Solver | Elapsed | Validation | Peak working set | Publishable |
|---|---:|---|---:|---:|---:|---|
| Intended feasible | 32 | OPTIMAL | 2.172 s | 0.141 s | 134.91 MiB | Yes |
| Intended feasible | 64 | OPTIMAL | 5.500 s | 0.344 s | 161.60 MiB | Yes |
| Intended feasible | 100 | OPTIMAL | 9.969 s | 0.453 s | 184.85 MiB | Yes |
| Intentionally incomplete | 32 | OPTIMAL | 1.218 s | 0.078 s | 135.34 MiB | No |

All four were independently hard-valid. Feasible cases achieved zero headcount/capacity shortage; the incomplete case had 163 headcount shortage units and 7,530 capacity shortage points. Local Windows working set is not hosted Linux memory. The 100-employee solve approached the ten-second budget. Hosted generation, export, edit, dashboard and revalidation latency remain unmeasured.

## Findings and next actions

1. **Medium — exact CSP origin check failed.** Reproduce with `-Mode production-readonly -Category infra`. The Vercel policy currently allows HTTPS connections to any `*.supabase.co` and `*.onrender.com` origin. Replace these two entries with `https://byuqoavvvkbyoeuwzrnn.supabase.co https://rosterdesk-api.onrender.com`, preserving other directives. The operator approved the local configuration change, which has now been applied to frontend/vercel.json. JSON/policy validation and the repeated production build passed. In a clean Chrome context applying the candidate policy to the public response, the sign-in form loaded, and both Render health and Supabase JWKS requests returned HTTP 200. The actual Vercel deployment still serves the previous CSP; deployment and authenticated verification require separate authorization.
2. **Acceptance blocker — real credential-dependent workflows.** New dedicated QA Auth accounts are required. Never use the reviewer workspace in full mode. Local tests demonstrate scheduling and authorization behavior, but hosted execution remains unverified.
3. **Acceptance blocker — deployment evidence.** Inspect Render environment variable names without displaying values, instance plan, memory graphs and build commit. Record the five Vercel build warning messages after redacting sensitive values. Confirm Hobby/Free eligibility and GitHub reviewer access.
4. **Coverage limitation — generic secret scan and frontend automated suite.** A dedicated scanner is unavailable and no existing frontend test script exists. New browser checks cover public login and provide an authenticated walkthrough; browser operation-specific mutation coverage still needs manual completion.

## Reproduce and continue privately

From `D:\RosterDesk`, run the master runner. Local integration uses only the guarded dedicated testing target. All generated routine evidence is ignored under `.dist/`; for credential-dependent runs use an outside-repository report directory. No credentials or tokens are printed.

```powershell
.\scripts\run_final_acceptance.ps1 -Mode local -LocalIntegration -NetworkAudits
.\scripts\run_final_acceptance.ps1 -Mode production-readonly -PrivateDbCheck
.\scripts\run_final_acceptance.ps1 -Mode production-readonly -Category auth,browser -Credentials -ReportDir D:\RosterDesk-Private\acceptance-auth
```

In Supabase Auth Users, create **three new fictional QA accounts** with distinct private credentials, public signup remaining disabled. These subjects must have no existing application memberships. The full mode obtains their subjects from actual successful Supabase login, checks the production project and membership absence, creates two isolated fixtures in one transaction with a two-hour expiry, links only the QA lead and employee, runs hosted checks, and retires the created workspaces in a `finally` block (inactive/expired, with audit history retained). It never deletes existing reviewer resources. Separate Auth accounts are created by the operator, so remove or disable those QA accounts individually in the dashboard after the run. QA retirement is not a physical purge of immutable records.

```powershell
.\scripts\run_final_acceptance.ps1 -Mode full -Category functional,browser -Credentials -ConfirmProductionMutations -ReportDir D:\RosterDesk-Private\acceptance-qa
```

The runner rejects full mode without explicit confirmation (observed exit 2). The authenticated QA workflow is implemented but has not executed against production because private account entry is pending. Any hosted assertion failure must keep the release verdict NOT READY. Password prompts require a private interactive terminal. No credentials are requested in chat.

## Files

- `scripts/run_final_acceptance.ps1`, `scripts/production_acceptance.py`, `scripts/production_qa.py`, `scripts/verify_production_acceptance.py`, `scripts/browser_acceptance.py`, `scripts/requirements.acceptance-windows.lock`.
- `docs/final-acceptance-report.md`, `docs/final-test-matrix.md`, README, reviewer guide, submission draft, exact-origin Vercel configuration and generated-report ignore rule.
- Evidence under `.dist/` is local and ignored. The production frontend example configuration was already modified before this audit and is preserved.

The audit does not claim security certification or a complete hosted acceptance pass.


## Authenticated QA follow-up

The operator-run private report was inspected using only test names, statuses and durations. This follow-up supersedes the earlier Gitleaks unavailable status, while retaining historical initial audit counts above. It records **7 PASS, 1 FAIL**: runtime preflight, each of the three distinct login attempts, and three local-scope logout calls passed. The QA sequence failed before the committed-fixture success record. No downstream hosted functional or browser requirement is marked passed from this run.

The original catch-all discarded the stage and exception, so the exact originating error cannot be reconstructed from that report. A guarded read-only production inspection passed migration identity and revision, runtime protected grants, migration owner access to all 24 application tables, and a database/operator clock difference of 0.78 seconds. Aggregate counts were two active demo workspaces, zero matching two-hour demo workspaces, zero associated memberships and zero QA retirement audit events. A local rollback-only reproduction using fresh fictional subjects passed both fixture inserts and both role links. The active demo cap is not currently exhausted. Account-specific membership state requires the three actual QA subject UUIDs entered privately; aggregate counts alone cannot establish their identity or historical membership.

New diagnostics identify the precise stage, exception class, narrowly allowlisted guard reason, and SQLSTATE/validated catalog identifiers where applicable. They never print raw exception text, SQL statements, parameters, URLs, tokens or response bodies. Failed provisioning also opens a separate read-only transaction to count deterministic fixture workspaces and memberships; uncertainty at commit is reported instead of deleting existing rows. Existing account membership rejection remains fail-closed.

Regression results: six release-preparation tests passed, including a new diagnostic redaction case. One new dedicated testing database bootstrap regression passed (seven unrelated integration cases deselected); it inserts both fixtures, links both scoped memberships, rejects reusing occupied accounts and verifies rollback removes all created records. Ruff and Git whitespace checks passed.

Dedicated secret scanner blocker resolved: official Gitleaks v8.28.0 Windows archive SHA-256 verified against the official release checksum. Reachable all-ref history and staged scans exited 0, with zero findings. The non-ignored working-tree scan exited 1 with one generic-api-key finding in frontend/.env.example line 4. The exact line is the explicitly public Supabase publishable-key setting, confirmed without revealing its value; no production secret was detected. The master runner records this reviewed public-key finding explicitly and fails on other findings. Ignored real environment files were excluded. Existing frontend example changes remain uncommitted.

Private read-only account check (enter the three existing QA Auth UUIDs in the hidden prompts):

```powershell
.\.venv\Scripts\python.exe -m scripts.inspect_production_qa
```

The subsequent reviewer collision investigation below supersedes the initial reuse instruction. Select QA-only subjects and require the updated shared isolation guard to pass. After explicit production mutation approval, rerun the full acceptance command above using those same accounts. A clean report is still required before READY; the production exact-origin CSP remains undeployed and hosting dashboard evidence remains pending.


## Reviewer collision root cause and resolution

The private inspector subsequently returned existing membership counts manager=2, lead=1 and employee=1, plus both legacy deterministic workspace IDs present (four memberships in intended-feasible and two in intentionally-incomplete). The prior QA runner received the original reviewer subjects. The production read-only audit independently matched both workspaces to the original 168-hour reviewer provisioning:

| Production workspace | Active / unexpired | TTL | Total memberships | Active manager / lead / employee | Reviewer provisioning / role links / QA retire events |
|---|---|---:|---:|---|---|
| Intended-feasible | Yes / Yes | 168 h | 4 | 1 / 1 / 1 | 1 / 2 / 0 |
| Intentionally-incomplete | Yes / Yes | 168 h | 2 | 1 / 0 / 0 | 1 / 0 / 0 |

**Verified root cause:** the existing-account membership guard correctly rejected the original reviewer identities. The matching workspace IDs were a consequence of the old runner using the same deterministic namespace as reviewer provisioning. The failed run created no separate QA workspace; no cleanup of original reviewer resources is indicated or authorized. This supersedes the earlier unresolved root-cause note.

Local fixes: QA provisioning now uses a unique run-specific identity namespace and QA-specific name, with explicit QA provenance audit events. Reviewer fixture default IDs and behavior remain unchanged. Identity/name collision is rejected before insertion. The membership guard rejects any existing reviewer, unknown or active/partially retired workspace membership. Existing QA subjects can be reused only after every historical membership belongs to a verified inactive/expired QA workspace with matching provision/retirement run markers and no reviewer provisioning event. Retirement verifies the current run and manager, atomically disables/expires only its own QA workspaces, records immutable audit evidence, and is idempotent for previously retired matching QA workspaces. Partial failure rolls back; ambiguous commit state is inspected read-only, never automatically removed. Original reviewer resources are preserved.

Regression: 16 release-preparation and seed integration tests passed in 14.30 s (one upstream Starlette TestClient deprecation warning). The latest idempotent-retirement test rerun passed (1 passed, eight deselected, 1.21 s). Coverage includes independent namespace, reviewer guard, ID/name collision, injected failure after first fixture, rollback, rejection of wrong run and reviewer cleanup, atomic retirement, repeated retirement, retirement-gated reuse, and preservation of the original reviewer fixture. Ruff, format and whitespace passed. Gitleaks repeated: history and staging zero findings, working tree one reviewed public publishable-key finding, no detected production secret. No production writes occurred.

Safest next action: in the existing Supabase project locate three distinct Auth accounts that are genuinely QA-only. Create only missing QA accounts using private dashboard operation after explicit authorization; do not use the current reviewer subjects. Run `scripts.inspect_production_qa` with those three private user UUIDs. It must pass the shared account isolation guard before a separately authorized full QA run. Do not retire or delete the two existing 168-hour workspaces or memberships. Production acceptance remains NOT READY until hosted workflows and exact CSP deployment are verified.

## Authenticated production acceptance and browser repair

Latest actual private production report: **76 PASS, 1 FAIL, 16 BLOCKED, 0 SKIP** (93 results). Both separately provisioned QA workspaces were subsequently verified read-only as inactive and expired with matching QA provision/retire audit events. The feasible QA workspace retained one published December roster; the incomplete QA workspace retained two draft December rosters. The two original reviewer workspaces remain active and unexpired (minimum 166.0 hours remaining at this check), with their original reviewer-provisioning events. Retirement preserves historical audit records by design. No production data was modified during this follow-up.

### Root causes and local verification

1. **15 browser view checks blocked.** The previous runner treated the appearance of the navigation sidebar as proof that asynchronous workspace/catalog/roster requests had completed, and immediately queried tab counts. Actual hosted API responses and the read-only database inspection establish that persisted December roster revisions did exist. The runner had not selected a known workspace or revision and did not wait for .roster-grid. A regression also exposed wrapped-label selector ambiguity. The corrected runner explicitly selects the API-proven QA workspace UUID, month and exact persisted revision from the UI, waits for the loaded grid, verifies day and resource row counts and actual employee/pod filtering, and records a failure when expected data does not render. No arbitrary production sleep was introduced.
2. **Ops Manager cleanup logout failed.** The installed Supabase SDK confirms the original frontend's parameterless signOut defaults to global scope. Each browser session for the manager could revoke the separate API manager refresh session. The previous report did not capture the final HTTP status or Supabase error code, so the exact server response cannot be reconstructed. The local frontend now requests local scope and exposes sign-out errors. Browser tests check the logout response and signed-out state after reload. API cleanup records the HTTP status and proves the session cannot refresh with an explicit revoked-session error code; unrelated errors fail. If refresh unexpectedly succeeds, it retires the rotated session and records failure. Short-lived access JWTs may remain cryptographically valid until expiry; session revocation is verified as refresh denial, and retired workspace access is independently denied.
3. **Browser CRUD and performance.** A real built frontend test with Chrome, synthetic test login and the existing actual FastAPI/PostgreSQL rollback-only QA fixture initially reproduced HTTP 429 during CRUD. Each action refreshed all 14 resource catalogs. The local frontend now fetches only the resource changed by that mutation; roster changes refresh roster queries, and read-only export/revalidation no longer refetch unchanged catalogs. No rate limit, authorization or validation was changed. The complete local browser workflow passed and made **109 actual API requests**, below the unchanged 120-per-minute subject limit. This was measured locally and is not a hosted throughput claim.

The verified local real-browser regression exercised 15 roster navigation/data/layout assertions across 1440, 768 and 390 widths, and 24 browser mutation checks including actual draft edit; create/read pod, employee, brand, process, brand process, employee skill, availability, assignment, coverage rule, weekly off, holiday and leave; updates, soft archive of assignment/coverage, invalid capacity rejection (HTTP 422 and safe alert), and leave approval. The actual local app signed out with local scope and returned to login after reload. All data was in a dedicated local test transaction and rolled back. The browser fixture test uses a synthetic login bridge only; actual authorization policies and data operations use the real local API and PostgreSQL. Hosted CRUD and the five rendered roster views are **pending retest**, not marked as hosted passes.

### Measured performance

| Previous hosted operation | End-to-end wall time |
|---|---:|
| First employee request | 24.391 s |
| Warm pod-lead / employee catalogs | 1.285 / 0.750 s |
| Feasible / incomplete generation | 14.433 / 14.111 s |
| Regeneration after leave | 19.183 s |
| Independent validation (feasible) | 5.008 s |
| Manual allocation edit | 5.010 s |
| Feasible publishing | 4.854 s |
| Feasible CSV export | 1.449 s |

Additional production health requests returned HTTP 200 in 1.243, 0.375 and 0.350 seconds. Neither first-request timing is a confirmed Render cold start. The local operator-to-Supabase SELECT 1 round trips measured 0.081, 0.081 and 0.080 s. They do not measure Render-to-Supabase latency.

Instrumented dedicated local fixture: snapshot load 18 SQLAlchemy cursor executions (0.007 s driver time, 0.017 s wall); solver OPTIMAL (1.078 s total, 1.000 s optimization/model preparation, 0.078 s validation); draft persistence 25 cursor executions (0.477 s driver time, 0.661 s wall). Cursor executions are not necessarily individual wire round trips. Separate fresh earlier 32-employee benchmark measured 2.172 s. Sequential snapshot/persistence operations and remote latency can contribute to hosted overhead; the actual hosted solver elapsed values were not retained by the previous runner. The corrected runner records existing solver elapsed separately from HTTP latency, and the local API now exposes the existing optimizer and validator phase durations for deadline evidence. The configured optimization budget remains 10 seconds, with one worker, unchanged pool/preflight settings and independent validation. No speculative database query rewrite was made. Actual hosted phase timing requires deployment and rerun. Render free-tier peak memory and confirmed cold-start timing remain dashboard-dependent.

### Fresh regression and release checks

- 20 release-preparation/logout and optimizer tests passed in 9.31 seconds. The browser harness regression plus prior release-preparation test run passed 15 tests in 2.36 seconds. Real built frontend/local API integration test passed in 50.03 seconds (15 view assertions, 24 mutation checks, 109 requests; one pre-existing upstream Starlette TestClient warning). The real-browser test's intermediate failures identified the wrapped label, test-harness content-type forwarding and repeated all-catalog refetch issues; the final regression passed without relaxing assertions or rate limits.
- Frontend typecheck, lint, production build and local exact CSP assertion all passed. No existing npm test script; specific browser regressions now run through pytest. The repeated public production browser/candidate CSP run had 15 PASS, 1 BLOCKED (private authenticated browser). Candidate CSP login loaded and both approved endpoints returned 200; live CSP remains the old wildcard policy.
- Gitleaks 8.28.0 redacted scan repeated: zero history/staging findings; one reviewed public publishable key in frontend/.env.example, no detected production secret. Ruff, formatting and git whitespace passed.
- GitHub remains private, main remains 507430e341dd49283f48cbe85017256f9b1999ab. Reviewer access acceptance is not independently verified. Both 168-hour reviewer windows are active as above; exact assessment review period must be confirmed.
- Five Vercel build warnings were not available via installed tooling. Dashboard warning text, memory graph and confirmed idle/suspend status have been requested. Do not assume warning contents or memory/cold-start performance.

### Next release action

Review the local code and obtain explicit release commit/push/deployment approval. The hosted browser mutation flow needs the targeted-refresh and local-session logout fixes deployed; the candidate CSP and backend solver phase telemetry likewise need deployment before their hosted verification. Keep Vercel Hobby/Render Free only. Reuse the existing three QA-only accounts after running the read-only inspector: `python -m scripts.inspect_production_qa` (using the project venv). Retired, provenance-verified QA workspaces are accepted by the guard; reviewer subjects remain forbidden.

After explicit additional production mutation approval, run only in the private terminal:

```powershell
Set-Location D:\RosterDesk
.\.venv\Scripts\python.exe -m scripts.inspect_production_qa
.\scripts\run_final_acceptance.ps1 -Mode full -Category functional,browser -Credentials -ConfirmProductionMutations -ReportDir D:\RosterDesk-Private\acceptance-qa
```

Report the new sanitized result. **NOT READY** until hosted retest, exact deployed CSP, reviewer repository access and remaining dashboard evidence are resolved. No production mutation, push, commit or deployment took place in this follow-up.


### Dashboard evidence and Vercel warning review

The operator verified Render Free for `rosterdesk-api`, configured memory limit 512 MB, bandwidth usage 8 MB, with release commit 507430e live at 17:28 IST on 19 December 2026. Render explicitly gates application memory and CPU metrics behind paid compute. Actual peak memory and CPU therefore remain unavailable, and no paid upgrade is authorized. A preceding idle or suspended period was not confirmed for the 24.39-second employee request, so it is not a verified cold-start measurement.

| Warning | Evidence and disposition |
|---|---|
| npm unknown env config `cache-dir`, first occurrence | Confirmed in Vercel log. No tracked npmrc or repository cache-dir configuration found. Check Vercel project environment variable names or provider settings for an obsolete `NPM_CONFIG_CACHE_DIR`; if user-defined, replace with the supported npm cache configuration only after authorization. No values required. |
| npm unknown env config `cache-dir`, second occurrence | Confirmed. Removed the redundant nested npm invocation in `build:production`, preserving the same validation, type compilation and Vite build. Provider-side injection could still warn at install or outer build invocation. |
| Vite chunks above 500 kB | Confirmed at 596.69 kB minified / 169.74 kB gzip. Using the installed Rolldown codeSplitting.groups API, the local build now separates Supabase auth, React runtime, UI libraries and the application chunk. Largest local JS chunk 219.57 kB, no threshold warning. The SPA has no separate route modules; extracting interdependent workspaces for route-level lazy loading would require a larger refactor. This keeps the existing UI and bundles dependencies into independently cached files; total JS is not claimed smaller. |
| Node engine range warning | Reported earlier, exact text unavailable. The actual package previously allowed any Node >=22.12.0. Pin the compatible major with `>=22.12.0 <23` in package and lock metadata; local Node 22.20.0/npm 10.9.3 passed. Vercel warning resolution requires deployed build evidence. |
| ESLint 9.39.5 deprecation | Earlier warning text unavailable, but the lock independently contains the official deprecated metadata for ESLint 9.39.5. ESLint is a development-only tool, fresh lint and npm audit passed with zero vulnerabilities, and no unnecessary major dependency update was introduced before submission. A supported upgrade requires a separate dependency compatibility review. |

Operator's actual Vercel production build: 165 modules, HTML 0.36 kB (gzip 0.27), CSS 15.70 kB (gzip 4.56), JS 596.69 kB (gzip 169.74), Vite build 393 ms, overall 9 s, deployment successful. Local candidate build after pin/split: HTML 0.69 kB (gzip 0.36), CSS 15.70 kB (gzip 4.56), JS chunks 0.59, 31.07, 127.66, 217.84 and 219.57 kB, gzip 0.35, 9.01, 37.18, 67.89 and 56.94 kB; Vite build 215 ms. Typecheck, lint and build passed without the chunk warning. No package dependency versions changed. Actual hosted warning resolution remains tied to the next approved deployment.

GitHub reviewer access is confirmed by the operator as not yet granted or unknown. The private repository remains a submission access blocker. The user must identify the intended GitHub reviewers and grant or authorize read-only collaborator access, then verify accepted access. Do not change repository visibility without explicit authorization.

The split-bundle browser integration was rerun successfully: 15 view/layout and 24 mutation assertions, 109 actual local API requests, 1 passed in 40.34 s with the upstream TestClient deprecation warning. The operator authorized the release commit, private main-branch push and resulting automatic Vercel deployment. Render redeployment and a subsequent production QA mutation run require separate authorization. Deployment evidence will be checked after the push.


## Authorized release and Vercel deployment verification

Release commit `8dccbb08b5b2f8730d56c7819d5c9ef84c6803b3` was pushed to the existing private `main`; remote SHA verified. The operator explicitly authorized the resulting Vercel production deployment. GitHub combined commit status was success (Supabase Preview check also completed successfully). The canonical Vercel frontend returned HTTP 200, exact CSP `connect-src` matched the approved Supabase project and Render service, and all six deployed JavaScript/CSS asset names and SHA-256 content hashes matched the verified local release build. This establishes that the public site is serving the tested release artifact. The provider dashboard build commit/log should also be checked by the operator; this environment has no Vercel dashboard credential access. No hosting environment variables were edited. All five deployed JS chunks had zero targeted unsafe credential-pattern matches, expected production endpoints and the expected public publishable-key prefix present; all asset bytes matched the build with the known public configuration.

Post-deployment read-only master runner: **26 PASS, 0 FAIL, 3 BLOCKED, 0 SKIP**. Public HTTPS, exact CSP, security headers, bundle checks, CORS, JWT rejection, all three public login viewports and candidate CSP endpoint requests passed. The three blocked rows concern the optional guarded private database invocation in this particular run, unavailable hosted memory/environment dashboard details, and private authenticated browser entry. A separate post-deployment guarded read-only DB check passed: 2/2 reviewer workspaces active and unexpired, zero retired reviewer workspaces, 2/2 QA workspaces retired/expired with retirement events. No production database or reviewer data was changed by the release action. The previously recorded authenticated 76/1/16 results remain historical until another explicitly approved run.

Render was not redeployed in this release action. The prior dashboard verified commit 507430e live. Redeploy latest reviewed commit 8dccbb0 through Render Dashboard > rosterdesk-api > Manual Deploy > Deploy latest commit, after authorization. Keep existing Free plan, build/start commands, restricted runtime DATABASE_URL, CA secret file and exact CORS unchanged. Check dashboard commit hash, green startup and `/health` HTTP 200 before starting the QA inspector and authenticated rerun. This backend update exposes solver phase durations so the actual 10-second optimization budget can be evaluated separately from HTTP overhead.

This section was appended locally after the release commit to record evidence that only became available after deployment; it has not been pushed again. Current verdict remains NOT READY pending Render rollout, authorized hosted QA retest and reviewer repository access.


## Final targeted repairs after authenticated 124/129 run

Latest private production report, inspected using only sanitized test names, statuses, seconds and recorded details: **124 PASS, 5 FAIL, 0 BLOCKED, 0 SKIP**. The previously blocked 15 roster-view assertions across 1440/768/390px all passed, as did the 24 hosted browser mutation checks, three browser local-scope logout checks, both QA fixture solves and independent validations, authorization and safe input probes, leave approval/regeneration, valid and invalid publication, CSV export and retirement. The five failures are precisely two optimization deadline checks and three API session refresh-revocation assertions. These remain actual hosted failures until an authorized retest proves resolution; local results do not replace them.

### Deadline root cause and repair

| Hosted workflow | End-to-end HTTP | Optimization/model preparation | Independent validation | 10s optimization check |
|---|---:|---:|---:|---|
| Intended-feasible | 17.629 s | 10.038 s | 0.905 s | FAIL |
| Intentionally-incomplete | 19.654 s | 9.967 s | 1.393 s | PASS |
| Regeneration after leave | 23.257 s | 10.113 s | 1.111 s | FAIL |

The former CP-SAT loop measured the time remaining before objective mutation and solver initialization. It then gave native search the entire previously calculated remainder, leaving zero allowance for termination, extraction, objective freezing or hint updates. It also rebuilt hints even after the last objective. The recorded 0.038/0.113-second overruns were real measured work. The repair uses one monotonic start for the complete optimization call, a shared native-search cutoff with a reserve of min(0.5 seconds, 5% of the configured budget), computes the remaining search time after per-stage setup, checks time during previously unchecked construction/hint loops, extracts each variable once, and avoids unnecessary final-stage hints. The configured budget and acceptance check remain exactly 10 seconds. Complete feasible incumbents remain available for independent validation when later objectives are unproven. No objective, hard constraint, validator or persistence guard was removed.

The reserve is conservative relative to the observed 0.113-second overrun and leaves 9.5 seconds for model preparation/search while accounting for tail work in the actual reported duration. CP-SAT termination, Python extraction and OS scheduling are cooperative/non-preemptible within the current in-process model, so a strict wall-clock guarantee under arbitrary load cannot be promised. Deterministic regression injects setup delay and an artificial native overrun and proves both incumbent preservation and truthful reporting of 10.12 seconds. It does not mask real overruns. Validation time remains separately and honestly measured after optimization.

### Logout root cause and repair

All three prior API cleanup rows had logout HTTP 204 followed by refresh HTTP 400 with explicit proof false. The report did not retain the provider error code and therefore cannot establish the exact historic revoked-token response. Actual production read-only negative probes with invented invalid refresh values verified the legacy response shape: numeric `code: 400`, string `error_code: validation_failed`, message field `msg`; the API-version header `X-Supabase-Api-Version: 2024-01-01` returned string `code: validation_failed`, message field `message`. The earlier parser selected the truthy numeric `code` before the actual string `error_code`, so it could never recognize the normal legacy typed revocation reason. Those invented invalid values were deliberately not revocation evidence.

The corrected verifier requests the modern API version, parses only string typed codes from modern and legacy layouts, rejects contradictory/unknown codes, and never prints raw response bodies or credentials. It successfully refreshes the current QA session before logout, uses the returned access/refresh pair for scoped logout and its post-logout probe, and requires acknowledged HTTP 200/204 plus an explicit `refresh_token_not_found` or `session_not_found` rejection. An invalid input, already-used token, unrelated error, unsuccessful pre-refresh, non-acknowledged logout or successful post-logout refresh is a failure; an unexpected successful refresh receives scoped cleanup. The report includes only safe code classifications, statuses and a rotation boolean. Supabase documents refresh token rotation and local logout revoking the session's refresh tokens while previously issued access JWTs remain valid until expiry. See [Supabase sessions](https://supabase.com/docs/guides/auth/sessions), [sign out](https://supabase.com/docs/guides/auth/signout) and [Auth error codes](https://supabase.com/docs/guides/auth/debugging/error-codes). Browser signed-out state already passed for all three widths. The repaired proof must now run with the actual QA-only sessions; historic error code is not reconstructed or fabricated.

### Targeted and full local verification

Targeted release-preparation, scheduling-constraints and optimizer run passed 44 tests in 4.28 s before the full suite. Full master local run returned **391 PASS, 0 FAIL, 1 SKIP, 0 BLOCKED**. Individual Python cases: 335 credential-free and 37 dedicated PostgreSQL integration (372 total). The master counts include tool commands, two aggregate pytest commands and benchmark checks. The sole SKIP is the nonexistent npm test script; the actual built frontend Chrome regression is included in the Python integration suite and passed. Frontend lint/typecheck/build, exact candidate CSP, Ruff, application Bandit, Git whitespace, Windows/Linux dependency audits, npm audit and dedicated redacted Gitleaks passed. An additional malformed successful-refresh regression was added after the full run; the latest release-preparation targeted rerun passed 23 tests. No local test data survived the rollback-only integration cases.

Repeated actual local optimization durations, three trials each:

| Fixture | Employees | Optimization seconds | Independently valid |
|---|---:|---|---|
| Intended-feasible | 32 | 1.187, 0.984, 0.969 | 3/3 |
| Intentionally-incomplete | 32 | 1.000, 1.093, 1.000 | 3/3 |
| Regeneration after approved absence, with baseline | 32 | 1.328, 1.219, 1.219 | 3/3 |
| Intended-feasible | 100 | 6.187, 6.172 (two trials) | 2/2 |
| 100-employee tighter 5-second stress test | 100 | 4.782000, 4.734000, 4.750000 | 3/3; first four objectives proven, valid incumbent retained |

The 5-second stress tests separately asserted unrounded measured optimization <=5. All three returned UNKNOWN with hard-valid incumbents after the first four proven objective stages, rather than claiming final optimality. Full master 32/64/100 feasible and 32 incomplete benchmark checks also passed. These are local measurements, not guarantees of Render CPU performance.

### Production and release evidence

Read-only guarded production recheck passed runtime/migration identity. Both 168-hour reviewer workspaces remain active and unexpired, with minimum 165.4 hours remaining at check time and zero unexpected QA retirement events. Four historical QA workspaces are inactive/expired, all four have matching QA provision/retirement run markers. Exactly three distinct QA role/subject pairs satisfy the existing isolation guard for safe account reuse. No production writes or new accounts were made during this follow-up.

Actual latest warm employee scope 2.477/0.748/0.707 s for manager/lead/employee; independent validation 6.132/5.602 s; manual allocation edit 7.326 s; feasible publication 6.540 s; incomplete publish rejected 409 in 4.330 s; CSV 1.802/3.036 s. Hosted memory and confirmed cold-start timing remain unavailable (Render Free dashboard gates application metrics behind a paid plan; no paid upgrade authorized). See the preceding Vercel warning review for the two cache warnings, chunk split, Node 22 pin and reviewed ESLint development-only deprecation. GitHub remote main remains `8dccbb08b5b2f8730d56c7819d5c9ef84c6803b3` and private. Render's redeployment to that commit was confirmed by the operator, and the actual hosted report exposed the new phase fields. Public frontend HTTP 200 and backend health HTTP 200 passed; exact live CSP and all six local/live frontend asset content hashes matched. Reviewer GitHub access remains unconfirmed; the review window must be respected.

### Targeted and complete hosted rerun (after separate release and production mutation authorization)

Commit/push reviewed repairs to private main only when explicitly authorized, including any Vercel auto deployment. Redeploy Render latest approved commit using the existing Free plan and unchanged environment/CA; verify commit and health. Use the existing QA-only accounts after the read-only inspector passes. The functional-only category targets the deadline and logout failures plus prerequisite provisioning, scoped auth, both solves/validation, leave regeneration and retirement; it deliberately omits the browser category and identifies the selected category in its report. After that passes, execute the complete functional/browser run with a separately scoped QA pair and independently verify retirement. No duplicate Auth accounts are required. Keep the existing reviewer workspaces untouched.

```powershell
Set-Location D:\RosterDesk
.\.venv\Scripts\python.exe -m scripts.inspect_production_qa
.\scripts\run_final_acceptance.ps1 -Mode full -Category functional -Credentials -ConfirmProductionMutations -ReportDir D:\RosterDesk-Private\acceptance-qa-targeted
.\scripts\run_final_acceptance.ps1 -Mode full -Category functional,browser -Credentials -ConfirmProductionMutations -ReportDir D:\RosterDesk-Private\acceptance-qa-final
```

Verdict: **NOT READY** until the five repaired hosted checks pass on the reviewed release, the 124 previously passing checks are preserved in the complete rerun, and reviewer repository accessibility is established. No commit, push, deployment or production mutation was executed during this targeted repair pending explicit authorization.


## Final release handover ? 20 December 2026

**READY WITH LIMITATIONS for submission.** The complete authenticated hosted suite on the operator-confirmed release `d8629aef69384862112ddb5f3b92f5f69a5b7c01` passed **129/129 assertions (129 PASS, 0 FAIL, 0 BLOCKED, 0 SKIP)**. The actual private JSON report was inspected, and its 129 result rows all have PASS status. All previously failing deadline and logout checks are resolved. No additional development, full test rerun or production mutation followed this successful result.

| Final hosted workflow | HTTP end-to-end | Optimization/model preparation | Independent validation | Budget |
|---|---:|---:|---:|---|
| Intended-feasible | 14.248 s | 6.814 s | 0.993 s | PASS |
| Intentionally-incomplete | 14.049 s | 6.514 s | 1.308 s | PASS |
| Regeneration | 20.805 s | 9.507 s | 0.899 s | PASS |

Manager, pod lead and employee sessions each successfully refreshed before logout, rotated tokens, acknowledged local logout HTTP 204 and rejected the new refresh token with HTTP 400 and the documented refresh_token_not_found code. All three browser logout assertions passed and signed-out state survived reload. The final suite passed all 15 roster-view/data/layout checks, 24 hosted browser mutation checks, independently validated schedules, role-scoped authorization, input rejection, stale revision protection, employee absence and capacity scenarios, backup recommendations, leave approval, regeneration, publishing, CSV export and isolated QA retirement. Both newly retired QA workspaces denied access afterward. Previously verified read-only state established four earlier QA workspaces retired with matching provenance and both original reviewers active/unexpired. The final runner retired the latest pair, without touching reviewer workspaces. A separate fresh production metadata recheck was blocked by automatic approval review because it would load the private production environment file contrary to AGENTS.md. The operator has been asked to confirm current reviewer login and expiry privately; no credentials, subject UUIDs or tokens were read or printed. This limitation concerns independent refreshing of the evidence, not a failed hosted test.

Final hosted feasible/incomplete independent validation HTTP time: 4.119/4.735 s; manual edit 5.899 s; feasible publish 4.369 s; incomplete publish rejected HTTP 409 in 3.210 s; exports 2.208/1.737 s. Manager/lead/employee catalog calls 0.500/0.598/0.602 s. Free plan remains 512 MB configured; application peak memory and CPU metrics are unavailable on Render Free, and no confirmed cold-start measurement exists. End-to-end HTTP latency exceeds the initial aspirational performance target. All final optimization durations passed the unchanged 10-second budget; cooperative in-process cutoff cannot guarantee an absolute wall-clock bound under arbitrary contention. The five prior Vercel warning dispositions remain recorded above; split-chunk local build passed without chunk-size warning, Node major bounded to 22, obsolete npm cache configuration is provider-dependent, and ESLint deprecation concerns a development-only dependency. Exact deployed CSP, frontend HTTP 200 and backend health HTTP 200 were independently verified. No environment settings, security controls or paid plans were changed.

Public-sharing review: the GitHub repository now reports PUBLIC; unauthenticated GitHub API access returned HTTP 200. The operator controls visibility. Final redacted Gitleaks scan found zero history/staged secrets in seven reachable commits and one reviewed public Supabase publishable-key match in the uncommitted example file. Tracked and historical path inspection found only the two example environment files, no private environment files, DB dumps, private key/certificate files, assessment PDFs or logs. No certification of absence of every possible secret is implied; review the submitted files and protect reviewer credentials separately. The local public-key example modification is excluded from commits. The verified public URL is https://rosterdesk-demo.vercel.app and source is https://github.com/Rais-Coder/rosterdesk. LinkedIn and author name were supplied by the operator. The personalized submission draft is in [submission-email.md](submission-email.md); send only manually after confirming private reviewer access instructions and recipient/CC. The documentation-only handover can be committed without changing any application code.
