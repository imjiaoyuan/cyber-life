# Cyber Life — 当历史人物上知乎

A source-grounded historical-persona dialogue system with an archive-style web interface, a FastAPI `/api/v1` API, and the existing DeepSeek agent core. The uploaded design in `出海灵光发现师-前端+后端.zip` is integrated as a visual foundation, **not as a second backend or a source of historical evidence**.

**Runnable scope:** manually provided, authorized topic snapshots; one loaded character release; persistent conversations; source identifiers; explicit memory review. The browser can reopen its sessions after a reload. All generated content remains inside the product and is labeled as AI simulation.

[知乎黑客松产品说明计划书](docs/zhihu-hackathon.md) · [评委体验部署与验收](docs/reviewer-demo.md)

**Not implemented:** automatic Zhihu import or live search, reviewed production character packages, character switching, multiplayer authentication, validated playthrough events, follow-up posts, closing chronicles, provenance-aware selective memory erasure, or complete data deletion. The upload's overseas-analysis rules, mock search, scripted dual-agent theatre, shop, and points are not wired into the application. See [integration decisions and usage](docs/ui-integration.md), `AGENTS.md` for ownership, and `docs/http-seams.md` for the HTTP contract.

## Character research drafts

The repository now includes three **local-integration drafts**, all at persona version `0.1.0`:

| Character | Simulated period | Package |
|---|---|---|
| Adam Smith / 亚当·斯密 | 1776, after the first edition of *The Wealth of Nations* | `characters/adam-smith/` |
| Mary Wollstonecraft / 玛丽·沃斯通克拉夫特 | 1792, *A Vindication of the Rights of Woman* | `characters/mary-wollstonecraft/` |
| Frederick Douglass / 弗雷德里克·道格拉斯 | July 1852, Rochester address | `characters/frederick-douglass/` |

Research, pending evidence cards, and review records are under `research/<character_id>/`; the shared research workflow and roster are in `skills/nvwa/`. **These are not reviewed production releases.** Loading/schema/checksum tests establish compatibility only, not historical accuracy, permissions, or persona quality. Independent human review, live-model evaluation, and publication approval remain pending.

For an explicitly authorized local test, point `CYBERLIFE_RELEASE_DIR` at one of these directories using the existing configuration, restart the service, and create a new session. There is still only one loaded character per process, with no automatic selection or activation of these drafts. A separate disposable `CYBERLIFE_DB` is recommended for each local test. Do not use real private data. See [branch integration record](docs/branch-integration.md) for provenance and verification.

## Requirements

Local system packages from pacman (extra repo) — versions verified on this machine, see
`requirements.txt`. Do **not** pip-install these into system Python; pacman owns them.
GitHub CI uses a separate disposable virtual environment and `requirements-ci.txt`.

| Package | pacman name | Verified |
|---|---|---|
| Python | `python` | 3.14.10 |
| openai SDK | `python-openai` | 3.15.0 |
| pydantic | `python-pydantic` | 2.14.4 |
| FastAPI | `python-fastapi` | 0.165.1 |
| uvicorn | `uvicorn` | 0.54.0 |
| httpx | `python-httpx` | 0.29.0 |
| httpx2 (current SDK/TestClient tests) | `python-httpx2` | 2.13.1 |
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

config = load_config()  # reads the environment, fails fast
core = AgentCore(config, client, Store(Path(config.db_path)), load_release(Path("release/")))
session = core.create_session("user-1")
result = core.chat(session.session_id, "user-1", "苏轼在杭州做过什么官？")
print(result.answer, result.citations)

# Modern commentary requires dated, user-provided material; the answer is then
# enforced to carry the 【模拟观点】 label (OutputPolicyViolation otherwise).
material = ModernMaterial(
    title="新闻",
    url="https://example.com/n",
    retrieved_at="2026-06-01T08:00:00+00:00",
    text="……",
)
```

`client` is anything satisfying `agent.model_client.ModelClient` — the real
`DeepSeekClient(config)` or a fake in tests. Memory candidates proposed from explicit
user statements ("请记住…") surface in `ChatResult.memory_candidates` and are injected
only after `confirm_memory`. Withdrawal is irreversible for that record: reconfirming it returns HTTP 409; explicitly submit a new statement to create a new candidate. Repeating withdrawal is idempotent and preserves the original cutoff.
The loopback developer mode retains caller-supplied `user_id` values. The HTTPS reviewer mode verifies the account and uses the server-assigned identity for every owner-scoped operation.

## HTTP layer

```bash
PYTHONPATH=src uvicorn api.app:create_app --factory --host 127.0.0.1 --port 8000
```

Serves the JSON API under `/api/v1`, the archive UI at `/` (`src/api/static/index.html`), and same-origin assets under `/static`. No frontend build, CDN, external fonts, or Node runtime is required. Without reviewer configuration, the app accepts only loopback requests. To serve evaluators, follow [reviewer setup](docs/reviewer-demo.md) for HTTPS, separate accounts, a disposable database, and an explicitly approved manifest.

In the browser, enter the source title, original URL, type, attribution, acquisition time, and authorized summary. A specific answer requires its author's name and own URL. Confirm permission to store the snapshot and send it to the configured model, then create a session and send a comment. The snapshot remains fixed and is included as separate user-provided modern material on every turn. Creating a session alone does not call the model. Reloading restores the browser's active session; “新建话题会话” starts independently without copying old turns.

**Existing databases:** back up and verify the SQLite database before the first startup with migration 002; rollback requires restoring that backup. See `docs/ui-integration.md`. Tests use temporary databases only.

**Long-session continuity:** valid stored summary batches are reinjected in order as required context, alongside recent eligible turns. If required summaries and material cannot fit the estimated budget, the request fails explicitly rather than silently dropping summaries. Summaries remain model-generated and lossy; this is not unlimited or exact memory.

**Conservative withdrawal boundary:** without fine-grained derived-data provenance, withdrawing a memory stops automatic reuse of pre-withdrawal turns, affected summaries, and old memory records for that user and character across sessions. Other users and characters are unaffected; new dialogue can accumulate normally. This deliberately sacrifices historical context to avoid reinjecting withdrawn information through assistant paraphrases or summaries. Stored history remains viewable and is not physically erased. Pinned topics, explicitly resubmitted material, and requests already in flight are not revoked by this operation; do not include sensitive data in topics. This prototype does not guarantee concurrent withdrawal cancels an already-running model request.

| Method / path | Purpose |
|---|---|
| `POST /api/v1/sessions` | open a session (`{user_id, topic?}` → 201); topic is an immutable authorized snapshot |
| `GET /api/v1/sessions/{sid}?user_id=` | one session (404 unknown, 403 other user) |
| `POST /api/v1/sessions/{sid}/chat` | one turn, optional dated `modern_material` |
| `GET /api/v1/sessions/{sid}/turns?user_id=` | stored turns with parsed citations |
| `GET /api/v1/users/{uid}/memories?status=&character_id=` | memory rows |
| `POST /api/v1/memories/{mid}/confirm` / `withdraw` | memory lifecycle (`{user_id}`) |
| `GET /api/v1/health` | liveness with character id and persona version |
| `GET /api/v1/character` | public metadata for the loaded release (name, version, period, knowledge boundary) |
| `GET /api/v1/viewer` | server-assigned reviewer identity or null for a loopback visitor |

`citations` identifies material actually supplied to the model after budgeting: evidence claim IDs, `topic:<url>`, and `modern:<url>`. It does not prove that each generated claim is supported or individually verified; memories and summaries are not public evidence citations. Per-turn modern material is not stored as a versioned snapshot, unlike pinned topics.

Typed agent errors map to HTTP: `MemoryStateConflict` → 409; `SessionNotFound`/`MemoryNotFound` → 404,
`UserMismatch`/`CharacterMismatch` → 403, `OutputPolicyViolation` → 422
`{detail: "output_policy", violations}`, `ContextBudgetError` → 413,
`ModelTimeout`/`ModelUnavailable` → 503, `ModelRejected`/`ModelError` → 502, invalid
modern material → 422. Reviewer requests require valid credentials (401), and the model-call guard returns 429 when the applicable limit is reached.

The OpenAPI document is committed; regenerate it after any route or schema change:

```bash
PYTHONPATH=src python scripts/dump_openapi.py docs/openapi.json
```

`tests/api/test_openapi_drift.py` fails when the committed file and the app diverge.

## Continuous integration

The workflow definition is `.github/workflows/ci.yml`. Once pushed to GitHub, it runs on pushes to `main`, pull requests, and manual dispatch. The `Python 3.14 checks` job validates dependencies, ruff lint/formatting, mypy, JavaScript syntax, the complete offline pytest suite (including OpenAPI drift and character-package checks), and wheel resources/startup outside the source tree.

CI needs no model keys, live services, production database, or deployment credentials. It has read-only repository permissions, does not persist checkout credentials, and uses official Actions pinned to commit SHAs. It does not deploy or publish character drafts. A workflow file alone is not a passing GitHub run or a branch-protection rule; check the Actions results after pushing. See [CI reference and verification](docs/ci.md).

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

`CYBERLIFE_DB` is a single SQLite file (WAL, foreign keys on): `sessions`, `session_topics`, `turns`, `memories` (+ FTS5 trigram index with sync triggers), and `summaries`, with ordered migrations in `src/agent/store/migrations/`. SQL stays in repository modules; typed objects cross layer boundaries. `data/` is gitignored — local databases never enter the repo.

Browser storage contains an identity-specific index of session IDs. Reviewer access is checked by the server on each request. Material and dialogue persist server-side, and relevant content is sent to the configured external model on dialogue requests. Withdrawing memory is not physical deletion of turns, topics, logs, backups, or provider-side data. This version has no complete deletion workflow; use dedicated demo data.
