"""Write the FastAPI OpenAPI schema to a JSON file.

Run from the repository root:

    PYTHONPATH=src python scripts/dump_openapi.py [output]

``output`` defaults to ``docs/openapi.json``. The app factory reads the same
configuration and ``CYBERLIFE_RELEASE_DIR`` as a real server start, so a missing or
invalid environment value aborts the dump instead of silently writing partial output.
"""

import argparse
import json
import sys
from pathlib import Path

from api.app import create_app

DEFAULT_OUTPUT = "docs/openapi.json"


def main(argv: list[str] | None = None) -> int:
    """Dump ``create_app().openapi()`` to the requested path and return an exit code."""
    parser = argparse.ArgumentParser(
        description="Dump the cyber-life OpenAPI schema (run with PYTHONPATH=src)."
    )
    parser.add_argument(
        "output",
        nargs="?",
        default=DEFAULT_OUTPUT,
        help=f"output JSON path (default: {DEFAULT_OUTPUT})",
    )
    args = parser.parse_args(argv)

    output = Path(args.output)
    app = create_app()
    output.write_text(
        json.dumps(app.openapi(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    sys.stdout.write(f"wrote {output}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
