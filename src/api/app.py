"""HTTP composition root.

Local development is loopback-only. The opt-in reviewer demo authenticates
individual accounts over HTTPS and scopes access to their server-issued IDs.

Composition-root exception (docs/http-seams.md): this module may import
``agent.model_client``, ``agent.store``, and ``agent.characters`` to wire
``AgentCore`` once with constructor injection. Routes never import those internals;
they read ``app.state.core`` (plus the read-only store and manifest the facade does
not expose for listings and health). Logs carry ids and counts only, never message
text and never keys.
"""

import os
from collections.abc import Awaitable, Callable
from dataclasses import replace
from ipaddress import ip_address
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from agent import AgentConfig, AgentCore, load_config
from agent.characters import load_release
from agent.log import get_logger
from agent.model_client import DeepSeekClient, ModelClient
from agent.store.schema import Store

from .errors import OutputPolicyError
from .review import ReviewModelClient, load_review_settings, review_actor
from .routes import router

__all__ = ["create_app"]

logger = get_logger(__name__)

_STATIC_DIR = Path(__file__).parent / "static"
_STATIC_INDEX = _STATIC_DIR / "index.html"

# Applied only to the same-origin UI. The Swagger/ReDoc pages load their assets from
# a CDN, so a strict CSP there would break /docs; they are deliberately excluded.
_CSP = (
    "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
    "connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
)


def _is_static_ui(path: str) -> bool:
    return path in ("/", "/index.html") or path.startswith("/static/")


def _loopback_only(request: Request) -> bool:
    try:
        client = request.client
        if client is None or not ip_address(client.host).is_loopback:
            return False
        host = request.url.hostname
        return host == "localhost" or (host is not None and ip_address(host).is_loopback)
    except ValueError:
        return False


async def _handle_output_policy(request: Request, exc: Exception) -> JSONResponse:
    """Emit the violation codes the default HTTPException handler cannot carry."""
    if not isinstance(exc, OutputPolicyError):
        raise exc
    logger.warning("output policy violation count=%d", len(exc.violations))
    return JSONResponse(
        status_code=422,
        content={"detail": "output_policy", "violations": exc.violations},
    )


def create_app(
    *,
    config: AgentConfig | None = None,
    client: ModelClient | None = None,
    release_dir: Path | None = None,
) -> FastAPI:
    """Wire the store, character release, and agent core once; return the app."""
    config = config or load_config()
    if release_dir is None:
        raw = os.environ.get("CYBERLIFE_RELEASE_DIR")
        if raw is None or not raw.strip():
            raise RuntimeError("missing required env CYBERLIFE_RELEASE_DIR")
        release_dir = Path(raw)

    review = load_review_settings()
    manifest = load_release(
        release_dir,
        expected_manifest_sha256=None if review is None else review.manifest_sha256,
    )
    store = Store(Path(config.db_path))
    provider_config = config if review is None else replace(config, max_retries=0)
    model_client: ModelClient = client if client is not None else DeepSeekClient(provider_config)
    if review is not None:
        model_client = ReviewModelClient(model_client, review)
    core = AgentCore(config, model_client, store, manifest)

    app = FastAPI(
        title="cyber-life",
        version="0.0.1",
        # FastAPI 0.165.1's native telemetry passes get_logger() positional args that
        # opentelemetry-api 1.46 made keyword-only, so every request raised TypeError.
        # This app uses no OpenTelemetry: disable the unused feature explicitly rather
        # than patching site-packages or swallowing request errors.
        telemetry={"tracing": False, "metrics": False, "logs": False},
    )
    app.state.core = core
    app.state.store = store
    app.state.manifest = manifest
    app.add_exception_handler(OutputPolicyError, _handle_output_policy)

    @app.middleware("http")
    async def authorize_request(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if review is None:
            if not _loopback_only(request):
                return JSONResponse({"detail": "local_access_only"}, status_code=403)
            return await call_next(request)
        if request.url.scheme != "https":
            return JSONResponse({"detail": "review_requires_https"}, status_code=403)
        actor = review.authenticate(request.headers.get("authorization", ""))
        if actor is None:
            return JSONResponse(
                {"detail": "review_login_required"},
                status_code=401,
                headers={"WWW-Authenticate": 'Basic realm="Cyber Life Review"'},
            )
        origin = request.headers.get("origin")
        if request.method == "POST" and origin is not None:
            if origin != f"{request.url.scheme}://{request.url.netloc}":
                return JSONResponse({"detail": "review_origin_mismatch"}, status_code=403)
        token = review_actor.set(actor)
        try:
            return await call_next(request)
        finally:
            review_actor.reset(token)

    @app.middleware("http")
    async def security_headers(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        path = request.url.path
        response.headers["Referrer-Policy"] = "no-referrer"
        if _is_static_ui(path):
            response.headers["Content-Security-Policy"] = _CSP
            response.headers["Cache-Control"] = "no-store"
        elif path.startswith("/api/") or review is not None:
            response.headers["Cache-Control"] = "no-store"
        return response

    app.include_router(router)
    app.mount("/static", StaticFiles(directory=_STATIC_DIR), name="static")

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(_STATIC_INDEX)

    logger.info(
        "app wired character=%s persona_version=%s", manifest.character_id, manifest.persona_version
    )
    return app
