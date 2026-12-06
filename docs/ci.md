# CI checks

## Scope and triggers

`.github/workflows/ci.yml` defines one `Python 3.14 checks` job on `ubuntu-24.04`, using Python 3.14 and Node 24. It is triggered by pushes to `main`, pull requests, or manual dispatch. A new run on the same ref cancels the superseded run. The job has a 15-minute timeout.

This is build/test validation, not deployment, a live DeepSeek test, historical review, or permission to publish a character. It does not repair the documented summary/withdrawal limitations. The first GitHub-hosted run can happen only after the workflow is pushed; local validation must not be presented as a remote CI result.

## What fails the job

Every check has a normal failure exit code; none uses `continue-on-error`, skips failing tests, or hides warnings.

| Check | Purpose |
|---|---|
| `python -m pip check` | Detect incompatible installed dependency requirements. |
| `ruff check .` | Python lint and import checks. |
| `ruff format --check .` | Detect formatting drift without rewriting source. |
| `mypy` | Type-check the configured `src` and test surfaces, including the imported wheel-check helper. |
| `node --check src/api/static/dialogue.js` | Check browser JavaScript syntax; not browser interaction behavior. |
| `python -m pytest` | Offline function, permission-scope, failure, migration, character-package, static delivery, and OpenAPI drift regressions. |
| `python -m pip wheel --no-deps --no-build-isolation --wheel-dir dist .` | Build using the explicitly installed build tools without silently changing runtime dependencies. |
| `python scripts/check_wheel.py dist/*.whl` | Check both migration SQL files and all required UI assets, then boot a mock-backed app from the unpacked wheel in a temporary directory. |

The wheel check starts a separate Python process with `-I`, explicitly imports the unpacked package, and verifies the imported module paths. It must not accidentally fall back to `src/`. The external character manifest used in this check is the existing Adam Smith local-integration draft, not a production release. The model is a mock and is asserted not to be called. `tests/api/test_wheel.py` verifies failures for missing resources, unsafe archive paths, and wheels whose missing modules would otherwise be hidden by the checkout.

## Dependencies and permissions

- `requirements.txt` remains the verified direct dependency snapshot shared with the local setup. On the developer's Arch machine, these remain pacman-managed packages.
- `requirements-ci.txt` reuses that snapshot and pins the build-only `setuptools` and `wheel` versions. Only disposable CI virtual environments install this file with pip; there is no instruction to overwrite system packages or install with sudo pip.
- Direct versions are pinned; transitive requirements are still resolved by pip. Dependency or index changes can therefore make a later install fail. Such failures should be investigated, not hidden by an unpinned fallback or an ignored error.
- The workflow grants only `contents: read`. Checkout credentials are not persisted. Official checkout, Python, and Node Actions are pinned to verified commit SHAs.
- Use `pull_request`, not `pull_request_target`, for running proposed code. No repository secrets, user data, model keys, publishing tokens, or deployment credentials are passed to tests.
- Installing dependencies and Actions requires network access. Unit tests and the wheel startup check do not call a real model or retrieve external sources.
- Pip's download cache is keyed by the dependency files and `pyproject.toml`. No databases, transcripts, or model responses are cached or uploaded as artifacts.

## Local reproduction

On the existing Arch development environment, run the lint/type/test commands from the README without reinstalling system packages. The wheel helper accepts exactly one built wheel; `python scripts/check_wheel.py -h` documents the invocation. `build/`, `dist/`, and `*.egg-info/` are ignored generated artifacts.

To reproduce installation itself, use a clean disposable environment rather than modifying the working system. The CI installation/build sequence was executed in a temporary official Python 3.14 slim container with a fresh virtual environment and a copied source snapshot. The snapshot excluded `.git`, local keys, databases, and `.yak` material. The container was removed after the check. This establishes clean Python-environment compatibility, not an identical GitHub runner or a GitHub-hosted status check.

## Verification record and remaining limits

Local checks and the clean-container sequence passed:

- **198 pytest tests passed**, including the previous 195 and three new wheel-check failure cases.
- Ruff lint and formatting passed; mypy passed; the wheel helper also passed a direct mypy check.
- Fresh PyPI installation and `pip check` passed; no package was installed into the host system interpreter.
- A wheel built with the pinned build tools passed resource and isolated app-startup checks.
- JavaScript syntax passed on the existing local Node interpreter. GitHub configures Node 24 separately; a real browser test is not part of this job.
- The workflow YAML was parsed locally and checked for its expected triggers, read-only permissions, and commit-pinned official Actions. This is not a substitute for the first GitHub Actions execution.

The upstream OpenTelemetry deprecation warning remains visible; the system environment can additionally report the pre-existing pytest-asyncio loop-scope warning. Neither is suppressed here.

After the first successful GitHub run, a repository maintainer may choose to require `Python 3.14 checks` in the branch rules. This change does not modify repository rules, automatically merge PRs, publish packages, deploy services, or push commits.
