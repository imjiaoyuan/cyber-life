# Branch handoff integration

## Inputs and merge decision

| Input | Upstream commit | Integration |
|---|---|---|
| Original archive UI/backend ZIP | `601d2b1` | Retained unchanged; its design was integrated into the existing FastAPI/core in local commit `698c401`. |
| `origin/前后端` | `b94f0af` | All 20 added files are byte-identical to the corresponding entries in `出海灵光发现师-前端+后端.zip`. Merge ancestry is retained, but the duplicate extracted directory is intentionally excluded from the resulting tree. |
| `origin/L1lyChorus-patch-1` | `dd396af` | Three character manifests, their research records, and the shared 女娲 workflow/roster are imported unchanged. |

Neither upstream branch updates the integrated `/api/v1` runtime. The frontend handoff is a second packaging of the same original deliverable, not a newer implementation. Reintroducing its independent HTTP server, mock search, shop, or scripted success events would undo the prior integration boundaries. The original files remain accessible in both the tracked ZIP and upstream commit history; nothing is silently replaced with unrelated code.

The local merge is tested on the feature branch before fast-forwarding local `main`. No remote branches are deleted, no history is rewritten, and nothing is pushed.

## Character status

| Character ID | Persona version | Period | Evidence cards | Status |
|---|---|---|---|---|
| `adam-smith` | `0.1.0` | 1776 | 5 | draft; independent review pending |
| `mary-wollstonecraft` | `0.1.0` | 1792 | 4 | draft; independent review pending |
| `frederick-douglass` | `0.1.0` | July 1852 | 4 | draft; independent review pending |

All three manifests use schema 2 and pass the current `load_release()` schema and persona-checksum checks. Their persona references resolve to local evidence cards belonging to the same character. Those cards explicitly retain `pending` review status. This integration does not reverify external originals, endorse the research conclusions, edit the author's review reports, or grant publication approval.

The role panel now says **LOADED CHARACTER**, not **RELEASED CHARACTER**: successful loading is not evidence of human release approval. The loader currently checks structure and checksum only; it is not a release-review gate. Production operation still requires an authorized, reviewed release, and this no-auth development server must not be exposed publicly.

## Local use

The existing single-character process model is unchanged. For an explicitly authorized local experiment, set `CYBERLIFE_RELEASE_DIR` to one of the `characters/<id>/` directories, retain the rest of the required README configuration, and restart the service. Use disposable databases, keep the server on loopback, and create a new session for the selected character. Existing sessions remain pinned to their character ID and persona version; changing the configured character does not convert old sessions into the new persona.

There is no frontend character selector, default character, automatic source acquisition, public release, or live-model evaluation added by this merge. The imported roster's example material is synthetic test material, not verified modern news or authorization to import a particular Zhihu answer.

## Verification

`tests/agent/test_character_handoff.py` uses the actual imported packages with the existing fake model and temporary SQLite databases. It checks:

- all three manifests load with the expected ID, schema, and persona version;
- persona claim IDs resolve to same-character local evidence cards, with draft/pending review labels retained;
- the configured keyword selector recalls a known claim for each character;
- explicit HTTP wiring exposes the correct public metadata, pins a supplied synthetic topic, saves a reply with a topic citation, and lists the resulting turns;
- attempting to continue one character's session using another character's core fails before any model call.

Verification of the merged working tree:

- `python -m pytest`: **195 passed** (the previous 180 plus 15 handoff checks).
- `ruff check .`, `ruff format --check .`, `mypy`, `node --check src/api/static/dialogue.js`, and staged/unstaged `git diff --check`: passed.
- The actual `uvicorn api.app:create_app --factory --host 127.0.0.1` entry point started separately with each character using environment configuration and disposable databases. `/api/v1/health` reported the correct character/version, and `/` served the integrated UI. The model endpoint was a non-listening loopback test address and was never called.
- Imported character/research/skill bytes were compared against `dd396af`; the duplicate frontend files were compared against the ZIP before exclusion. The upstream research artifacts are unchanged.

The pre-existing upstream OpenTelemetry import deprecation and system pytest-asyncio loop-scope warnings remain visible; no tests are disabled or warnings suppressed. No packages were installed and no user database was opened or migrated.

These checks establish data/interface compatibility, not quote verification, historical accuracy, personality fidelity, or copyright clearance. The original research authors' machine/version/test claims are preserved as their reports, not relabeled as independently reproduced here.
