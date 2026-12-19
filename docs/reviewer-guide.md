# Five-minute reviewer guide

The application operates on fictional data only. Open [RosterDesk](https://rosterdesk-demo.vercel.app) and use the supplied individual reviewer login. Public access and sign-in form availability have been checked in clean browsers. If the free backend is starting, wait for the health check and sign-in to complete.

| Time | Demonstration |
|---|---|
| 0:00–0:45 | Sign in. Choose the intended-feasible workspace and December 2026. Open Team and Pods to see 32 employees and four pods, then Brands and Rules for 25 brands and configurable process demand, assignments, shifts and calendars. |
| 0:45–1:45 | Generate a roster. Inspect Overview coverage and Roster Workspace. Switch among Company, Pod, Brand, Process and Employee views; the same selected draft version drives each view. The intended-feasible fixture should have no critical coverage conflicts. |
| 1:45–2:45 | Select the intentionally-incomplete workspace and generate a December draft. Conflict Center lists the hard-valid team's coverage shortages. Inspect B01's uncovered Sunday requirements and B13's December 16 shortage (300 points and three employees required). December 15 can be covered by two available 100-point employees. |
| 2:45–3:45 | In the incomplete roster, open E02's December 10 employee-date cell. Its B03 NDR allocation is an eligible fractional backup. Remove that B03 allocation while preserving E02's own brand allocations and save. In Conflict Center, inspect the B03 NDR shortage and backup recommendations. E02 can supply 30 points when residual capacity allows. Restore the allocation manually or regenerate. |
| 3:45–4:30 | In Leaves and Holidays, add a fictional leave for E01 on a currently working date and approve it. Revalidate the selected roster to see stale input and newly invalid coverage; generate a new draft preserving prior allocations where feasible. Mandatory leave always wins. |
| 4:30–5:00 | Verify an incomplete draft cannot publish. Return to the feasible workspace and publish a current, zero-critical-conflict draft, if desired. Export CSV and sign out. |

The engine and HTTP API versions of these cases passed local PostgreSQL tests. The final audit confirmed live public browser access, HTTPS, CORS, and migration/runtime preflight. Hosted QA verified real role authentication, two fixture generations, independent validation, manual edit, leave approval, backup recommendation, regeneration, publication and CSV export. The first employee request measured 24.39 seconds and successful hosted generation about 14?19 seconds end-to-end. The first-request cold-start contribution and hosted memory were not independently measured. The five actual hosted roster-view assertions and complete browser CRUD retest remain pending after the local repairs.
