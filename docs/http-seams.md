# HTTP layer seams (Part 1 implementation contract)

Binding spec for the HTTP layer. Scope: `src/contracts/api.py`, `src/api/`,
`scripts/dump_openapi.py`, `tests/api/`, `docs/openapi.json`, `pyproject.toml` (mypy
test-module registration only), `requirements.txt`, `README.md` (HTTP section).

Import direction is `api → agent → contracts`. Routes never touch agent internals; the
ONE sanctioned exception is the composition root (`create_app`), which may import
`agent.model_client.DeepSeekClient`, `agent.store.Store`, `agent.characters.load_release`
to wire `AgentCore` by constructor injection. Routes only see the `agent` package root.

## Endpoints (JSON, prefix `/api/v1`; GET / serves the static page)

| Method/Path | In | Out | Errors |
|---|---|---|---|
| POST `/api/v1/sessions` | `{user_id}` | 201 `SessionOut` | 422 validation |
| GET `/api/v1/sessions/{sid}?user_id=` | query | 200 `SessionOut` | 404 / 403 |
| POST `/api/v1/sessions/{sid}/chat` | `ChatRequest` | 200 `ChatOut` | see mapping |
| GET `/api/v1/sessions/{sid}/turns?user_id=` | query | 200 `[TurnOut]` | 404 / 403 |
| GET `/api/v1/users/{uid}/memories?status=&character_id=` | query | 200 `[MemoryOut]` | — |
| POST `/api/v1/memories/{mid}/confirm` | `{user_id}` | 200 `MemoryOut` | 404 / 403 |
| POST `/api/v1/memories/{mid}/withdraw` | `{user_id}` | 200 `MemoryOut` | 404 / 403 |
| GET `/api/v1/health` | — | `{status, character_id, persona_version}` | — |
| GET `/` | — | static `src/api/static/index.html` | — |

Error mapping (typed exception → HTTP): `SessionNotFound`→404; `UserMismatch` /
`CharacterMismatch`→403; `OutputPolicyViolation`→422 with `{detail: "output_policy",
violations: [...]}`; `ContextBudgetError`→413; `ModelTimeout` / `ModelUnavailable`→503;
`ModelRejected` / `ModelError`→502; `ModernMaterial` construction errors
(`ValueError` / `UntrustedContentError`)→422. Errors return
`{"detail": string}` or `{"detail": "output_policy", "violations": [...]}`.

## Schemas (`src/contracts/api.py`, Part 1-owned artifact)

Pydantic v2 models, `extra="forbid"`, all fields typed:

- `SessionCreate {user_id: str (1..128)}`, `SessionOut {session_id, character_id,
  character_version, user_id, created_at}` (`model_config = ConfigDict(from_attributes=True)`).
- `ModernMaterialIn {title: str (1..200), url: str (http/https), retrieved_at: str
  (ISO-8601), text: str (1..20000)}`, `ChatRequest {user_id: str, text: str (1..8000),
  modern_material: ModernMaterialIn | None = None}`.
- `MemoryOut {memory_id, user_id, character_id, scope, content, status, created_at,
  decided_at: str | None, expires_at: str | None}` (from_attributes).
- `ChatOut {session_id, turn_id, answer, citations: list[str],
  memory_candidates: list[MemoryOut], prompt_tokens: int, completion_tokens: int}`.
- `TurnOut {turn_id, role, text, citations: list[str], prompt_tokens: int | None,
  completion_tokens: int | None, model: str | None, created_at}`.
- `MemoryAction {user_id: str}`.

Turn `citation_ids` (JSON list string on the row) is parsed to `citations: list[str]`.
Route converts `facade.ModernMaterial` from `ModernMaterialIn`; construction errors are
caught at the boundary and mapped to 422.

## App factory (`src/api/app.py`)

```python
def create_app(*, config: AgentConfig | None = None, client: ModelClient | None = None,
               release_dir: Path | None = None) -> FastAPI
```

- `config = config or load_config()`; `release_dir = release_dir or
  Path(os.environ["CYBERLIFE_RELEASE_DIR"])` — missing env → `RuntimeError` naming the
  variable (fail fast, never a default release). The optional kwargs exist purely so
  tests can inject fakes without patching the environment.
- Wires `DeepSeekClient`, `Store(Path(config.db_path))`, `load_release(release_dir)`,
  `AgentCore(...)` once at startup; stores it on `app.state.core`. `AgentCore.__init__`
  already applies migrations idempotently.
- Mounts the static page at `/` (plain `FileResponse` from `src/api/static/index.html`).
- No auth (v1 single-user assumption, documented in the module docstring); no CORS
  (same origin); logs carry ids and counts only, never message text or keys.

## Static page (`src/api/static/index.html`)

Single self-contained file (no build step): session creation on load, chat thread with
role styling, citation chips, memory candidates rendered with 确认/撤回 buttons calling
the memory endpoints, an optional collapsible 现代素材 form (title/url/retrieved_at/text)
attached to the next message. UI text in Chinese; state in memory only (no
localStorage persistence of chat).

## OpenAPI contract

- `scripts/dump_openapi.py [output]` — writes `json.dumps(app.openapi(),
  ensure_ascii=False, indent=2)` to the given path (default `docs/openapi.json`);
  explicit paths, `-h` usage text.
- `docs/openapi.json` is committed; `tests/api/test_openapi_drift.py` regenerates the
  schema in-process and fails on any divergence from the committed file (byte-equal
  after `json.loads` normalization).

## Tests (`tests/api/`)

- `test_api.py`: TestClient over `create_app(config=..., client=FakeModelClient(),
  release_dir=...)` with tmp paths; cover the happy chat flow (200 shape), session
  create/list turns, memory confirm/withdraw + user mismatch (403), unknown session
  (404), simulation-label violation (422 `output_policy`), model failure (503), modern
  material validation (422), health. Reuse `FakeModelClient` from `tests/conftest.py`.
- `test_openapi_drift.py`: as above.
- No network anywhere; no real keys.

## Shared-file edits (only these, only where named)

- `pyproject.toml` (tests writer): append `test_api` and `test_openapi_drift` to the
  mypy per-module override list (this mypy build matches module names exactly; see the
  comment there). Do not touch other keys.
- `requirements.txt` (tests writer): add `fastapi==0.165.0` and `uvicorn==0.54.0`
  (pacman: `python-fastapi`, `uvicorn`).
- `README.md` (tests writer): HTTP section — run command
  `PYTHONPATH=src uvicorn api.app:create_app --factory --host 127.0.0.1 --port 8000`
  plus the required `CYBERLIFE_RELEASE_DIR` env row in the config table.

## Ground rules

Same as `docs/agent-core-seams.md`: typed public functions, no print, no bare except,
no broad exception swallowing, English comments, pydantic/fastapi/uvicorn are the only
new imports allowed. Verify with `python -m py_compile` and `ruff check` (fastapi may
be missing locally; import-time verification happens at integration).
