"""SQLite persistence: connection, rows, migrations, repositories.

All SQL lives in this package. Data crosses seams only as the typed rows below.
"""

from .migrations import MigrationError, apply_migrations
from .repos import MemoryRepo, SessionRepo, SummaryRepo, TopicRepo, TurnRepo
from .schema import MemoryRow, SessionRow, Store, SummaryRow, TopicRow, TurnRow, utc_now_iso

__all__ = [
    "MemoryRepo",
    "MemoryRow",
    "MigrationError",
    "SessionRepo",
    "SessionRow",
    "Store",
    "SummaryRepo",
    "SummaryRow",
    "TopicRepo",
    "TopicRow",
    "TurnRepo",
    "TurnRow",
    "apply_migrations",
    "utc_now_iso",
]
