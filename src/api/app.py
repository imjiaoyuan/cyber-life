"""HTTP composition root.

v1 is single-user: there is no authentication or authorization layer, so every
``user_id`` is caller-supplied and only checked for ownership by the facade. Put a
real auth layer in front before exposing this app to more than one user.

Composition-root exception (docs/http-seams.md): this module may import
``agent.model_client``, ``agent.store``, and ``agent.characters`` to wire
``AgentCore`` once with constructor injection. Routes never import those internals;
they read ``app.state.core`` (plus the read-only store and manifest the facade does
not expose for listings and health). Logs carry ids and counts only, never message
text and never keys.
"""

import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse

from agent import AgentConfig, AgentCore, load_config
from agent.characters import load_release
from agent.log import get_logger
from agent.model_client import DeepSeekClient, ModelClient
from agent.store.schema import Store

from .errors import OutputPolicyError
from .routes import router

__all__ = ["create_app"]

logger = get_logger(__name__)

_STATIC_INDEX = Path(__file__).parent / "static" / "index.html"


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

    manifest = load_release(release_dir)
    store = Store(Path(config.db_path))
    model_client: ModelClient = client if client is not None else DeepSeekClient(config)
    core = AgentCore(config, model_client, store, manifest)

    app = FastAPI(title="cyber-life", version="0.0.1")
    app.state.core = core
    app.state.store = store
    app.state.manifest = manifest
    app.add_exception_handler(OutputPolicyError, _handle_output_policy)
    app.include_router(router)

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(_STATIC_INDEX)

    logger.info(
        "app wired character=%s persona_version=%s", manifest.character_id, manifest.persona_version
    )
    return app
