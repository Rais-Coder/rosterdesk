# G7 release verification and G8/G9 preparation

19 December 2026. Release implementation verified locally. External deployment, production migration, account creation and repository publication require explicit approval.

## Test evidence

- Testing-only final suite: **347 passed, four deselected, one upstream Starlette TestClient deprecation warning, 30.80 seconds**. 315 credential-free and 32 live PostgreSQL checks. The four legacy connection probes involve rosterdesk_dev and remain separately verified from G2.
- Live runtime/API tests cover outsider/cross-pod denial, literal SQL-metacharacter input, strict requests, generation, manual edit, stale version/revision rejection, coverage-blocked publication, corrected publication and export. Full fictional data exercises role scope, B01/B03/B13, leave approval, backup recommendations and regeneration. Expired reviewer workspace access fails closed in an isolated rollback-only test.
- JWT signature, supported algorithm, expiry, issuer, audience, subject, missing claims and unknown key checks exercise generated fictional signing keys. Exact CORS, no credentialed cookies, 401/403/404, 413, security headers, production HSTS, rate limit and CSV control/Unicode formula cases passed.
- Ruff lint and formatting, Bandit, pip check, Git whitespace, frontend typecheck, ESLint and Vite build passed. Targeted repository text credential-pattern scan found only synthetic database URL fixtures in tests, and all three existing Git commit snapshots had no targeted credential-pattern matches; ignored .env, frontend .env.local, screenshot/cache directories are excluded. No unsafe HTML injection APIs found in frontend source. Gitleaks is unavailable and a full dedicated secret scan remains pending.
- Windows lock audit: 74 packages, zero vulnerabilities. npm lock audit: 259 entries, zero vulnerabilities; 223 installed entries matched, 36 optional platform entries absent. Linux runtime closure: 38 packages, zero vulnerabilities and no skipped packages. All 38 Linux wheel archives downloaded and SHA-256 verified from official PyPI, no installation. Versions are retained from the previously approved Windows lock.

Final live test command from the repository root:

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

## Security and deployment preparation changes

- Production startup enforces a matching Supabase project/role and verified TLS connection to the approved database, restricted runtime role/schema grants, PostgreSQL version and private migration history. Deployment receives only runtime credentials.
- The API now applies security headers to early oversized-body rejections and production HSTS under TLS-terminating hosting, consumes workspace rate quota only after membership authorization, and neutralizes CSV formulas after Unicode whitespace/control prefixes.
- The configured solver budget is applied at the HTTP entry point; hosting uses one worker, one solve permit and bounded HTTP concurrency. Production debug is prohibited.
- The frontend build requires actual HTTPS Render and Supabase public environment values and a public publishable key. Vite rejects secret-like browser environment names. The deployment configuration adds CSP, HSTS, SPA routing and disabled Render auto-deploy.
- Offline production SQL is generated from the existing frozen initial revision, guarded for the dedicated Supabase private schema and roles. Reviewer workspaces are provisioned by a separate explicit operator action, isolated per subject and fixture, expiring, with a cap of ten active demo workspaces. The production migration runner compares the reviewed SQL artifact with the frozen revision, applies both guards and checks drift in the outer transaction; an operator-only linker supports distinct pod-lead and employee subjects for acceptance testing. Offline and rollback-only tests passed. No remote execution has occurred.

## Actual frontend inspection

The built Vite bundle was served on a local preview and inspected with Chrome DevTools at desktop 1440×900 and mobile 390×844 viewports. The page title, login form, missing-identity configuration notice, disabled sign-in button and viewport/scroll width were directly verified. Both viewports had no horizontal overflow. Screenshots are in ignored local frontend/.vite/login-desktop.png and login-mobile.png. Temporary browser profiles were removed.

No real Supabase configuration was present in the built frontend. Consequently sign-in/out and the authenticated interactive navigation, roster views and operational browser walkthrough were not visually verified; their underlying HTTP API scenarios were tested against real isolated PostgreSQL data. Complete the five-minute reviewer walkthrough using the actual authorized Supabase account and deployed URLs. No mock API response or fake login was added to the application.

## Remaining verification

- Production Supabase database role setup, initial SQL application and runtime login have not run.
- Native Linux install/startup, hosted memory, cold start, TLS, exact production CORS, and external JWT verification need authorized deployment smoke tests. Linux package archive compatibility and hashes are verified.
- Actual browser workflows, reviewer credentials/access, public URL, repository access and LinkedIn link are pending external setup. The README, deployment steps, reviewer guide and submission email draft are prepared.
