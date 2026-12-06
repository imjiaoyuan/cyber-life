# Agent core seams (Part 2 implementation contract)

Binding spec for the agent core implementation. Scope: `src/contracts/` and `src/agent/` only.
Out of scope: `src/api/` (Part 1), adapter implementations and `characters/` content (Part 3),
playthroughs (later Phase B). Import direction is `api → agent → contracts ← adapters`;
`contracts` imports nothing from `agent`. The only import surface other parts may use is
`agent/__init__.py`.

All code is synchronous (no asyncio). Dependencies: `openai`, `pydantic`, stdlib only.
SQLite comes from stdlib `sqlite3` with FTS5 (verified on this machine: trigram tokenizer,
Chinese substring match works on SQLite 3.54.1).

Timestamps are ISO-8601 UTC strings with offset (`datetime.now(timezone.utc).isoformat()`).
IDs are `uuid4().hex`. Public functions are type-annotated; no `print`; no bare `except`; no
broad `except Exception` that swallows; comments explain why, in English.

## src/contracts/adapters.py

```python
@dataclass(frozen=True)
class SourceHit:  # search result, never full text
    source_id: str
    title: str
    url: str
    license: str
    snippet: str
    accessed_at: str  # UTC iso string


@dataclass(frozen=True)
class SourceDocument:  # fetched full document
    source_id: str
    title: str
    url: str
    license: str
    accessed_at: str
    location: str  # citable location: page/paragraph/archive no.
    text: str


class SourceError(Exception): ...


class SourceUnavailable(SourceError): ...  # network/timeout/rate limit — never an empty list


class SourceNotFound(SourceError): ...


class SourceAdapter(Protocol):
    def search(self, query: str, *, limit: int = 5) -> list[SourceHit]: ...
    def fetch(self, source_id: str) -> SourceDocument: ...
```

## src/contracts/release.py

Manifest JSON shape (schema_version 2; placeholders below are illustrative, not a loadable release):

```json
{
  "schema_version": 2, "character_id": "slug-id", "display_name": "...", "language": "zh-CN",
  "persona_version": "1", 
  "simulated_period": {"label": "晚年年间的苏轼", "start": "1089", "end": "1101"},
  "knowledge_boundary": "...",
  "persona_sections": [{"key": "identity", "title": "...", "text": "...", "claim_ids": ["c1"]}],
  "evidence_index": [{"claim_id": "c1", "text": "...", "source_ref": "《…》p123",
                      "confidence": "high", "period": "1089-1101"}],
  "checksums": {"persona_sha256": "hex"}
}
```

- `MANIFEST_SCHEMA_VERSION = 2`; `SUPPORTED_SCHEMA_VERSIONS = {1, 2}` (loader accepts N and N-1).
- v1 lacks `language`; parse normalizes it to `language="zh-CN"`. Historical v1 sections may omit `claim_ids`; v2 sections must provide nonempty evidence references. These are explicit legacy compatibility rules, not general defaults.
- `confidence` ∈ {"high", "medium", "low"}. Empty `character_id`/`persona_sections` → error.
- `parse_manifest(obj: Mapping[str, Any]) -> CharacterManifest`: rejects unknown top-level and nested fields, duplicate section/claim identifiers, repeated or dangling evidence references, blank evidence text/source/period, and claim IDs using reserved `topic:`/`modern:` prefixes. Invalid types and structural problems are collected into `ManifestError`. `checksums` must contain string values; a supplied `persona_sha256` must be 64 lowercase hexadecimal characters. The loader requires that checksum and verifies the digest, still over concatenated persona section text only. These stricter validation rules may reject previously tolerated malformed v1/v2 packages; they do not establish human review, source licensing, full-manifest integrity, or release approval.
- Dataclasses (frozen): `SimulatedPeriod(label: str, start: str | None, end: str | None)`,
  `EvidenceRef(claim_id, text, source_ref, confidence, period)`,
  `PersonaSection(key, title, text, claim_ids: tuple[str, ...])`,
  `CharacterManifest(schema_version, character_id, display_name, language, persona_version,
  simulated_period, knowledge_boundary, persona_sections: tuple[PersonaSection, ...],
  evidence_index: tuple[EvidenceRef, ...], checksums: Mapping[str, str])`.
- `class ManifestError(Exception)`.

## src/agent/config.py

```python
@dataclass(frozen=True)
class AgentConfig:
    api_key: str; base_url: str; model: str
    request_timeout_s: float; max_retries: int
    context_limit_tokens: int; max_output_tokens: int; safety_margin_tokens: int
    estimated_chars_per_token: float        # honest estimate, only triggers work, never a guarantee
    db_path: Path
    summary_threshold_turns: int; memory_recall_cap: int

def load_config(env: Mapping[str, str] = os.environ) -> AgentConfig
class ConfigError(Exception)
```

`load_config` reads: `CYBERLIFE_DB`, `DEEPSEEK_API_KEY`, `DEEPSEEK_BASE_URL`,
`DEEPSEEK_MODEL`, `CYBERLIFE_CONTEXT_TOKENS`, `CYBERLIFE_MAX_OUTPUT_TOKENS`,
`CYBERLIFE_SUMMARY_THRESHOLD_TURNS`, `CYBERLIFE_MEMORY_RECALL_CAP`. Optional with typed
defaults: `CYBERLIFE_REQUEST_TIMEOUT_S` (60), `CYBERLIFE_MAX_RETRIES` (2),
`CYBERLIFE_SAFETY_MARGIN_TOKENS` (1024), `CYBERLIFE_ESTIMATED_CHARS_PER_TOKEN` (2.5).
Missing/empty required values and invalid numeric values all collect into ONE `ConfigError`
listing every problem — fail fast, never a silent default for required values.
`safety_margin_tokens < context_limit_tokens` and `max_output_tokens <= context_limit_tokens`
must hold or `ConfigError`.

## src/agent/log.py

`get_logger(name: str) -> logging.Logger`; `setup_logging(level: str = "INFO") -> None`
adds one StreamHandler (idempotent, ISO timestamps). No `print` anywhere in the project.

## src/agent/store/ — SQLite; ALL SQL lives here, nowhere else

`schema.py`:

- `utc_now_iso() -> str`.
- Frozen row dataclasses (fields mirror columns, timestamps as str):
  `SessionRow(session_id, character_id, character_version, user_id, created_at)`,
  `TurnRow(turn_id, session_id, role, text, citation_ids, prompt_tokens, completion_tokens,
  model, created_at)` (`role` ∈ {"user","assistant"}, `citation_ids` is a JSON list str),
  `MemoryRow(memory_id, user_id, character_id, scope, content, status, source_turn_id,
  created_at, decided_at, expires_at)` (`status` ∈ {"candidate","confirmed","withdrawn"},
  nullable fields may be None), `SummaryRow(summary_id, session_id, covers_turn_ids, text,
  model, created_at)` (`covers_turn_ids` JSON list str).
- `class Store`: `__init__(self, path: Path)` — `sqlite3.connect`, then
  `PRAGMA foreign_keys=ON`, `PRAGMA busy_timeout=5000`, `PRAGMA journal_mode=WAL`;
  context manager (`__enter__`/`__exit__` closing on exit); `close()`. Exposes `conn`.

`migrations.py`: `apply_migrations(store: Store) -> None`. Ordered list
`[(1, sql), ...]`, sql read from `migrations/001_init.sql` next to the module. Tracks
applied versions in `schema_migrations(version INTEGER PRIMARY KEY, applied_at TEXT)`;
idempotent; an applied version not in the list → `MigrationError`. On failure raise
`MigrationError` with the failed version and statement — never a silent partial schema.

`repos.py` — one place for row↔tuple mapping; repos take a `Store`:

- `SessionRepo.add(row) -> SessionRow` (generates id/created_at), `get(session_id) -> SessionRow | None`.
- `TurnRepo.add(row) -> TurnRow`, `list_for_session(session_id) -> list[TurnRow]` (chronological, rowid tie-break), `unsummarized(session_id, *, cutoff: datetime | None = None) -> list[TurnRow]` (eligible turns not covered by a trusted summary), `count(session_id) -> int`. History listing remains unfiltered; automatic context selection supplies the withdrawal cutoff.
- `MemoryRepo.add(row) -> MemoryRow`, `set_status(memory_id, status, *, decided_at) -> MemoryRow | None` (withdrawn is terminal, including concurrent updates), `get(memory_id) -> MemoryRow | None`.
- `MemoryRepo.withdrawal_cutoff(user_id, character_id) -> datetime | None` resolves the latest withdrawal decision. Missing decision timestamps in withdrawn records fail explicitly. `recall(user_id, character_id, query, *, cap, cutoff=None)` automatically resolves a cutoff when omitted, joins FTS5, and filters confirmation, expiry, memory creation time and source-turn creation time before applying the cap. Comparisons parse aware timestamps rather than relying on textual ISO order. Trigram needs ≥3-character queries; a short query may legitimately match nothing.
- `SummaryRepo.add(row) -> SummaryRow` rejects empty coverage; `list_for_session(session_id, *, cutoff=None) -> list[SummaryRow]` returns all valid batches chronologically. A batch covering a disqualified or missing turn is excluded as a whole; its remaining eligible turns return to the raw window. `latest_for_session(session_id)` remains available, but is insufficient for dialogue continuation.

Schema (`migrations/001_init.sql`): tables above with FKs
(`turns.session_id → sessions ON DELETE CASCADE`, `summaries.session_id → sessions ON
DELETE CASCADE`, `memories.source_turn_id → turns ON DELETE SET NULL`; all of
`user_id`/`character_id` NOT NULL), plus:

```sql
CREATE VIRTUAL TABLE memory_fts USING fts5(content, tokenize='trigram');
-- triggers keep memory_fts in sync with memories(rowid, content): insert/delete/update
```

## src/agent/model_client.py

```python
@dataclass(frozen=True)
class ChatMessage: role: str; content: str        # role ∈ {"system","user","assistant"}

@dataclass(frozen=True)
class CompletionResult: text: str; model: str; prompt_tokens: int; completion_tokens: int; finish_reason: str

class ModelError(Exception): ...
class ModelUnavailable(ModelError): ...   # connection / rate limit after retries
class ModelTimeout(ModelError): ...
class ModelRejected(ModelError): ...      # auth / bad request

class ModelClient(Protocol):
    def complete(self, messages: Sequence[ChatMessage], *, temperature: float,
                 max_tokens: int) -> CompletionResult: ...

class DeepSeekClient:  # implements ModelClient via the openai SDK
    def __init__(self, config: AgentConfig) -> None  # OpenAI(api_key, base_url, timeout, max_retries)
```

Map SDK exceptions → typed errors (`APITimeoutError`→`ModelTimeout`, auth/bad-request→
`ModelRejected`, connection/rate-limit→`ModelUnavailable`); retry policy is the SDK's
`max_retries` (built-in backoff). Empty `content` → `ModelError` (never an empty success).
Log the model name and token usage at info; never log message content or the api key.
Verify attribute names against the installed SDK before writing (it may differ from memory).

## src/agent/persona.py — pure, deterministic

`PERSONA_TEMPLATE_VERSION = "2"` (topic-era simulation-label safety policy);
`compose_prefix(manifest: CharacterManifest, *, safety_rules: Sequence[str]) -> PersonaPrefix`
where `PersonaPrefix(character_id, persona_version, template_version, text)` is frozen.
Text layout in order: safety rules (each as its own line), identity (display_name +
language + simulated_period label + knowledge_boundary), then persona sections in manifest
order (`【title】text`). NO timestamps, mood, user info, or random content — same inputs
must produce byte-identical output (system safety rules outrank persona inside the text).

## src/agent/context.py — pure

```python
@dataclass(frozen=True)
class Budget: max_prompt_tokens: int; safety_margin_tokens: int; estimated_chars_per_token: float

@dataclass(frozen=True)
class DynamicBlock:
    category: str     # "evidence" | "memory" | "modern" | "summary"
    source: str       # claim ids / memory ids / url+retrieved_at / summary id
    scope: str        # user_id or "character"
    text: str
    priority: int     # higher = dropped first among optional blocks
    required: bool = False

@dataclass(frozen=True)
class BuiltContext:
    messages: list[ChatMessage]
    included_blocks: tuple[DynamicBlock, ...]

def estimate_tokens(text: str, chars_per_token: float) -> int   # ceil

def build_context(prefix: PersonaPrefix, blocks: Sequence[DynamicBlock],
                  recent_turns: Sequence[TurnRow], current_input: str,
                  budget: Budget) -> BuiltContext
def build_messages(prefix: PersonaPrefix, blocks: Sequence[DynamicBlock],
                   recent_turns: Sequence[TurnRow], current_input: str,
                   budget: Budget) -> list[ChatMessage]
```

Message layout: `[system(prefix.text), user(labeled blocks), *recent turns, user(current_input)]`.
Each block renders as `【category|source|scope】\ntext`. The facade reserves `max_output_tokens` before constructing the prompt budget. Drop order when over `max_prompt_tokens - safety_margin_tokens`: optional blocks by descending `priority` value, then oldest recent turns. Never drop required blocks, the prefix, or current input; if they cannot fit, raise `ContextBudgetError`. Topic and per-turn modern material are required. `build_context` also reports retained blocks so citations cannot claim evidence removed for budgeting; `build_messages` remains the list-only wrapper. Token counts remain estimates, not guaranteed provider accounting.

## src/agent/safety.py

```python
SIMULATION_LABEL = "【模拟观点】"
@dataclass(frozen=True)
class OutputCheck: ok: bool; violations: tuple[str, ...]
def check_output(text: str | None, *, requires_simulation_label: bool) -> OutputCheck
def guard_untrusted(text: str) -> str   # raise UntrustedContentError on role-forging lines
```

`check_output`: None/blank → violation; `requires_simulation_label` and label missing →
violation (modern material was injected, the answer must be labeled simulated opinion).
`guard_untrusted`: raises `UntrustedContentError` if a line starts with a message-role
marker (`system:`/`assistant:`/`user:` case-insensitive) — untrusted text is data, never a
message of its own.

## src/agent/characters.py

`load_release(directory: Path) -> CharacterManifest`: reads `manifest.json` UTF-8,
`parse_manifest`, then verifies `checksums["persona_sha256"]` against sha256 of the
persona section texts concatenated in manifest order (UTF-8, no separator). Mismatch or
missing file → `ReleaseError`. (Generating packages is Part 3; this only loads and verifies.)

## src/agent/memory.py

```python
class MemoryService:
    def __init__(self, repo: MemoryRepo) -> None
    def propose_from_turn(self, user_id, character_id, turn: TurnRow) -> list[MemoryRow]
    def recall(self, user_id, character_id, query: str) -> list[MemoryRow]
    def confirm(self, memory_id: str) -> MemoryRow        # MemoryNotFound / MemoryStateConflict
    def withdraw(self, memory_id: str) -> MemoryRow
```

`propose_from_turn` is rule-based and conservative: sentence-split the user text, keep
sentences matching explicit-statement cues (`请记住`, `记住`, `我叫`, `我的名字是`, `我喜欢`,
`我不喜欢`, `我讨厌`, `以后请`, `以后用`), cap 5, each stored as `scope="user"`, status
`candidate`, `source_turn_id=turn.turn_id`, `expires_at=None`. NO model inference —
extraction may only produce candidates; confirmed-only rows are ever injected (§8.2).

## src/agent/retrieval.py — pure

```python
def select_evidence(evidence_index: Sequence[EvidenceRef], query: str, *, cap: int = 4) -> list[EvidenceRef]
def blocks_for(evidence: Sequence[EvidenceRef], memories: Sequence[MemoryRow],
               modern: ModernMaterial | None, *, topic: TopicMaterial | None = None) -> list[DynamicBlock]
```

`select_evidence` scores by character-bigram overlap between query and claim text, keeps
score > 0, ties broken by confidence rank (high>medium>low), caps results. `blocks_for`
labels every block with category/source/scope; memories get `priority=2`, evidence
`priority=1`, modern `priority=0`. Topic and per-turn modern material are separately labeled required blocks; all prompt-bound source metadata and text pass `guard_untrusted_fields` here.

## src/agent/facade.py — the public surface (with `src/agent/__init__.py`)

```python
@dataclass(frozen=True)
class ModernMaterial: title: str; url: str; retrieved_at: str; text: str   # user-provided, labeled, never auto-added

@dataclass(frozen=True)
class ChatResult:
    session_id: str; turn_id: str; answer: str
    citations: tuple[str, ...]            # supplied material IDs, not claim-level verification
    memory_candidates: tuple[MemoryRow, ...]
    prompt_tokens: int; completion_tokens: int

class AgentCore:
    def __init__(self, config: AgentConfig, client: ModelClient, store: Store,
                 manifest: CharacterManifest) -> None
    def create_session(self, user_id: str, *, topic: TopicMaterial | None = None) -> SessionRow
    def get_topic(self, session_id: str, user_id: str) -> TopicMaterial | None
    def chat(self, session_id: str, user_id: str, text: str, *,
             modern_material: ModernMaterial | None = None) -> ChatResult
    def maybe_summarize(self, session_id: str) -> SummaryRow | None
    def confirm_memory(self, memory_id: str, user_id: str) -> MemoryRow
    def withdraw_memory(self, memory_id: str, user_id: str) -> MemoryRow
```

Errors: `SessionNotFound`, `UserMismatch`, `CharacterMismatch`, `MemoryNotFound`, `MemoryStateConflict`,
`OutputPolicyViolation`, plus re-exported `ContextBudgetError`, `ModelError`.

`create_session` validates untrusted topic metadata/text and estimates whether required topic context can fit before atomically inserting the session and snapshot. Migration 002 stores immutable `session_topics`; old sessions retain `topic=None`. `get_topic` checks session ownership. The shared frozen `TopicMaterial` contract is defined in `contracts/topic.py`; see the HTTP reference for its fields and authorization validation.

`chat` flow: load session and verify user, character ID **and persona version** → load topic → validate required material and preflight its budget before saving the user turn → save accepted user input → recall memories and select evidence → `maybe_summarize` when unsummarized turns reach the threshold → compose with `context.build_context` → call model → require `【模拟观点】` when topic or modern material exists → enforce output policy → save assistant turn with retained context-source IDs and actual usage → propose memory candidates. Model failures leave the accepted user turn traceable, with no fabricated assistant turn. Required-context validation failures happen before saving the input.

`maybe_summarize` stores coverage IDs and calls the model at temperature 0.2 with speaker/time/uncertainty/source constraints. Valid summary batches are reinjected chronologically as required context, not just the latest batch. Required summaries that cannot fit cause an explicit budget error. Summaries are lossy, not verified historical evidence.

Withdrawal establishes a conservative user-and-character-wide cutoff: older raw dialogue, affected summaries, and old memory records are excluded from subsequent automatic context selection across sessions. This avoids assistant paraphrases and summaries reintroducing withdrawn material without claiming fine-grained provenance. Storage and history listing are unchanged; pinned topics and explicitly supplied material remain authorized separately. In-flight requests are not cancelled and concurrent revocation is not guaranteed. A withdrawn record cannot be reconfirmed (`MemoryStateConflict`); repeating withdrawal preserves its cutoff. Selective derived-data erasure remains future work.

Single-user assumption (v1): `user_id` is caller-supplied and only checked for match;
documented in the module docstring — real auth is Part 1's surface.

## Ground rules for every module

- Only `openai`, `pydantic`, stdlib. No new third-party imports; no network calls outside
  `model_client.py`.
- All public functions type-annotated; typed exceptions per above; never mask failure with
  empty/None defaults.
- Run the shared offline pytest suite, ruff, mypy, and OpenAPI drift check after contract changes. Do not install dependencies or push without authorization.
