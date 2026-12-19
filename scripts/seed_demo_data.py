"""Explicit user-run fictional input provisioning; no passwords or row data printed."""

import argparse
from pathlib import Path

from backend.app.core.database import DatabaseConfigurationError
from backend.app.core.database_verification import local_verification_settings
from backend.app.core.migration_guard import validate_target
from backend.app.seed_data import FIXTURE_KINDS, build_fixture
from backend.app.seed_provisioning import FixtureConflictError, provision_fixture


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--environment", choices=("development", "testing"), required=True
    )
    parser.add_argument("--database", required=True)
    parser.add_argument("--fixture", choices=FIXTURE_KINDS, required=True)
    parser.add_argument("--env-file", type=Path)
    args = parser.parse_args()
    try:
        validate_target(args.environment, args.database)
        settings = local_verification_settings(args.environment, args.env_file)
        fixture = build_fixture(args.fixture)
        result = provision_fixture(settings, args.environment, args.database, fixture)
    except (DatabaseConfigurationError, FixtureConflictError) as exc:
        # Guard and conflict messages are fixed or use only registered table names.
        print(f"Seed blocked: {exc}")
        return 1
    except Exception:
        print(
            "Seed operation failed; no successful provisioning reported. Review local configuration privately."
        )
        return 1
    print(
        f"{args.fixture}: {result} for {args.database} (32 employees, 25 brands, 4 pods, 5 processes)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
