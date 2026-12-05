# cyber_life — agent core

Dialogue system grounded in historical sources: users hold continuous conversations with
the simulated persona of a historical figure. **Current state: Part 2 (agent core) only**
— persona prefix, context budgeting, session flow, user memory, DeepSeek client, output
policy. The HTTP layer (Part 1), source adapters and character content (Part 3), and
playthroughs are not implemented yet; see `AGENTS.md` for the split and
`docs/agent-core-seams.md` for the core's binding seam contract.

## Requirements

System packages from pacman (extra repo) — versions verified on this machine, see
`requirements.txt`. Do **not** pip-install these; pacman owns them.

| Package | pacman name | Verified |
|---|---|---|
| Python | `python` | 3.14.10 |
| openai SDK | `python-openai` | 3.14.1 |
| pydantic | `python-pydantic` | 2.14.4 |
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

## Commands

```bash
python -m pytest            # 104 tests, no network — the model client is always faked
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
