"""Read-only production runtime guard using operator-selected private configuration."""

import argparse
import sys
from pathlib import Path

from backend.app.core.config import Settings
from backend.app.core.database import create_runtime_engine, verify_production_runtime
from scripts.provision_production_reviewer import validate_project


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", type=Path, required=True)
    parser.add_argument("--confirm-production", action="store_true", required=True)
    args = parser.parse_args()
    engine = None
    try:
        settings = Settings(_env_file=args.env_file)
        validate_project(settings, "byuqoavvvkbyoeuwzrnn")
        engine = create_runtime_engine(settings)
        verify_production_runtime(engine, settings)
        print(
            "Production runtime identity, restricted grants and verified TLS preflight passed."
        )
        return 0
    except Exception:
        print(
            "Production runtime preflight failed; inspect private configuration safely."
        )
        return 1
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    sys.exit(main())
