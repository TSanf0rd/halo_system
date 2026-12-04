"""SQLite-backed memory store.

Provides persistent storage for :class:`MemoryRecord` objects.
The store is used by the pipeline to load existing memories
as LLM context and to persist new memories extracted from
conversations.
"""

from __future__ import annotations

import logging
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from scheduling.memory.models import MemoryRecord

logger = logging.getLogger(__name__)


class MemoryStore:
    """SQLite-backed key-value store for user memories.

    Args:
        db_path: Path to the SQLite database file.  Created
            if it does not exist.
    """

    def __init__(self, db_path: Path | str) -> None:
        self._db_path = Path(db_path)
        self._conn: sqlite3.Connection | None = None
        self._ensure_table()

    def _ensure_table(self) -> None:
        """Create the memories table if it doesn't exist."""
        conn = self._get_conn()
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS memories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT NOT NULL,
                key TEXT NOT NULL,
                value TEXT NOT NULL,
                confidence REAL DEFAULT 0.5,
                source_count INTEGER DEFAULT 1,
                created_at TEXT,
                updated_at TEXT,
                UNIQUE(category, key)
            )
            """
        )
        conn.commit()

    def _get_conn(self) -> sqlite3.Connection:
        if self._conn is None:
            self._conn = sqlite3.connect(str(self._db_path))
            self._conn.row_factory = sqlite3.Row
        return self._conn

    def load_all(self) -> list[MemoryRecord]:
        """Load all memory records from the database.

        Returns:
            List of all stored :class:`MemoryRecord` objects.
        """
        conn = self._get_conn()
        cursor = conn.execute("SELECT * FROM memories ORDER BY category, key")
        records: list[MemoryRecord] = []
        for row in cursor.fetchall():
            records.append(
                MemoryRecord(
                    id=row["id"],
                    category=row["category"],
                    key=row["key"],
                    value=row["value"],
                    confidence=row["confidence"],
                    source_count=row["source_count"],
                    created_at=row["created_at"],
                    updated_at=row["updated_at"],
                )
            )
        return records

    def add(self, category: str, key: str, value: str, confidence: float = 0.5) -> int:
        """Add a new memory record.

        Args:
            category: Semantic category.
            key: Short identifier.
            value: Memory content.
            confidence: Confidence score.

        Returns:
            The ID of the newly inserted record.
        """
        conn = self._get_conn()
        now = datetime.now(timezone.utc).isoformat()
        cursor = conn.execute(
            """
            INSERT INTO memories (category, key, value, confidence, source_count, created_at, updated_at)
            VALUES (?, ?, ?, ?, 1, ?, ?)
            """,
            (category, key, value, confidence, now, now),
        )
        conn.commit()
        return cursor.lastrowid  # type: ignore[return-value]

    def update(self, memory_id: int, value: str, confidence: float | None = None) -> None:
        """Update an existing memory record.

        Args:
            memory_id: ID of the record to update.
            value: New value.
            confidence: New confidence score (optional).
        """
        conn = self._get_conn()
        now = datetime.now(timezone.utc).isoformat()
        if confidence is not None:
            conn.execute(
                """
                UPDATE memories
                SET value = ?, confidence = ?, source_count = source_count + 1, updated_at = ?
                WHERE id = ?
                """,
                (value, confidence, now, memory_id),
            )
        else:
            conn.execute(
                """
                UPDATE memories
                SET value = ?, source_count = source_count + 1, updated_at = ?
                WHERE id = ?
                """,
                (value, now, memory_id),
            )
        conn.commit()

    def delete(self, memory_id: int) -> None:
        """Delete a memory record by ID.

        Args:
            memory_id: ID of the record to delete.
        """
        conn = self._get_conn()
        conn.execute("DELETE FROM memories WHERE id = ?", (memory_id,))
        conn.commit()

    def close(self) -> None:
        """Close the database connection."""
        if self._conn is not None:
            self._conn.close()
            self._conn = None
