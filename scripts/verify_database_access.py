"""User-run local verification. Prints only sanitized evidence."""

import argparse
import json
from pathlib import Path

from backend.app.core.database_verification import (
    local_verification_settings,
    verification_passed,
    verify_local_role,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--env-file", type=Path, help="Explicit local configuration file"
    )
    args = parser.parse_args()
    passed = True
    for environment in ("development", "testing"):
        for purpose in ("runtime", "migration"):
            try:
                settings = local_verification_settings(environment, args.env_file)
                result = verify_local_role(settings, purpose)
            except Exception:
                # Do not print validation inputs, DB driver messages, or a traceback.
                result = {
                    "environment": environment,
                    "purpose": purpose,
                    "verification_error": "Configuration or verification failed",
                }
            result["passed"] = verification_passed(result)
            passed = passed and result["passed"]
            print(json.dumps(result, sort_keys=True))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
