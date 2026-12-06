# Archive UI integration

## Decision and scope

The application has one runtime: FastAPI → agent facade → typed repositories and model client. The uploaded `出海灵光发现师-前端+后端.zip` remains unchanged as the original handoff. Its `static/style.css` is retained as `src/api/static/archive.css`; the page adapts its parchment palette, seal, archive sidebar, route-map motif, and dossier layout. Dialogue behavior is implemented in `dialogue.js`, with layout adjustments in `dialogue.css`. The upload is user-supplied project material; its code/artwork ownership and redistribution license have not been independently verified. Confirm those rights before public distribution.

The uploaded `app.py` and `server/` are not imported or executed. Their analysis missions, rules-based Zhang Qian / Ban Chao roles, delayed SSE playback, mock trend/news/forum results, seeded topics, shop, points, and administration endpoints are not part of the integrated runtime. These are different business concepts, not compatible implementations of the historical-persona agent core. There is no compatibility proxy that pretends a mission is a playthrough.

The current deliverable is a **topic-grounded conversation**, not the full playthrough lifecycle in `AGENTS.md`. A character's reply is not a validated action, a committed event, or proof that something happened. Event commits, idempotent playthrough requests, public updates, continuation segments, and closing chronicles remain future work behind their own reviewed contracts.

## Use the interface

Prerequisites: the environment configuration in `README.md`, an authorized character release directory, and the configured model service. The repository does not contain a reviewed production character release. The three imported packages under `characters/` are local-integration drafts awaiting independent review, not automatically enabled characters. The upload's illustrative character rules and test fixtures are not substitutes for a reviewed release. Loading a package validates structure and checksum, not its research/release approval.

1. Start the FastAPI app on loopback using the command in `README.md`; open `/` on that same origin.
2. Enter the source's title, original HTTP(S) URL, material type, original author or institution, acquisition time, and the authorized summary or excerpt. For a particular answer, record its own URL and author rather than attributing it to the question's author.
3. Confirm that storage and external model submission are authorized. Do not submit restricted full texts, keys, or sensitive personal information.
4. Select **建立话题会话**. This stores a fixed snapshot; it does not fetch the URL or generate an opening post.
5. Send your first comment. The backend supplies the snapshot separately from historical evidence on every turn and requires the simulated-opinion label. The source panel shows the material and attribution actually used.
6. Expand a reply's associated identifiers to inspect its evidence references. These identify context supplied to the model; they do not prove every generated sentence was independently verified.
7. Review proposed memories using **确认记忆** or **撤回记忆**. Candidates are not automatically trusted. Withdrawal is not physical deletion.
8. Reload to reopen the active session. The sidebar lists session IDs saved by this browser, not a server-wide session directory. **新建话题会话** opens a new independent conversation; it does not copy old events, summaries, or turns.

Valid summary batches are reinjected as required context. They are lossy, and required-context budget overflow fails explicitly. Withdrawal uses a conservative user-and-character-wide history cutoff: pre-withdrawal dialogue, affected summaries, and old memories stop being automatically reused across sessions. The memory panel explains the continuity cost. History remains viewable; pinned topics and explicitly resubmitted material are not withdrawn. Already-running model requests cannot be cancelled by this operation. Selective provenance-aware erasure and complete deletion remain unimplemented.

The interface uses the server's loaded character name, persona version, simulated period, and knowledge boundary. A session tied to a different character or persona version cannot silently continue using the current release. Restore the original release or open a new session.

### Failure handling

Requests are not automatically retried by the browser. The model SDK retains its configured retry policy. On generation failure, the submitted user turn may already be stored without an assistant reply. The interface refreshes records when possible, keeps the draft text, and reports the error; inspect records before submitting again. If generation succeeded but refreshing records failed, reload the records rather than sending the same question again. This basic chat API does not yet offer request-id deduplication. Session creation also has no request-id recovery: if creation commits but the client never receives the new ID, the database may contain a session that is absent from the browser's index. This version has no server-wide session listing in the UI; inspect the local database before choosing whether to create another session.

Obviously oversized required topic context is rejected before session creation, and required-context validation is checked before storing a comment. These are estimates, not a tokenizer guarantee: the provider may still reject a prompt, which is reported as a failure rather than silently discarding the topic.

Browser-storage errors and malformed indexes are reported rather than silently replacing identity or creating a new session. Do not clear browser storage casually: clearing the index does not delete server-side conversations and may remove the convenient path to reopening them.

## Data flow and permissions

```text
user-authorized source summary
  → typed session topic snapshot in local SQLite
  → labeled modern-material context on each dialogue request
  → configured external model
  → output checks → stored dialogue → safe text-only rendering
```

- Source links are recorded, not fetched. There is no automatic Zhihu API, scraping, or source verification.
- Topic material is untrusted input. It never becomes system instructions, reviewed historical evidence, public biography, or permission to execute an action.
- Plain text rendering is deliberate: user and model text are never interpreted as HTML, including source titles, answers, citations, and memory content.
- The browser stores only the current visitor or account's session index. It does not receive the service's model key or retain topic/transcript text in local storage.
- SQLite stores topic snapshots and dialogue. Relevant evidence, authorized material, confirmed memories, summaries, and recent turns may be sent to the configured model. Local persistence does not imply local-only processing.
- Loopback development uses caller-supplied visitor IDs. The [reviewer deployment](reviewer-demo.md) verifies individual accounts over HTTPS, scopes session and memory access, and limits provider attempts. The original upload's server remains outside this deployment.
- The UI adds no remote fonts, scripts, trackers, CDN dependencies, or network writes to the source platform. Opening an original-source link is a separate user-initiated navigation.
- There is no complete deletion mechanism for topic snapshots, turns, derived summaries, logs, backups, or provider-retained content. Memory withdrawal must not be advertised as complete erasure.

## Database upgrade and rollback

Migration `002_session_topic.sql` adds session-topic storage without rewriting existing conversations. An existing session has no snapshot until a new topic session is created; topic snapshots are not editable in place.

No production or user database was opened during integration. Before deploying to an existing database:

1. Stop the application so no requests can write during backup, upgrade, or rollback.
2. Identify the exact `CYBERLIFE_DB` path and preserve a backup outside the active database path using SQLite's online backup interface, not a copy of only the main file of a live WAL database.
3. Run an integrity check on the backup and confirm a test restore using a separate disposable database.
4. Start the upgraded application only after backup and rollback have been confirmed. Startup applies ordered migrations.
5. If rollback is necessary, stop the application, retain the upgraded database for investigation, and restore the verified backup to the configured database path before starting the old code. Data written after backup is not preserved by this rollback.

Migration and backup/restore behavior is exercised with temporary fixture databases, not real user data. Never run a migration or restoration against an uncertain path.

## Initial UI integration validation

The following records the initial UI integration, before the character handoff merge; see `docs/branch-integration.md` for the newer checks. Verified on the integration working tree with system Python 3.14.10 and the package versions in `requirements.txt`:

- `python -m pytest`: **180 passed**. Coverage includes topic attribution and authorization, source validation, immutable snapshots, session/user/character isolation, required-context budgets, source identifiers after budgeting, version mismatch, migration upgrade and backup restore, transactional migration failure, static resources, and OpenAPI drift.
- `ruff check .`, `ruff format --check .`, `mypy`, `node --check src/api/static/dialogue.js`, and `git diff --check`: passed.
- An offline wheel built with the installed setuptools included the HTML/CSS/JS and both migration SQL files. The unpacked wheel, not only the source tree, served the UI successfully.
- Real headless Chromium against a loopback FastAPI app with a fake model: explicit attributed-topic creation, safe HTML-like source/model text, dialogue, memory confirmation/withdrawal, refresh recovery, model timeout without fabricated reply, independent new session, history restore, 390px mobile and 1440px desktop layout. No horizontal overflow, uncaught JavaScript exception, or external page-resource request was observed.

These are functional checks using disposable databases and fixture persona material, not a live DeepSeek evaluation or a reviewed production character release. No user database was migrated, no packages were installed, and the uploaded server was never executed.

FastAPI 0.165.1's unused built-in OpenTelemetry integration is explicitly disabled because its positional `get_logger` call is incompatible with this machine's opentelemetry-api 1.46.0. Application logging remains enabled; no system package was patched and request errors are not swallowed. An upstream OpenTelemetry import deprecation warning and the system pytest-asyncio loop-scope warning remain visible during tests.

## Ownership and follow-up

- `src/api/static/`: archive interface and same-origin client; no business-state commits.
- `src/contracts/`: additive topic/session schemas and public character metadata.
- `src/agent/`: topic loading, context composition, ownership/version checks, and persistence.
- `src/api/`: typed HTTP translation and static delivery.
- `tests/`: offline fakes for model calls, isolation, validation, persistence, migrations, and contract drift.

Before extending this baseline into the full playable scenario, define the event/action contracts and review their authorization, version checks, atomic commit semantics, duplicate-request handling, and private/public context separation. Do not revive the uploaded demo's scripted success events as a shortcut.
