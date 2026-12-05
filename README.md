# cyber_life — agent core

Dialogue system grounded in historical sources: users hold continuous conversations with
the simulated persona of a historical figure. **Current state: Part 2 (agent core) and
the Part 1 HTTP layer** — persona prefix, context budgeting, session flow, user memory,
DeepSeek client, output policy, and the `/api/v1` JSON API with a static page. Source
adapters and character content (Part 3), and playthroughs are not implemented yet; see
`AGENTS.md` for the split, `docs/agent-core-seams.md` for the core's binding seam
contract, and `docs/http-seams.md` for the HTTP layer's.

## Requirements

System packages from pacman (extra repo) — versions verified on this machine, see
`requirements.txt`. Do **not** pip-install these; pacman owns them.

| Package | pacman name | Verified |
|---|---|---|
| Python | `python` | 3.14.10 |
| openai SDK | `python-openai` | 3.14.1 |
| pydantic | `python-pydantic` | 2.14.4 |
| FastAPI | `python-fastapi` | 0.165.0 |
| uvicorn | `uvicorn` | 0.54.0 |
| httpx | `python-httpx` | 0.29.0 |
| pytest | `python-pytest` | 9.2.0 |
| mypy | `mypy` | 2.4.0 |
| ruff | `ruff` | 0.17.6 |

SQLite FTS5 with the trigram tokenizer is verified working on this machine
(SQLite 3.54.1), including Chinese substring recall — no extra tokenizer package is
needed. `python-jieba` (extra) remains a fallback if real-data comparison says so.

## Configuration (environment)

Required — missing or invalid values abort startup, listing every problem:

| Variable | Meaning |
|---|---|
| `CYBERLIFE_DB` | SQLite database path (e.g. `data/agent.db`) |
| `DEEPSEEK_API_KEY` | DeepSeek API key |
| `DEEPSEEK_BASE_URL` | e.g. `https://api.deepseek.com` |
| `DEEPSEEK_MODEL` | e.g. `deepseek-chat` |
| `CYBERLIFE_CONTEXT_TOKENS` | model context limit in tokens |
| `CYBERLIFE_MAX_OUTPUT_TOKENS` | reserved output budget (≤ context) |
| `CYBERLIFE_SUMMARY_THRESHOLD_TURNS` | unsummarized turns before a summary runs |
| `CYBERLIFE_MEMORY_RECALL_CAP` | max memory rows injected per turn |
| `CYBERLIFE_RELEASE_DIR` | character release directory (required by the HTTP layer only; `load_config` does not read it) |

Optional: `CYBERLIFE_REQUEST_TIMEOUT_S` (60), `CYBERLIFE_MAX_RETRIES` (2),
`CYBERLIFE_SAFETY_MARGIN_TOKENS` (1024), `CYBERLIFE_ESTIMATED_CHARS_PER_TOKEN` (2.5).
The char-per-token number is an honest estimate used only to trigger summarization and
budget drops — real usage always comes from the API response; it never guarantees limits.

## Usage

```python
from pathlib import Path
from agent import AgentCore, ModernMaterial, load_config
from agent.characters import load_release
from agent.store import Store

config = load_config()                      # reads the environment, fails fast
core = AgentCore(config, client, Store(Path(config.db_path)), load_release(Path("release/")))
session = core.create_session("user-1")
result = core.chat(session.session_id, "user-1", "苏轼在杭州做过什么官？")
print(result.answer, result.citations)

# Modern commentary requires dated, user-provided material; the answer is then
# enforced to carry the 【模拟观点】 label (OutputPolicyViolation otherwise).
material = ModernMaterial(
    title="新闻", url="https://example.com/n",
    retrieved_at="2026-06-01T08:00:00+00:00", text="……",
)
```

`client` is anything satisfying `agent.model_client.ModelClient` — the real
`DeepSeekClient(config)` or a fake in tests. Memory candidates proposed from explicit
user statements ("请记住…") surface in `ChatResult.memory_candidates` and are injected
only after `confirm_memory`; `withdraw_memory` excludes a row from every later recall.
Single-user assumption (v1): `user_id` is caller-supplied and only checked for
ownership; real authentication belongs to Part 1.

## HTTP layer

```bash
PYTHONPATH=src uvicorn api.app:create_app --factory --host 127.0.0.1 --port 8000
```

Serves the JSON API under `/api/v1` and the static page at `/`
(`src/api/static/index.html`). Startup fails fast when the configuration above or
`CYBERLIFE_RELEASE_DIR` is missing. v1 has no authentication: bind it to loopback.

| Method / path | Purpose |
|---|---|
| `POST /api/v1/sessions` | open a session (`{user_id}` → 201) |
| `GET /api/v1/sessions/{sid}?user_id=` | one session (404 unknown, 403 other user) |
| `POST /api/v1/sessions/{sid}/chat` | one turn, optional dated `modern_material` |
| `GET /api/v1/sessions/{sid}/turns?user_id=` | stored turns with parsed citations |
| `GET /api/v1/users/{uid}/memories?status=&character_id=` | memory rows |
| `POST /api/v1/memories/{mid}/confirm` / `withdraw` | memory lifecycle (`{user_id}`) |
| `GET /api/v1/health` | liveness with character id and persona version |

Typed agent errors map to HTTP: `SessionNotFound`/`MemoryNotFound` → 404,
`UserMismatch`/`CharacterMismatch` → 403, `OutputPolicyViolation` → 422
`{detail: "output_policy", violations}`, `ContextBudgetError` → 413,
`ModelTimeout`/`ModelUnavailable` → 503, `ModelRejected`/`ModelError` → 502, invalid
modern material → 422.

The OpenAPI document is committed; regenerate it after any route or schema change:

```bash
PYTHONPATH=src python scripts/dump_openapi.py docs/openapi.json
```

`tests/api/test_openapi_drift.py` fails when the committed file and the app diverge.

## Commands

```bash
python -m pytest            # full suite, no network — the model client is always faked
ruff check .                # lint
ruff format .               # format
mypy                        # strict on src/, relaxed def-annotations on listed test modules
```

Note: this mypy build matches per-module `[[tool.mypy.overrides]]` exactly — register a
new test module by name in `pyproject.toml` or mypy will apply the strict flag to it.

## Data

`CYBERLIFE_DB` is a single SQLite file (WAL, foreign keys on): `sessions`, `turns`,
`memories` (+ FTS5 trigram index with sync triggers), `summaries`, ordered migrations in
`src/agent/store/migrations/`. All SQL lives under `src/agent/store/`; rows cross seams
only as frozen dataclasses. `data/` is gitignored — local databases never enter the repo.
