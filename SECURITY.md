# Security policy

RosterDesk is in design-stage development for the Datastraw assessment. Supported scope is the approved gates and fictional local/reviewer environments. No security certification, completed audit, deployment or production readiness is claimed.

## Reporting and responsible disclosure

Report vulnerabilities privately to the repository maintainer through the available private repository or direct contact channel. Include affected version, minimal reproducible steps, impact and suggested remediation if known. Avoid real data, secrets, destructive proof of concept, unauthorized access or public exploitation. Coordinate disclosure after remediation; no fixed response SLA or invented contact address. Test only authorized project environments.

## Engineering policy

- Keep credentials outside source, agent prompts, browser bundles and logs. Use placeholder templates; on exposure revoke/rotate credentials and review history with authorization.
- Verify JWT signature and claims, trusted workspace membership and resource-level authorization on every endpoint, including export. No role from untrusted metadata, no auth bypass, no public role mutation.
- Parameterize SQL, enforce strict request/response schemas, safe errors, output escaping, CSP, exact CORS, verified TLS, pagination and rate limits. Neutralize CSV formulas.
- Separate migration/runtime identities and development/testing databases. Runtime has least privilege, private schema, append-only audit and no schema ownership. Use workspace-aware foreign keys and scoped queries.
- Preserve published snapshots, validate actual allocations independently and enforce atomic revision/version checks. Critical conflicts block publication.
- Review verified dependency sources and versions, pin direct/transitive dependencies and keep lockfiles. Run dependency and secret scans; remediate findings before release, with documented review.
- AI-assisted changes require human-readable review, positive and adversarial tests, actual command results and explicit gate approval. Never disable auth, TLS, validation or tests to pass a build.

## Security verification

See [threat model](docs/threat-model.md), [database contract](docs/database-contract.md), [scheduling specification](docs/scheduling-specification.md) and [requirements](docs/requirements-traceability.md). Test controls at G2–G6 with real PostgreSQL and negative authorization/validation tests, then repeat integration, dependency, secret and performance checks at G7. Only authorized dynamic tests on own deployment. Review every P0 failure before release.

## Deployment checklist

- [ ] HTTPS, HSTS, CSP, frame-ancestors, nosniff, exact CORS, verified database TLS and debug disabled.
- [ ] Private schema, scoped runtime grants, separate migration execution.
- [ ] JWT verified signing settings, membership revocation and isolated fictional reviewer workspaces.
- [ ] Secret scan, reviewed dependency audits, safe browser bundle and redacted logs.
- [ ] Bounded worker, solver, pool and request limits; measure RSS and cold start.
- [ ] Real incognito reviewer access, scoped export, valid and blocked publication and leave impact tested.
- [ ] No critical unresolved security or scheduling integrity findings.

Known limitations: controls remain design specifications pending implementation; provider configuration/limits and actual runtime performance unverified. Initial rate limits are process-local with one worker; provider compromise, zero-days and privileged owner access remain residual risks. Demo self-service reset is optional only if isolation can be verified; isolated pre-provisioned reviewer accounts are the initial fallback. MFA and complex workflows deferred.
