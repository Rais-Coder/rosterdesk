"""Sanitized acceptance checks for the canonical RosterDesk deployment."""

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = "https://rosterdesk-demo.vercel.app"
BACKEND = "https://rosterdesk-api.onrender.com"
PROJECT = "https://byuqoavvvkbyoeuwzrnn.supabase.co"
PY = ROOT / ".venv/Scripts/python.exe"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mode", choices=["local", "production-readonly", "full"], default="local"
    )
    parser.add_argument(
        "--category",
        action="append",
        choices=[
            "python",
            "frontend",
            "security",
            "infra",
            "auth",
            "browser",
            "functional",
            "performance",
        ],
    )
    parser.add_argument("--local-integration", action="store_true")
    parser.add_argument("--network-audits", action="store_true")
    parser.add_argument("--private-db-check", action="store_true")
    parser.add_argument(
        "--credentials",
        action="store_true",
        help="Prompt privately for reviewer credentials",
    )
    parser.add_argument("--confirm-production-mutations", action="store_true")
    parser.add_argument(
        "--report-dir", type=Path, default=ROOT / ".dist/final-acceptance"
    )
    args = parser.parse_args()
    if args.mode == "full" and not args.confirm_production_mutations:
        parser.error("Full mode requires explicit production mutation confirmation")
    local_categories = {"python", "frontend", "security", "performance"}
    production_categories = {"infra", "auth", "browser", "functional", "performance"}
    valid_categories = (
        local_categories if args.mode == "local" else production_categories
    )
    if args.category and not set(args.category).issubset(valid_categories):
        parser.error("Selected category is unavailable for this mode")
    if (
        args.mode == "full"
        and args.category
        and "browser" in args.category
        and "functional" not in args.category
    ):
        parser.error("Full browser acceptance requires the functional QA category")
    if args.credentials and not sys.stdin.isatty():
        parser.error("Credential entry requires a private interactive terminal")
    args.report_dir.mkdir(parents=True, exist_ok=True)
    results = []

    def record(name, status, duration=0, detail=""):
        results.append(
            dict(test=name, status=status, seconds=round(duration, 3), detail=detail)
        )
        print(f"{status} {name} ({duration:.2f}s) {detail}", flush=True)

    def run(name, command, cwd=ROOT, env=None, xml=None):
        start = time.perf_counter()
        try:
            outcome = subprocess.run(
                command, cwd=cwd, env=env, capture_output=True, timeout=300
            )
            elapsed = time.perf_counter() - start
            record(
                name,
                "PASS" if outcome.returncode == 0 else "FAIL",
                elapsed,
                f"exit {outcome.returncode}",
            )
            if xml and xml.is_file():
                for case in ET.parse(xml).iter("testcase"):
                    status = (
                        "FAIL"
                        if case.find("failure") is not None
                        or case.find("error") is not None
                        else "SKIP"
                        if case.find("skipped") is not None
                        else "PASS"
                    )
                    results.append(
                        dict(
                            test=case.get("classname", "") + "." + case.get("name", ""),
                            status=status,
                            seconds=float(case.get("time", "0")),
                            detail=name,
                        )
                    )
                xml.unlink()
        except (OSError, subprocess.TimeoutExpired):
            record(
                name,
                "BLOCKED",
                time.perf_counter() - start,
                "Tool unavailable or timed out",
            )

    def selected(category):
        return not args.category or category in args.category

    if args.mode == "local":
        if selected("frontend"):
            for task in ("typecheck", "lint"):
                run("Frontend " + task, ["npm.cmd", "run", task], ROOT / "frontend")
            env = os.environ.copy()
            env.update(VITE_API_BASE_URL=BACKEND + "/api/v1", VITE_SUPABASE_URL=PROJECT)
            # Only read the explicitly public tracked/example configuration, never private env files.
            for line in (ROOT / "frontend/.env.example").read_text().splitlines():
                if line.startswith("VITE_SUPABASE_PUBLISHABLE_KEY="):
                    env["VITE_SUPABASE_PUBLISHABLE_KEY"] = line.partition("=")[2]
            run(
                "Frontend production build",
                ["npm.cmd", "run", "build:production"],
                ROOT / "frontend",
                env,
            )
            config = json.loads((ROOT / "frontend/vercel.json").read_text())
            policies = [
                header["value"]
                for rule in config["headers"]
                for header in rule["headers"]
                if header["key"].lower() == "content-security-policy"
            ]
            expected_connections = {"'self'", BACKEND, PROJECT}
            exact = any(
                set(directive.split()[1:]) == expected_connections
                for policy in policies
                for directive in policy.split(";")
                if directive.strip().startswith("connect-src ")
            )
            record("Frontend exact CSP configuration", "PASS" if exact else "FAIL")
            record(
                "Existing frontend automated suite",
                "SKIP",
                detail="No test script in package.json",
            )
        if selected("python"):
            env = os.environ.copy()
            for key in (
                "ROSTERDESK_RUN_G2D_INTEGRATION",
                "ROSTERDESK_RUN_G2F_INTEGRATION",
                "ROSTERDESK_RUN_DB_INTEGRATION",
                "ROSTERDESK_INTEGRATION_ENV_FILE",
            ):
                env.pop(key, None)
            xml = Path(tempfile.gettempdir()) / f"rosterdesk-{uuid4()}.xml"
            run(
                "Credential-free pytest",
                [
                    str(PY),
                    "-m",
                    "pytest",
                    "backend/tests",
                    "-m",
                    "not integration",
                    "-q",
                    "--junitxml",
                    str(xml),
                ],
                env=env,
                xml=xml,
            )
            if args.local_integration:
                env.update(
                    ROSTERDESK_RUN_G2D_INTEGRATION="1",
                    ROSTERDESK_RUN_G2F_INTEGRATION="1",
                    ROSTERDESK_RUN_DB_INTEGRATION="1",
                    ROSTERDESK_INTEGRATION_ENV_FILE=".env",
                )
                xml = Path(tempfile.gettempdir()) / f"rosterdesk-{uuid4()}.xml"
                run(
                    "Dedicated test database pytest",
                    [
                        str(PY),
                        "-m",
                        "pytest",
                        "backend/tests",
                        "-m",
                        "integration",
                        "-k",
                        "not test_local_postgresql_identity_and_privileges or testing",
                        "-q",
                        "--junitxml",
                        str(xml),
                    ],
                    env=env,
                    xml=xml,
                )
            else:
                record(
                    "Dedicated test database pytest",
                    "BLOCKED",
                    detail="Requires --local-integration private operator invocation",
                )
        if selected("security"):
            run("Ruff", [str(PY), "-m", "ruff", "check", "backend", "scripts"])
            run("Bandit", [str(PY), "-m", "bandit", "-r", "backend/app", "-q"])
            run("Git whitespace", ["git", "diff", "--check"])
            if args.network_audits:
                run(
                    "Python Windows lock audit",
                    [
                        str(PY),
                        "-m",
                        "pip_audit",
                        "-r",
                        "backend/requirements.lock",
                        "--no-deps",
                        "--disable-pip",
                    ],
                )
                run(
                    "Python Linux lock audit",
                    [
                        str(PY),
                        "-m",
                        "pip_audit",
                        "-r",
                        "backend/requirements.linux.lock",
                        "--no-deps",
                        "--disable-pip",
                    ],
                )
                run(
                    "npm audit",
                    ["npm.cmd", "audit", "--audit-level=low"],
                    ROOT / "frontend",
                )
            else:
                record("Dependency audits", "BLOCKED", detail="Use --network-audits")
            from scripts.acceptance_secret_scan import find_gitleaks, scan_repository

            scanner = find_gitleaks()
            if scanner:
                scan_repository(scanner, record)
            else:
                patterns = [
                    "-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----",
                    "sb_secret_[A-Za-z0-9_-]{12,}",
                    "gh[pousr]_[A-Za-z0-9]{20,}",
                    "github_pat_[A-Za-z0-9_]{20,}",
                    "AKIA[0-9A-Z]{16}",
                    "eyJ[A-Za-z0-9_-]{10,}\\.[A-Za-z0-9_-]{10,}\\.[A-Za-z0-9_-]{10,}",
                ]
                start = time.perf_counter()
                revisions = subprocess.check_output(
                    ["git", "rev-list", "--all"], cwd=ROOT, text=True
                ).splitlines()
                matches = 0
                for target in [
                    ["--untracked"],
                    ["--cached"],
                    *[[r] for r in revisions],
                ]:
                    for pattern in patterns:
                        scan = subprocess.run(
                            [
                                "git",
                                "grep",
                                "-I",
                                "-l",
                                "-E",
                                "-e",
                                pattern,
                                *target,
                                "--",
                                ".",
                            ],
                            cwd=ROOT,
                            capture_output=True,
                        )
                        matches += int(scan.returncode != 1)
                record(
                    "Targeted secret patterns",
                    "FAIL" if matches else "PASS",
                    time.perf_counter() - start,
                    f"{matches} matching/error scans; limited pattern coverage",
                )
                record(
                    "Dedicated secret scanner", "BLOCKED", detail="Gitleaks unavailable"
                )
        if selected("performance"):
            for fixture, count in (
                ("intended-feasible", 32),
                ("intended-feasible", 64),
                ("intended-feasible", 100),
                ("intentionally-incomplete", 32),
            ):
                start = time.perf_counter()
                name = f"Local benchmark {fixture} {count}"
                try:
                    result = subprocess.run(
                        [
                            str(PY),
                            "-m",
                            "scripts.benchmark_scheduling",
                            "--employees",
                            str(count),
                            "--fixture",
                            fixture,
                        ],
                        cwd=ROOT,
                        capture_output=True,
                        timeout=60,
                    )
                    data = json.loads(result.stdout)
                    valid = (
                        result.returncode == 0
                        and data["hard_valid"]
                        and data["publishable"] is (fixture == "intended-feasible")
                    )
                    record(
                        name,
                        "PASS" if valid else "FAIL",
                        time.perf_counter() - start,
                        f"Solver {data['status']}, elapsed {data['elapsed']}s, peak {data['peak_rss_mib']} MiB",
                    )
                except Exception:
                    record(
                        name,
                        "BLOCKED",
                        time.perf_counter() - start,
                        "Benchmark failed to return sanitized metrics",
                    )
    else:
        import httpx

        with httpx.Client(timeout=120, follow_redirects=False) as client:

            def probe(name, method, url, predicate, **kwargs):
                start = time.perf_counter()
                try:
                    response = client.request(method, url, **kwargs)
                    record(
                        name,
                        "PASS" if predicate(response) else "FAIL",
                        time.perf_counter() - start,
                        f"HTTP {response.status_code}",
                    )
                    return response
                except Exception:
                    record(
                        name,
                        "BLOCKED",
                        time.perf_counter() - start,
                        "Request or verification failed",
                    )
                    return None

            if selected("infra") or (args.category and selected("performance")):
                page = probe(
                    "Public frontend HTTPS",
                    "GET",
                    FRONTEND,
                    lambda r: r.status_code == 200 and "RosterDesk" in r.text,
                )
                if page is not None:
                    record(
                        "Frontend security headers",
                        "PASS"
                        if all(
                            page.headers.get(h)
                            for h in (
                                "strict-transport-security",
                                "x-content-type-options",
                                "x-frame-options",
                                "content-security-policy",
                            )
                        )
                        else "FAIL",
                    )
                    csp = page.headers.get("content-security-policy", "")
                    record(
                        "Exact CSP origins",
                        "PASS"
                        if BACKEND in csp
                        and PROJECT in csp
                        and "*.supabase.co" not in csp
                        and "*.onrender.com" not in csp
                        else "FAIL",
                    )
                if page is not None and page.status_code == 200:
                    assets = re.findall(
                        r'<script[^>]+src="(/assets/[^"<>]+\.js)"', page.text
                    )
                    if not assets:
                        record(
                            "Frontend bundle secret patterns",
                            "BLOCKED",
                            detail="No entry script discovered",
                        )
                    for asset in assets:
                        probe(
                            "Frontend bundle secret patterns",
                            "GET",
                            FRONTEND + asset,
                            lambda r: (
                                r.status_code == 200
                                and not re.search(
                                    r"sb_secret_[A-Za-z0-9_-]{12,}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|postgres(?:ql)?(?:\+psycopg)?://[^\s:@]+:[^\s@]+@|github_pat_[A-Za-z0-9_]{20,}",
                                    r.text,
                                )
                            ),
                        )
                health = probe(
                    "Backend first health request",
                    "GET",
                    BACKEND + "/health",
                    lambda r: r.status_code == 200 and r.json() == {"status": "ok"},
                )
                if health is not None:
                    record(
                        "Backend security headers",
                        "PASS"
                        if all(
                            health.headers.get(h)
                            for h in (
                                "strict-transport-security",
                                "x-content-type-options",
                                "x-frame-options",
                            )
                        )
                        else "FAIL",
                    )
                probe(
                    "Backend warm health",
                    "GET",
                    BACKEND + "/health",
                    lambda r: r.status_code == 200,
                )
                endpoint = BACKEND + "/api/v1/workspaces"
                probe(
                    "Allowed CORS origin",
                    "OPTIONS",
                    endpoint,
                    lambda r: r.headers.get("access-control-allow-origin") == FRONTEND,
                    headers={
                        "Origin": FRONTEND,
                        "Access-Control-Request-Method": "GET",
                        "Access-Control-Request-Headers": "authorization",
                    },
                )
                probe(
                    "Disallowed CORS origin",
                    "OPTIONS",
                    endpoint,
                    lambda r: r.headers.get("access-control-allow-origin") is None,
                    headers={
                        "Origin": "https://invalid.example",
                        "Access-Control-Request-Method": "GET",
                    },
                )
                probe(
                    "Missing JWT rejected",
                    "GET",
                    endpoint,
                    lambda r: r.status_code == 401,
                )
                probe(
                    "Invalid JWT rejected",
                    "GET",
                    endpoint,
                    lambda r: r.status_code == 401,
                    headers={"Authorization": "Bearer invalid"},
                )
                if args.private_db_check:
                    run(
                        "Guarded production runtime check",
                        [
                            str(PY),
                            "-m",
                            "scripts.verify_production_acceptance",
                            "--env-file",
                            r"D:\RosterDesk-Private\.env.production",
                            "--confirm-production",
                        ],
                    )
                    run(
                        "Guarded production migration drift check",
                        [
                            str(PY),
                            "-m",
                            "scripts.apply_production_migration",
                            "check",
                            "--project-ref",
                            "byuqoavvvkbyoeuwzrnn",
                            "--env-file",
                            r"D:\RosterDesk-Private\.env.production",
                            "--confirm-production",
                        ],
                    )
                else:
                    record(
                        "Direct production database verification",
                        "BLOCKED",
                        detail="Private operator invocation required",
                    )
                record(
                    "Hosted memory and environment inspection",
                    "BLOCKED",
                    detail="Render dashboard evidence required",
                )
            if selected("auth"):
                if args.credentials and sys.stdin.isatty():
                    import getpass

                    key = getpass.getpass("Public Supabase publishable key: ")
                    manager_workspaces = set()
                    for role in ("ops_manager", "pod_lead", "employee"):
                        email = getpass.getpass(role + " email: ")
                        password = getpass.getpass(role + " password: ")
                        response = probe(
                            role + " Supabase sign-in",
                            "POST",
                            PROJECT + "/auth/v1/token?grant_type=password",
                            lambda r: (
                                r.status_code == 200
                                and bool(r.json().get("access_token"))
                            ),
                            headers={"apikey": key},
                            json={"email": email, "password": password},
                        )
                        if response is not None and response.status_code == 200:
                            token = response.json()["access_token"]
                            membership = probe(
                                role + " workspace membership",
                                "GET",
                                BACKEND + "/api/v1/workspaces",
                                lambda r: (
                                    r.status_code == 200
                                    and any(w["role"] == role for w in r.json())
                                ),
                                headers={"Authorization": "Bearer " + token},
                            )
                            if membership is not None and membership.status_code == 200:
                                workspaces = [
                                    w for w in membership.json() if w["role"] == role
                                ]
                                allowed = {w["id"] for w in workspaces}
                                if role == "ops_manager":
                                    manager_workspaces = allowed
                                    probe(
                                        "Incorrect credentials rejected",
                                        "POST",
                                        PROJECT + "/auth/v1/token?grant_type=password",
                                        lambda r: r.status_code in (400, 401),
                                        headers={"apikey": key},
                                        json={"email": email, "password": str(uuid4())},
                                    )
                                expected_count = {
                                    "ops_manager": 32,
                                    "pod_lead": 8,
                                    "employee": 1,
                                }[role]
                                for workspace in workspaces:
                                    probe(
                                        role + " scoped employee catalog",
                                        "GET",
                                        BACKEND
                                        + f"/api/v1/workspaces/{workspace['id']}/employees",
                                        lambda r: (
                                            r.status_code == 200
                                            and len(r.json()) == expected_count
                                        ),
                                        headers={"Authorization": "Bearer " + token},
                                    )
                                outside = manager_workspaces - allowed
                                if outside:
                                    probe(
                                        role + " cross-workspace denial",
                                        "GET",
                                        BACKEND
                                        + f"/api/v1/workspaces/{next(iter(outside))}/employees",
                                        lambda r: r.status_code == 404,
                                        headers={"Authorization": "Bearer " + token},
                                    )
                            probe(
                                role + " sign-out",
                                "POST",
                                PROJECT + "/auth/v1/logout?scope=local",
                                lambda r: r.status_code in (200, 204),
                                headers={
                                    "apikey": key,
                                    "Authorization": "Bearer " + token,
                                },
                            )
                else:
                    record(
                        "Actual Supabase role authentication",
                        "BLOCKED",
                        detail="Use private --credentials prompt",
                    )
            if selected("functional"):
                if args.mode == "full" and args.credentials:
                    from scripts.production_qa import private_qa, safe_diagnostic

                    try:
                        private_qa(
                            client,
                            record,
                            args.report_dir if selected("browser") else None,
                        )
                    except Exception as error:
                        record(
                            "Production QA preflight",
                            "BLOCKED",
                            detail=safe_diagnostic(
                                "private configuration or runtime preflight", error
                            ),
                        )
                else:
                    record(
                        "Production mutation workflows",
                        "BLOCKED",
                        detail="Use full mode with confirmation and new QA accounts",
                    )
            if selected("browser") and args.mode != "full":
                from scripts.browser_acceptance import candidate_csp, public_walkthrough

                public_walkthrough(args.report_dir, record)
                candidate_csp(record)
                if args.credentials:
                    from scripts.browser_acceptance import walkthrough

                    walkthrough(args.report_dir, record)
                else:
                    record(
                        "Browser acceptance",
                        "BLOCKED",
                        detail="Private credentials required",
                    )
    counts = {
        status: sum(r["status"] == status for r in results)
        for status in ("PASS", "FAIL", "SKIP", "BLOCKED")
    }
    report = {
        "mode": args.mode,
        "categories": args.category or ["all"],
        "counts": counts,
        "results": results,
        "verdict": "NOT READY"
        if any(counts[s] for s in ("FAIL", "BLOCKED", "SKIP"))
        else "READY WITH LIMITATIONS",
    }
    (args.report_dir / "report.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    lines = [
        "# Acceptance run",
        "",
        f"Mode: {args.mode}. Categories: {', '.join(report['categories'])}. Verdict (selected checks only): {report['verdict']}",
        "",
        str(counts),
        "",
        "| Check | Status | Seconds | Detail |",
        "|---|---|---:|---|",
    ]
    lines.extend(
        f"| {r['test']} | {r['status']} | {r['seconds']} | {r['detail']} |"
        for r in results
    )
    (args.report_dir / "report.md").write_text(
        "\n".join(lines) + "\n", encoding="utf-8"
    )
    print(counts)
    return int(any(counts[s] for s in ("FAIL", "BLOCKED", "SKIP")))


if __name__ == "__main__":
    sys.exit(main())
