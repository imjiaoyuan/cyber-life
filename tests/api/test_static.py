"""Static UI regression: assets are same-origin, served by the app, and CSP-safe.

No browser is started here; these checks fail fast if the app stops serving the UI
files, if the UI grows a remote font/script dependency, or if an old demo product's
API calls reappear in the client.
"""

import re
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api.app import create_app

STATIC_DIR = Path(__file__).resolve().parents[2] / "src" / "api" / "static"
UI_ASSETS = {
    "archive.css": "text/css",
    "dialogue.css": "text/css",
    "dialogue.js": "javascript",
}
BANNED_CLIENT_CALLS = ("/api/analyze", "/api/missions", "/api/shop")


@pytest.fixture
def http(config, fake_client, make_release) -> Iterator[TestClient]:
    app = create_app(config=config, client=fake_client, release_dir=make_release())
    with TestClient(app, base_url="http://localhost", client=("127.0.0.1", 50000)) as client:
        yield client


def test_root_serves_the_ui_and_static_assets(http: TestClient) -> None:
    root = http.get("/")
    assert root.status_code == 200
    assert root.headers["content-type"].startswith("text/html")
    html = root.text
    for name in UI_ASSETS:
        assert f"/static/{name}" in html

    for name, content_type in UI_ASSETS.items():
        response = http.get(f"/static/{name}")
        assert response.status_code == 200
        assert content_type in response.headers["content-type"]


def test_ui_has_no_remote_font_or_script_dependencies() -> None:
    html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    links = re.findall(r'<link[^>]+href="([^"]+)"', html, re.IGNORECASE)
    scripts = re.findall(r'<script[^>]+src="([^"]+)"', html, re.IGNORECASE)
    assert set(links) == {"/static/archive.css", "/static/dialogue.css"}
    assert scripts == ["/static/dialogue.js"]
    for reference in links + scripts:
        assert reference.startswith("/static/"), f"remote asset reference: {reference}"

    for name in ("archive.css", "dialogue.css"):
        css = (STATIC_DIR / name).read_text(encoding="utf-8")
        assert "@import" not in css.lower()
        assert not re.search(r"url\(\s*['\"]?https?://", css, re.IGNORECASE)


def test_ui_does_not_call_the_old_demo_product_api() -> None:
    client_js = (STATIC_DIR / "dialogue.js").read_text(encoding="utf-8")
    for banned in BANNED_CLIENT_CALLS:
        assert banned not in client_js


def test_security_headers_are_scoped_without_breaking_docs(http: TestClient) -> None:
    api = http.get("/api/v1/health")
    assert api.headers["cache-control"] == "no-store"
    assert api.headers["referrer-policy"] == "no-referrer"

    page = http.get("/")
    assert page.headers["cache-control"] == "no-store"
    assert page.headers["referrer-policy"] == "no-referrer"
    assert "default-src 'self'" in page.headers["content-security-policy"]
    assert "script-src 'self'" in page.headers["content-security-policy"]

    asset = http.get("/static/dialogue.js")
    assert asset.headers["referrer-policy"] == "no-referrer"
    assert "default-src 'self'" in asset.headers["content-security-policy"]

    docs = http.get("/docs")
    assert docs.status_code == 200
    # Swagger UI loads its assets from a CDN; a strict CSP here would break it.
    assert "content-security-policy" not in docs.headers
