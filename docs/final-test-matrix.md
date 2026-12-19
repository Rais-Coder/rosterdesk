# Final acceptance test matrix

Source: [original requirement traceability](requirements-traceability.md), MASTER_SPEC.md, and the assessment mapping there. All original M, O, E and S IDs are retained. The original assessment PDF exists in the repository and is ignored; its direct extraction was unavailable in the current tooling. This matrix uses the previously reviewed page-level mapping.

Local PASS indicates fresh supporting automated evidence, with the listed test modules as reproduction entry points. Production PASS is restricted to actual live assertions; a local pass does not close hosted acceptance. The authenticated QA report (76 PASS, 1 FAIL, 16 BLOCKED) was reviewed; all remaining rows retain their earlier evidence and disposition unless that report establishes additional coverage. BLOCKED includes unexecuted, credential-dependent and manual checks. Optional SKIP does not establish implementation or acceptance. The matrix records coverage at requirement level, not a new test count.

| ID | Original requirement | Local | Production | Evidence / remaining work |
|---|---|---|---|---|
| M01 | Browser-based central scheduling application | PASS | BLOCKED | Actual built frontend with guarded local API: all five views and 1440/768/390px rendered; hosted retest pending |
| M02 | At least 30 employees | PASS | PASS | Hosted manager count 32 |
| M03 | Multiple brands, pods and pod leads | PASS | PASS | Hosted counts 25 brands, 4 pods, 8 pod-scoped employees |
| M04 | Approximately 80% single-resource brands | PASS | PASS | Hosted 20 single, 3 double, 2 triple brands |
| M05 | Remaining brands have two or three employees | PASS | PASS | Hosted primary staffing distribution verified |
| M06 | Shared and split process responsibilities; multiple processes | PASS | BLOCKED | Hosted process count and assignment catalog; split/shared evidence remains local |
| M07 | Employee works across brands and processes | PASS | PASS | Hosted multi-brand eligibility, B03 allocation edit and backup |
| M08 | Configurable assignment add/edit/remove | PASS | BLOCKED | Actual local browser created/edited/archived assignment; hosted rerun pending |
| M09 | 365-day operating calendar | PASS | BLOCKED | test_optimizer; test_scheduling_constraints; test_seed_integration |
| M10 | Daily except public holidays | PASS | BLOCKED | test_optimizer; test_scheduling_constraints; test_seed_integration |
| M11 | Sundays and public holidays off | PASS | BLOCKED | test_optimizer; test_scheduling_constraints; test_seed_integration |
| M12 | Different process rules within one brand | PASS | BLOCKED | test_optimizer; test_scheduling_constraints; test_seed_integration |
| M13 | Day-specific minimum staffing | PASS | PASS | Hosted B13 sufficient/insufficient day-specific coverage |
| M14 | Individual weekly offs and distinct operating calendars | PASS | BLOCKED | test_optimizer; test_scheduling_constraints; test_seed_integration |
| M15 | Configurable availability and public holidays | PASS | BLOCKED | test_optimizer; test_scheduling_constraints; test_seed_integration |
| M16 | Planned leave and approved comp-offs | PASS | BLOCKED | Hosted leave approval passed; explicit hosted comp-off check pending |
| M17 | Select month and generate whole team roster | PASS | PASS | Hosted December generation and 992 persisted entries per fixture |
| M18 | Distinguish mandatory constraints and preferences | PASS | BLOCKED | test_optimizer; test_scheduling_constraints; test_seed_integration |
| M19 | Minimum staffing and coverage requirements | PASS | PASS | Hosted B01/B13 coverage and independent checks |
| M20 | Detect gaps, insufficient staffing and explain conflicts | PASS | PASS | Hosted shortages, B03 backup and invalid publication denial |
| M21 | Detect incompatible shifts and overlapping duties | PASS | BLOCKED | test_optimizer; test_scheduling_constraints; test_seed_integration |
| M22 | Identify rule and preference violations and multi-brand impacts | PASS | BLOCKED | test_optimizer; test_scheduling_constraints; test_seed_integration |
| M23 | Company-wide roster view | PASS | BLOCKED | Actual built frontend with guarded local API: all five views and 1440/768/390px rendered; hosted retest pending |
| M24 | Pod-wise roster view | PASS | BLOCKED | Actual built frontend with guarded local API: all five views and 1440/768/390px rendered; hosted retest pending |
| M25 | Brand-wise roster view | PASS | BLOCKED | Actual built frontend with guarded local API: all five views and 1440/768/390px rendered; hosted retest pending |
| M26 | Process-wise roster view | PASS | BLOCKED | Actual built frontend with guarded local API: all five views and 1440/768/390px rendered; hosted retest pending |
| M27 | Employee-wise roster view | PASS | BLOCKED | Actual built frontend with guarded local API: all five views and 1440/768/390px rendered; hosted retest pending |
| M28 | Manual schedule editing and revalidation | PASS | PASS | Hosted manual edit, stale version rejection, independent validation |
| M29 | Post-generation single-resource absence | PASS | PASS | Hosted B01 shortage and approved E01 leave; stale revision and regeneration |
| M30 | Post-generation multi-resource absence | PASS | PASS | Hosted B13 sufficient/insufficient multi-resource cases |
| M31 | Handle changed brand requirements without manual rebuild | PASS | BLOCKED | Hosted leave regeneration passed; explicit changed brand rule workflow pending |
| M32 | Realistic sample data and documented configurable assumptions | PASS | PASS | Hosted fictional dataset, primary staffing and scope checks |
| M33 | Extensible resources and rules; explain implementation choices | PASS | BLOCKED | MASTER_SPEC and README implementation/reasoning documentation reviewed |
| M34 | Public working URL with realistic data | BLOCKED | PASS | Public HTTPS, three hosted logins, persisted fictional data and generation |
| M35 | GitHub repository, source, setup README and example environment | BLOCKED | BLOCKED | GitHub push verified earlier; private reviewer access pending |
| M36 | Approach note and accessible LinkedIn link | BLOCKED | BLOCKED | Manual review / private operator run required |
| M37 | Eight original reasoning questions answered | PASS | BLOCKED | MASTER_SPEC and README implementation/reasoning documentation reviewed |
| M38 | Submit required links, login instructions and email details | BLOCKED | BLOCKED | Manual review / private operator run required |
| O01 | Fair weekly-off distribution | SKIP | SKIP | Optional assessment requirement; see original traceability disposition |
| O02 | Preference-based scheduling | SKIP | SKIP | Optional assessment requirement; see original traceability disposition |
| O03 | Automatic regeneration after approval/change | SKIP | SKIP | Optional assessment requirement; see original traceability disposition |
| O04 | Backup resource recommendations | PASS | PASS | Hosted eligible backup after allocation removal |
| O05 | Alternative roster plan comparison | SKIP | SKIP | Optional assessment requirement; see original traceability disposition |
| O06 | Pod lead and manager approval workflows | SKIP | SKIP | Optional assessment requirement; see original traceability disposition |
| O07 | Notifications on published roster changes | SKIP | SKIP | Optional assessment requirement; see original traceability disposition |
| O08 | CSV, Excel or Google Sheets exports | PASS | PASS | Hosted CSV export for both fixtures |
| O09 | AI-assisted conflict explanations | SKIP | SKIP | Optional assessment requirement; see original traceability disposition |
| O10 | Dynamic addition of brands, pods and processes | PASS | BLOCKED | Optional feature: actual local browser created/edited pod, brand and process; hosted rerun pending |
| E01 | Modular monolith and selected stack | PASS | PASS | Hosted frontend, API and guarded production DB |
| E02 | Database physical integrity | PASS | PASS | Guarded schema and runtime checks plus local physical integrity tests |
| E03 | Deterministic feasible and intentionally incomplete fixtures | PASS | PASS | Hosted feasible and incomplete fixtures generated and independently validated |
| E04 | Integer CP-SAT allocation and work/shift coupling | PASS | PASS | Hosted optimizer output independently hard-valid |
| E05 | Independent validator | PASS | PASS | Hosted independent validation and publication gates |
| E06 | Solver status and objective hierarchy | PASS | BLOCKED | Hosted solver success; actual phase durations not captured in prior report |
| E07 | Rest and cross-month boundaries | PASS | BLOCKED | test_models; test_postgresql_integrity; test_optimizer; test_scheduling_constraints; test_seed_integration; test_auth_api |
| E08 | Six workspaces and Industrial Forest design | PASS | BLOCKED | Actual built frontend with guarded local API: all five views and 1440/768/390px rendered; hosted retest pending |
| E09 | Versioned strict API contract | PASS | BLOCKED | test_models; test_postgresql_integrity; test_optimizer; test_scheduling_constraints; test_seed_integration; test_auth_api |
| E10 | Gate verification, testing and performance | BLOCKED | BLOCKED | Hosted HTTP times measured; dashboard memory and browser rerun pending |
| E11 | Fictional data only | PASS | PASS | QA provenance and reviewer preservation confirmed read-only |
| E12 | Versioned manual changes and impact preview | PASS | PASS | Hosted manual edit, stale conflict, leave approval, regeneration |
| S01 | JWT authentication and verified claims | PASS | BLOCKED | Three hosted logins and missing/invalid token rejection; expiry/issuer/audience negative local tests |
| S02 | Three-role server-side RBAC | PASS | BLOCKED | Hosted scoped roles and forbidden generation/publish; additional mutations pending |
| S03 | Resource authorization and IDOR/BOLA | PASS | BLOCKED | Hosted cross-workspace read denial; further resource mutation tests prepared |
| S04 | Cross-workspace isolation | PASS | PASS | Hosted cross-workspace access and retired QA access denied; reviewer preservation confirmed |
| S05 | SQL injection prevention | PASS | BLOCKED | test_auth_api; test_postgresql_integrity; test_seed_integration; test_optimizer |
| S06 | XSS prevention and CSP | PASS | FAIL | Frontend build passed; deployed CSP wildcard provider origins |
| S07 | CSRF and CORS | PASS | PASS | test_auth_api; test_postgresql_integrity; test_seed_integration; test_optimizer; live CORS probes |
| S08 | Mass assignment and strict schemas | PASS | BLOCKED | Local actual browser rejected capacity 101 with 422 and safe alert; hosted probes prepared |
| S09 | Secret management | PASS | BLOCKED | Gitleaks zero history/staging; reviewed public publishable key; hosted bundle check passed; dashboard env review pending |
| S10 | Least-privilege database roles | PASS | PASS | Local integrity tests; guarded production runtime and migration checks |
| S11 | Separate development/test roles and credentials | PASS | BLOCKED | test_auth_api; test_postgresql_integrity; test_seed_integration; test_optimizer |
| S12 | Supply-chain security | PASS | BLOCKED | Dependency audits passed; Gitleaks history and staging clear; one reviewed public publishable-key finding in working tree |
| S13 | Optimistic locking | PASS | PASS | Hosted stale roster edit returned 409 |
| S14 | Atomic scheduling input revisions | PASS | PASS | Hosted leave approval marked roster stale; regeneration passed |
| S15 | Concurrent publication and leave approval | PASS | BLOCKED | test_auth_api; test_postgresql_integrity; test_seed_integration; test_optimizer |
| S16 | Independent validation security boundary | PASS | PASS | Hosted independent validator confirmed both drafts hard-valid |
| S17 | Prevent invalid roster publication | PASS | PASS | Hosted valid publish 200 and invalid publish 409 |
| S18 | Preserve published history and original validation context | PASS | BLOCKED | Hosted published roster exists; historical mutation checks local |
| S19 | Append-only audit and atomicity | PASS | BLOCKED | test_auth_api; test_postgresql_integrity; test_seed_integration; test_optimizer |
| S20 | Rate limiting and request bounds | PASS | BLOCKED | Local actual browser full CRUD passed after targeted catalog refresh; 109 API requests under unchanged 120/min subject quota; hosted rerun pending |
| S21 | Bounded solver execution | PASS | BLOCKED | Hosted HTTP generation times; configured 10s solver budget; phase timing evidence pending deployment |
| S22 | Demo isolation and abuse prevention | PASS | PASS | Hosted QA isolation, retirement, two access-denial checks; reviewer preservation read-only verified |
| S23 | Safe CSV export | PASS | BLOCKED | Hosted CSV export passed; negative export and formula injection tests local |
| S24 | Safe errors and redacted logs | PASS | BLOCKED | Hosted 403/404/409 passed; bad-input and safe error probes prepared |
| S25 | Production configuration verification | PASS | FAIL | test_config; test_release_preparation; deployed CSP exact origins failed; runtime dashboard pending |
