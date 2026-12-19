"""Dedicated Gitleaks inspection with non-ignored working-tree scope and redacted metadata."""

import json
import re
import shutil
import subprocess
import time
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]


def find_gitleaks():
    pinned = ROOT / ".dist/gitleaks-8.28.0/gitleaks.exe"
    return str(pinned) if pinned.is_file() else shutil.which("gitleaks")


def scan_repository(tool, record):
    dist = ROOT / ".dist"
    dist.mkdir(exist_ok=True)
    paths = (
        subprocess.check_output(
            ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
            cwd=ROOT,
        )
        .decode()
        .split("\0")
    )
    snapshot = dist / f"gitleaks-snapshot-{uuid4().hex}"
    snapshot.mkdir()
    try:
        for name in sorted(set(paths) - {""}):
            source = (ROOT / name).resolve()
            if not source.is_relative_to(ROOT) or not source.is_file():
                continue
            if (
                source.name.startswith(".env") and source.name != ".env.example"
            ) or source.suffix.lower() in {
                ".key",
                ".pem",
                ".pfx",
                ".p12",
                ".dump",
                ".backup",
            }:
                record(
                    "Gitleaks working tree",
                    "BLOCKED",
                    detail="Unexpected sensitive tracked filename; contents not read",
                )
                return
            target = snapshot / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
        for label, command in (
            ("working tree", ["dir", str(snapshot)]),
            ("reachable history", ["git", str(ROOT), "--log-opts=--all"]),
            ("staged changes", ["git", str(ROOT), "--staged"]),
        ):
            start = time.perf_counter()
            try:
                result = subprocess.run(
                    [
                        tool,
                        *command,
                        "--no-banner",
                        "--redact=100",
                        "--log-level=error",
                        "--report-format=json",
                        "--report-path=-",
                    ],
                    cwd=ROOT,
                    capture_output=True,
                    timeout=120,
                )
                findings = json.loads(result.stdout or b"[]")
                reviewed = 0
                for finding in findings:
                    candidate = Path(finding["File"])
                    if (
                        label != "working tree"
                        or not candidate.is_relative_to(snapshot)
                        or candidate.relative_to(snapshot).as_posix()
                        != "frontend/.env.example"
                        or finding["RuleID"] != "generic-api-key"
                    ):
                        continue
                    line_no = finding["StartLine"]
                    lines = candidate.read_text(encoding="utf-8").splitlines()
                    if 1 <= line_no <= len(lines) and re.fullmatch(
                        r"VITE_SUPABASE_PUBLISHABLE_KEY=sb_publishable_[A-Za-z0-9_-]+",
                        lines[line_no - 1],
                    ):
                        reviewed += 1
                success = (result.returncode == 0 and not findings) or (
                    result.returncode == 1 and findings and reviewed == len(findings)
                )
                record(
                    f"Gitleaks {label}",
                    "PASS" if success else "FAIL",
                    time.perf_counter() - start,
                    f"findings={len(findings)}; explicitly reviewed public publishable keys={reviewed}; exit={result.returncode}",
                )
            except Exception:
                record(
                    f"Gitleaks {label}",
                    "BLOCKED",
                    time.perf_counter() - start,
                    "Scanner or redacted report unavailable",
                )

    finally:
        resolved = snapshot.resolve()
        if resolved.parent == dist.resolve() and resolved.name.startswith(
            "gitleaks-snapshot-"
        ):
            shutil.rmtree(resolved)
