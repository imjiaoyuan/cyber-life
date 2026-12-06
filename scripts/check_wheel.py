"""Check a built wheel's resources and boot its app outside the source tree.

Run from the repository root after building a wheel:

    python scripts/check_wheel.py dist/*.whl

Only a temporary database and the supplied local-integration character draft are used.
The model is a mock: no real key, network model call, or production database is needed.
"""

import argparse
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

_REQUIRED_FILES = frozenset(
    {
        "agent/store/migrations/001_init.sql",
        "agent/store/migrations/002_session_topic.sql",
        "api/static/index.html",
        "api/static/archive.css",
        "api/static/dialogue.css",
        "api/static/dialogue.js",
        "api/static/reviewer-topic.json",
    }
)

# -I ignores PYTHONPATH and the checkout. Importing the unpacked wheel explicitly
# prevents the source tree from hiding missing modules or missing package data.
_SMOKE_CODE = """
import sys
from pathlib import Path
from unittest.mock import Mock

installed = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(installed))

import agent
import api
from fastapi.testclient import TestClient
from agent import AgentConfig
from agent.model_client import ModelClient
from api.app import create_app

assert Path(agent.__file__).resolve().is_relative_to(installed)
assert Path(api.__file__).resolve().is_relative_to(installed)
client = Mock(spec=ModelClient)
config = AgentConfig(
    api_key="offline-wheel-check",
    base_url="http://127.0.0.1:9",
    model="fake-model",
    context_limit_tokens=8192,
    max_output_tokens=1024,
    db_path=Path.cwd() / "wheel-check.db",
    summary_threshold_turns=20,
    memory_recall_cap=3,
)
app = create_app(config=config, client=client, release_dir=Path(sys.argv[2]))
try:
    with TestClient(app, base_url="http://localhost", client=("127.0.0.1", 50000)) as http:
        health = http.get("/api/v1/health")
        assert health.status_code == 200
        assert health.json()["character_id"] == "adam-smith"
        assert http.get("/").status_code == 200
        for name in ("archive.css", "dialogue.css", "dialogue.js", "reviewer-topic.json"):
            response = http.get("/static/" + name)
            assert response.status_code == 200
            assert response.content
    client.complete.assert_not_called()
finally:
    app.state.store.close()
"""


def check_wheel(wheel: Path, release_dir: Path) -> None:
    """Validate resources and start an isolated, mock-backed app from one wheel."""
    with tempfile.TemporaryDirectory(prefix="cyberlife-wheel-") as temporary:
        root = Path(temporary).resolve()
        installed = root / "installed"
        with zipfile.ZipFile(wheel) as archive:
            missing = _REQUIRED_FILES - set(archive.namelist())
            if missing:
                raise ValueError(f"wheel is missing required resources: {sorted(missing)}")
            for member in archive.namelist():
                if not (installed / member).resolve().is_relative_to(installed):
                    raise ValueError(f"unsafe wheel member: {member}")
            archive.extractall(installed)
        subprocess.run(
            [sys.executable, "-I", "-c", _SMOKE_CODE, str(installed), str(release_dir.resolve())],
            cwd=root,
            check=True,
            timeout=60,
        )


def main(argv: list[str] | None = None) -> int:
    """Check one wheel passed on the command line; failures return a nonzero exit."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path, help="one wheel built from this checkout")
    args = parser.parse_args(argv)
    release_dir = Path(__file__).resolve().parents[1] / "characters" / "adam-smith"
    check_wheel(args.wheel, release_dir)
    sys.stdout.write("wheel resources and isolated app startup passed\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
