"""OpenAPI drift: the committed docs/openapi.json must match the live app schema.

Regenerate the committed file after any route or schema change with
``PYTHONPATH=src python scripts/dump_openapi.py docs/openapi.json``.
"""

import json
from pathlib import Path

import pytest

from api.app import create_app

OPENAPI_PATH = Path(__file__).resolve().parents[2] / "docs" / "openapi.json"
REGENERATE = "PYTHONPATH=src python scripts/dump_openapi.py docs/openapi.json"


def test_openapi_dump_matches_committed_contract(config, fake_client, make_release):
    app = create_app(config=config, client=fake_client, release_dir=make_release())
    live = json.loads(json.dumps(app.openapi()))
    if not OPENAPI_PATH.exists():
        pytest.fail(f"{OPENAPI_PATH} is missing; generate it with: {REGENERATE}")
    committed = json.loads(OPENAPI_PATH.read_text(encoding="utf-8"))
    assert live == committed, f"docs/openapi.json is stale; regenerate it with: {REGENERATE}"
