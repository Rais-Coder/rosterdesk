# Final acceptance test matrix

Source: [original requirement traceability](requirements-traceability.md), MASTER_SPEC.md, and the assessment mapping there. All original M, O, E and S IDs are retained. The original assessment PDF exists in the repository and is ignored; its direct extraction was unavailable in the current tooling. This matrix uses the previously reviewed page-level mapping.

Local PASS indicates fresh supporting automated evidence, with the listed test modules as reproduction entry points. Production PASS is restricted to actual live assertions; a local pass does not close hosted acceptance. The authenticated QA report (76 PASS, 1 FAIL, 16 BLOCKED) was reviewed; all remaining rows retain their earlier evidence and disposition unless that report establishes additional coverage. BLOCKED includes unexecuted, credential-dependent and manual checks. Optional SKIP does not establish implementation or acceptance. The matrix records coverage at requirement level, not a new test count.

| ID | Original requirement | Local | Production | Evidence / remaining work |
|---|---|---|---|---|
| M01 | Browser-based central scheduling application | PASS | PASS | Final hosted all six workspaces, 15 responsive rendered roster-view assertions and browser CRUD passed |
| M02 | At least 30 employees | PASS | PASS | Hosted manager count 32 |
| M03 | Multiple brands, pods and pod leads | PASS | PASS | Hosted counts 25 brands, 4 pods, 8 pod-scoped employees |
| M04 | Approximately 80% single-resource brands | PASS | PASS | Hosted 20 single, 3 double, 2 triple brands |
| M05 | Remaining brands have two or three employees | PASS | PASS | Hosted primary staffing distribution verified |
| M06 | Shared and split process responsibilities; multiple processes | PASS | BLOCKED | Hosted process and assignment catalogs, browser add/update brand-process and assignments; split/shared assertion remains covered locally |
| M07 | Employee works across brands and processes | PASS | PASS | Hosted multi-brand eligibility, B03 allocation edit and backup |
| M08 | Configurable assignment add/edit/remove | PASS | PASS | Hosted browser assignment create/read/update/soft archive passed |
| M09 | 365-day operating calendar | PASS | BLOCKED | 365-day operating rule local regression passed; hosted specific calendar scenario not separately asserted |
| M10 | Daily except public holidays | PASS | BLOCKED | Daily-except-public-holiday rule local regression passed; explicit hosted edge not separately asserted |
| M11 | Sundays and public holidays off | PASS | BLOCKED | Sunday/holiday exclusion local regression passed; explicit hosted edge not separately asserted |
| M12 | Different process rules within one brand | PASS | PASS | Hosted brand-process and coverage rule create/read/update; configurable process rules verified |
| M13 | Day-specific minimum staffing | PASS | PASS | Hosted B13 sufficient/insufficient day-specific coverage |
| M14 | Individual weekly offs and distinct operating calendars | PASS | PASS | Hosted weekly-off create/read/update and independent scheduling validation |
| M15 | Configurable availability and public holidays | PASS | PASS | Hosted availability and holiday create/read plus holiday update |
| M16 | Planned leave and approved comp-offs | PASS | BLOCKED | Hosted leave create and approval passed; explicit comp-off scenario remains locally verified |
| M17 | Select month and generate whole team roster | PASS | PASS | Both hosted December generation and persisted 992-entry views passed |
| M18 | Distinguish mandatory constraints and preferences | PASS | BLOCKED | Hosted independent hard rules validation and local mandatory/preference tests; hosted preference-specific probe not performed |
| M19 | Minimum staffing and coverage requirements | PASS | PASS | Hosted B01/B13 coverage and independent checks |
| M20 | Detect gaps, insufficient staffing and explain conflicts | PASS | PASS | Hosted shortages, B03 backup and invalid publication denial |
| M21 | Detect incompatible shifts and overlapping duties | PASS | BLOCKED | Hosted hard-valid schedules independently checked; incompatible-shift/overlap negative scenario remains local |
| M22 | Identify rule and preference violations and multi-brand impacts | PASS | BLOCKED | Hosted shortages, impact and stale revision checks; preference-specific violation assertion remains local |
| M23 | Company-wide roster view | PASS | PASS | Hosted Company roster data assertions at 1440/768/390px passed |
| M24 | Pod-wise roster view | PASS | PASS | Hosted Pod roster data and filter assertions at 1440/768/390px passed |
| M25 | Brand-wise roster view | PASS | PASS | Hosted Brand coverage assertions at 1440/768/390px passed |
| M26 | Process-wise roster view | PASS | PASS | Hosted Process coverage assertions at 1440/768/390px passed |
| M27 | Employee-wise roster view | PASS | PASS | Hosted Employee roster data and filter assertions at 1440/768/390px passed |
| M28 | Manual schedule editing and revalidation | PASS | PASS | Hosted API and browser manual draft edit, stale-version rejection and independent validation |
| M29 | Post-generation single-resource absence | PASS | PASS | Hosted B01 shortage and approved E01 leave; stale revision and regeneration |
| M30 | Post-generation multi-resource absence | PASS | PASS | Hosted B13 sufficient/insufficient multi-resource cases |
| M31 | Handle changed brand requirements without manual rebuild | PASS | BLOCKED | Hosted changed coverage rules and leave regeneration passed separately; explicit regenerate after altered brand rule not asserted |
| M32 | Realistic sample data and documented configurable assumptions | PASS | PASS | Hosted fictional dataset, primary staffing and scope checks |
| M33 | Extensible resources and rules; explain implementation choices | PASS | PASS | Hosted creation/updates across pod, employee, brand, process, assignment, rules; README reasoning |
| M34 | Public working URL with realistic data | PASS | PASS | Public frontend, real login and all five rendered hosted roster views verified |
| M35 | GitHub repository, source, setup README and example environment | PASS | PASS | Repository is PUBLIC; unauthenticated GitHub API returned HTTP 200; setup README and examples present |
| M36 | Approach note and accessible LinkedIn link | PASS | BLOCKED | Personalized approach and operator-supplied LinkedIn URL in submission draft; LinkedIn access not independently verified |
| M37 | Eight original reasoning questions answered | PASS | PASS | Eight reasoning answers available in README in anonymously accessible public repository |
| M38 | Submit required links, login instructions and email details | PASS | BLOCKED | Submission email prepared; private reviewer credentials and actual sending remain operator actions |
| O01 | Fair weekly-off distribution | SKIP | SKIP | Optional assessment requirement; see original traceability disposition |
| O02 | Preference-based scheduling | SKIP | SKIP | Optional assessment requirement; see original traceability disposition |
| O03 | Automatic regeneration after approval/change | SKIP | SKIP | Optional assessment requirement; see original traceability disposition |
| O04 | Backup resource recommendations | PASS | PASS | Hosted eligible backup after allocation removal |
| O05 | Alternative roster plan comparison | SKIP | SKIP | Optional assessment requirement; see original traceability disposition |
| O06 | Pod lead and manager approval workflows | SKIP | SKIP | Optional assessment requirement; see original traceability disposition |
| O07 | Notifications on published roster changes | SKIP | SKIP | Optional assessment requirement; see original traceability disposition |
| O08 | CSV, Excel or Google Sheets exports | PASS | PASS | Hosted CSV export for both fixtures |
| O09 | AI-assisted conflict explanations | SKIP | SKIP | Optional assessment requirement; see original traceability disposition |
| O10 | Dynamic addition of brands, pods and processes | PASS | PASS | Optional: hosted dynamic add/update pod, brand and process passed |
| E01 | Modular monolith and selected stack | PASS | PASS | Hosted frontend, API and guarded production DB |
| E02 | Database physical integrity | PASS | PASS | Guarded schema and runtime checks plus local physical integrity tests |
| E03 | Deterministic feasible and intentionally incomplete fixtures | PASS | PASS | Hosted feasible and incomplete fixtures generated and independently validated |
| E04 | Integer CP-SAT allocation and work/shift coupling | PASS | PASS | Hosted optimizer output independently hard-valid |
| E05 | Independent validator | PASS | PASS | Hosted independent validation and publication gates |
| E06 | Solver status and objective hierarchy | PASS | PASS | Final hosted feasible/incomplete/regeneration and independent validation passed; objective hierarchy deterministic local tests; all phase timing checks passed |
| E07 | Rest and cross-month boundaries | PASS | BLOCKED | Local boundary/rest tests and hosted independently hard-valid schedules; isolated hosted negative boundary test not executed |
| E08 | Six workspaces and Industrial Forest design | PASS | PASS | Hosted all six layouts and all 15 roster-view checks passed |
| E09 | Versioned strict API contract | PASS | PASS | Hosted strict capacity/mass-assignment 422 safe rejection, resource revisions and CRUD |
| E10 | Gate verification, testing and performance | PASS | PASS | 129/129 final hosted assertions, 372 prior local Python tests, measured latencies; Free hosted memory and confirmed cold start unavailable |
| E11 | Fictional data only | PASS | PASS | QA provenance and reviewer preservation confirmed read-only |
| E12 | Versioned manual changes and impact preview | PASS | PASS | Hosted manual edit, stale conflict, leave approval, regeneration |
| S01 | JWT authentication and verified claims | PASS | PASS | Real three-role login and three browser logouts; refresh-before/rotation/local logout HTTP 204/post-refresh HTTP 400 refresh_token_not_found verified for all three |
| S02 | Three-role server-side RBAC | PASS | PASS | Hosted scope counts, cross-pod update denial, forbidden employee update/assignment/generate/publish |
| S03 | Resource authorization and IDOR/BOLA | PASS | PASS | Hosted cross-workspace and cross-pod access denial, forbidden resource mutations |
| S04 | Cross-workspace isolation | PASS | PASS | Hosted cross-workspace access and retired QA access denied; reviewer preservation confirmed |
| S05 | SQL injection prevention | PASS | BLOCKED | test_auth_api; test_postgresql_integrity; test_seed_integration; test_optimizer |
| S06 | XSS prevention and CSP | PASS | PASS | Live exact-origin CSP, public browser and approved endpoint checks after Vercel 8dccbb0; local XSS controls |
| S07 | CSRF and CORS | PASS | PASS | test_auth_api; test_postgresql_integrity; test_seed_integration; test_optimizer; live CORS probes |
| S08 | Mass assignment and strict schemas | PASS | PASS | Hosted invalid input, extra workspace field, and browser capacity rejection passed |
| S09 | Secret management | PASS | BLOCKED | Redacted Gitleaks history/staging clear; reviewed public publishable key only; exact public bundle matched; private dashboard settings not independently inspected |
| S10 | Least-privilege database roles | PASS | PASS | Local integrity tests; guarded production runtime and migration checks |
| S11 | Separate development/test roles and credentials | PASS | BLOCKED | test_auth_api; test_postgresql_integrity; test_seed_integration; test_optimizer |
| S12 | Supply-chain security | PASS | BLOCKED | Dependency audits passed; Gitleaks history and staging clear; one reviewed public publishable-key finding in working tree |
| S13 | Optimistic locking | PASS | PASS | Hosted stale roster and resource versions returned 409 |
| S14 | Atomic scheduling input revisions | PASS | PASS | Hosted leave approval marked roster stale; regeneration passed |
| S15 | Concurrent publication and leave approval | PASS | BLOCKED | test_auth_api; test_postgresql_integrity; test_seed_integration; test_optimizer |
| S16 | Independent validation security boundary | PASS | PASS | Hosted independent validator confirmed both drafts hard-valid |
| S17 | Prevent invalid roster publication | PASS | PASS | Hosted valid publish 200 and invalid publish 409 |
| S18 | Preserve published history and original validation context | PASS | BLOCKED | Hosted published roster exists; historical mutation checks local |
| S19 | Append-only audit and atomicity | PASS | BLOCKED | test_auth_api; test_postgresql_integrity; test_seed_integration; test_optimizer |
| S20 | Rate limiting and request bounds | PASS | BLOCKED | Hosted CRUD and invalid-input checks passed without 429; local unchanged quota and request bounds verified; hosted deliberate rate-limit boundary not exercised |
| S21 | Bounded solver execution | PASS | PASS | Final hosted optimization 6.814/6.514/9.507s within 10s; deterministic deadline/incumbent and repeated local stress passed; no hard OS wall-clock guarantee |
| S22 | Demo isolation and abuse prevention | PASS | PASS | Final report QA retirement and both retired-workspace access denial passed; prior independent 4/4 QA retired, 2 original reviewers active; final private DB refresh requested |
| S23 | Safe CSV export | PASS | BLOCKED | Hosted CSV exports passed; CSV formula injection negative tests local |
| S24 | Safe errors and redacted logs | PASS | PASS | Hosted safe 403/404/409/422 responses and browser safe alert passed |
| S25 | Production configuration verification | PASS | PASS | Live exact CSP, public HTTPS, health HTTP 200, guarded provisioning preflight and final 129/129 release acceptance |

Final handover: all 85 original requirement IDs remain present. PASS in the local column reflects the established local regression evidence. The final hosted suite passed every selected check; the remaining BLOCKED entries in this requirement-level matrix identify specialized scenarios verified locally only or external submission actions, and optional SKIP rows remain outside the mandatory hosted test scope. No additional production mutation was performed.
