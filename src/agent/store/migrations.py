"""Ordered schema migrations with an applied-version ledger.

Idempotent by design: a second call sees the ledger and skips. An applied version
that is no longer in the code's list is a broken deployment and fails loudly.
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
            conn.executescript(sql)
            conn.execute(
                "INSERT INTO schema_migrations (version, applied_at) VALUES (?, ?)",
                (version, utc_now_iso()),
            )
            conn.commit()
        except sqlite3.Error as exc:
            conn.rollback()
            raise MigrationError(f"migration {version} failed: {exc}") from exc
