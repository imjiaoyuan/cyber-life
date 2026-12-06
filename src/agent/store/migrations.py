"""Ordered schema migrations with an applied-version ledger.

Idempotent by design: a second call sees the ledger and skips. An applied version
that is no longer in the code's list is a broken deployment and fails loudly.

Before applying pending migrations to an existing database, back it up and verify:

    sqlite3 /path/to/agent.db ".backup '/path/to/agent.db.bak'"
    sqlite3 /path/to/agent.db.bak "PRAGMA integrity_check;"

There is no automatic rollback; restoring the verified backup is the rollback.
"""

import sqlite3
from pathlib import Path

from .schema import Store, utc_now_iso

__all__ = ["MigrationError", "apply_migrations"]


class MigrationError(Exception):
    """A migration failed or the ledger disagrees with the shipped migrations."""


def _migration(version: int, filename: str) -> tuple[int, str]:
    path = Path(__file__).parent / "migrations" / filename
    return version, path.read_text(encoding="utf-8")


_MIGRATIONS: list[tuple[int, str]] = [
    _migration(1, "001_init.sql"),
    _migration(2, "002_session_topic.sql"),
]


def apply_migrations(store: Store) -> None:
    """Apply pending migrations in order; safe to call on every startup."""
    conn = store.conn
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations ("
        "version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)"
    )
    conn.commit()
    applied = {row[0] for row in conn.execute("SELECT version FROM schema_migrations")}
    unknown = applied - {version for version, _ in _MIGRATIONS}
    if unknown:
        raise MigrationError(
            f"database has migrations unknown to this code version: {sorted(unknown)}"
        )
    for version, sql in _MIGRATIONS:
        if version in applied:
            continue
        try:
            # executescript() commits any pending transaction before running the
            # script, so the script must open its own transaction. The ledger row is
            # inserted before that transaction commits: schema and ledger move
            # together, and a failure leaves neither the DDL nor the ledger entry.
            conn.executescript("BEGIN;\n" + sql)
            conn.execute(
                "INSERT INTO schema_migrations (version, applied_at) VALUES (?, ?)",
                (version, utc_now_iso()),
            )
            conn.commit()
        except sqlite3.Error as exc:
            conn.rollback()
            raise MigrationError(f"migration {version} failed: {exc}") from exc
