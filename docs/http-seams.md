# HTTP layer seams (Part 1 implementation contract)

Current HTTP reference. Scope: `src/contracts/api.py`, `src/contracts/topic.py`, `src/api/`, `scripts/dump_openapi.py`, `tests/api/`, `docs/openapi.json`, runtime dependency declarations, and the HTTP usage documentation. Agent persistence and context changes are owned by the agent core, not the routes.

Import direction is `api → agent → contracts`. The composition root (`create_app`) may import `agent.model_client.DeepSeekClient`, `agent.store.Store`, and `agent.characters.load_release` to wire `AgentCore` by constructor injection. Session and turn listings still use typed repositories; memory listing SQL and topic row mapping live in repositories, never routes. Topic creation and dialogue context selection go through the facade. See `docs/ui-integration.md` for the uploaded UI's integration boundaries.

## Endpoints (JSON, prefix `/api/v1`; GET / serves the static page)

| Method/Path | In | Out | Errors |
|---|---|---|---|
| POST `/api/v1/sessions` | `{user_id, topic?}` | 201 `SessionOut` including pinned `topic` or null | 422 validation / 413 required context too large |
| GET `/api/v1/sessions/{sid}?user_id=` | query | 200 `SessionOut` | 404 / 403 |
| POST `/api/v1/sessions/{sid}/chat` | `ChatRequest` | 200 `ChatOut` | see mapping |
| GET `/api/v1/sessions/{sid}/turns?user_id=` | query | 200 `[TurnOut]` | 404 / 403 |
| GET `/api/v1/users/{uid}/memories?status=&character_id=` | query | 200 `[MemoryOut]` | — |
| POST `/api/v1/memories/{mid}/confirm` | `{user_id}` | 200 `MemoryOut` | 404 / 403 / 409 withdrawn record |
| POST `/api/v1/memories/{mid}/withdraw` | `{user_id}` | 200 `MemoryOut` | 404 / 403 |
| GET `/api/v1/health` | — | `{status, character_id, persona_version}` | — |
| GET `/api/v1/character` | — | public `CharacterOut` for the loaded release | — |
| GET `/api/v1/viewer` | — | `ViewerOut` with authenticated review ID or null on loopback | 401 in reviewer mode without valid credentials |
| GET `/` | — | static `src/api/static/index.html` | — |
| GET `/static/{path}` | — | local CSS/JS assets | 404 |

Withdrawal is idempotent and irreversible for an individual memory record. Reconfirming a withdrawn record raises `MemoryStateConflict` (409); a newly submitted statement may create a new candidate. Withdrawal also limits automatic historical context across this user's sessions for the same character; see README for its conservative cutoff and storage limitations.

Error mapping (typed exception → HTTP): `MemoryStateConflict`→409; `SessionNotFound`→404; `UserMismatch` /
`CharacterMismatch`→403; `OutputPolicyViolation`→422 with `{detail: "output_policy",
violations: [...]}`; `ContextBudgetError`→413; `ModelTimeout` / `ModelUnavailable`→503;
`ModelRejected` / `ModelError`→502; `ModernMaterial` construction errors
(`ValueError` / `UntrustedContentError`)→422. Errors return
`{"detail": string}` or `{"detail": "output_policy", "violations": [...]}`.

## Schemas (`src/contracts/api.py`, Part 1-owned artifact)

Pydantic v2 models, `extra="forbid"`, all fields typed:

- `SessionCreate {user_id: str (1..128), topic: TopicMaterial | None = None}`, `SessionOut {session_id, character_id, character_version, user_id, created_at, topic: TopicMaterial | None = None}`. A topic is stored atomically with its session and cannot be edited in place.
- `TopicMaterial` is the shared immutable contract in `src/contracts/topic.py`: `{title (1..300), url (HTTP/S, max 2000), content_type (question/answer/article/other), author (optional, 1..300), retrieved_at (timezone-aware ISO-8601), text (1..20000), authorized (explicit true)}`. Answers require a nonblank author. This is user-provided modern material, never historical evidence.
- `CharacterOut` contains the loaded release's schema version, character ID, display name, language, persona version, simulated period, knowledge boundary, persona sections, and public evidence index. It does not invent a disputes field or expose private runtime state.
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
- `ViewerOut {user_id: str | None}`. In HTTPS reviewer mode the server validates a separate Basic account and rejects an inconsistent client `user_id`. All routes in that mode require authentication. Model attempts return 429 if the account, rolling minute, or process-wide limit is reached.

Turn `citation_ids` (JSON list string on the row) is parsed to `citations: list[str]`. These are identifiers of materials supplied to the model after budgeting, not verified claim-by-claim citations: evidence claim IDs, then `topic:<url>` and `modern:<url>` when present. Memories and summaries are excluded; user turns have an empty list. Pinned topics are stored snapshots; per-turn modern material is not stored as a versioned snapshot.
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
- Mounts the static page at `/` (`FileResponse`) and `src/api/static/` at `/static` (`StaticFiles`).
- No auth (v1 single-user assumption, documented in the module docstring); no CORS
  (same origin); logs carry ids and counts only, never message text or keys.

## Static page (`src/api/static/index.html`)

The archive UI uses `index.html`, the uploaded visual foundation `archive.css`, and new `dialogue.css` / `dialogue.js`. There is no frontend build step or external asset dependency. It loads public character metadata without creating a session or calling the model. Users explicitly create an authorized topic session, send comments, inspect source material and evidence identifiers, and review memory candidates. Only random visitor/session IDs persist in browser storage; material and transcripts are loaded from the server. Source and model text are rendered as plain text, never HTML.

The UI does not invoke the upload's `/api/analyze`, mission, shop, points, feedback, or configuration endpoints. It does not implement action/event commits or claim that the model's proposed actions happened. A topic is automatically supplied on subsequent turns; legacy sessions without a topic retain their original basic-dialogue behavior. Per-turn `modern_material` remains available through the API in addition to the pinned topic, with distinct labels.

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
- `test_static.py`: static delivery, local-only resources, and absence of legacy demo API calls.
- Topic coverage includes explicit authorization, answer attribution, timezone validation, persistence, ownership, character-version refusal, and isolation between sessions. Migration coverage uses temporary databases.
- No external service calls in the automated Python suite; no real keys.

## Shared artifacts

`pyproject.toml` declares runtime dependencies and registers new test modules for this machine's exact-module mypy overrides. `requirements.txt` records the verified system-package versions; it is not an instruction to overwrite pacman packages with pip. The README owns the startup command and environment reference. Cross-part contract changes require review by their consumers before release.

## Ground rules

Same as `docs/agent-core-seams.md`: typed public functions, no print, no bare except,
no broad exception swallowing, English comments, pydantic/fastapi/uvicorn are the only
new imports allowed. Verify with the offline pytest suite, ruff, mypy, and the OpenAPI drift test using the installed system dependencies.
