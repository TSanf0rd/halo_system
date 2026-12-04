"""LLM-driven memory extraction from conversations.

Uses the Gemini client to identify facts worth remembering
from a transcript and applies them to the memory store.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path

from scheduling.memory.models import MemoryAction
from scheduling.memory.store import MemoryStore

logger = logging.getLogger(__name__)


@dataclass
class MemoryWriteResult:
    """Result of a memory extraction and write pass.

    Attributes:
        memories_added: Number of new memories created.
        memories_updated: Number of existing memories updated.
        memories_deleted: Number of memories removed.
        usage_metadata: Token usage from LLM calls.
        actions: The individual memory actions applied.
    """

    memories_added: int = 0
    memories_updated: int = 0
    memories_deleted: int = 0
    usage_metadata: list = field(default_factory=list)
    actions: list[MemoryAction] = field(default_factory=list)


def run_memory_write(
    gemini_client: object,
    store: MemoryStore,
    transcript_text: str,
    extracted_events: list,
    owner_name: str,
    transcript_path: Path | str | None = None,
) -> MemoryWriteResult:
    """Extract memories from a transcript and persist them.

    Stub — returns an empty result.  The real implementation
    sends the transcript to Gemini with existing memories as
    context, receives a list of :class:`MemoryAction` items,
    and applies them to the store.

    Args:
        gemini_client: An initialised :class:`GeminiClient`.
        store: The memory store to read from and write to.
        transcript_text: The formatted transcript.
        extracted_events: Events already extracted (for
            context).
        owner_name: Display name of the memory owner.
        transcript_path: Path to the transcript file (for
            logging).

    Returns:
        A :class:`MemoryWriteResult` with counts of changes.
    """
    logger.info("Memory write stub — no memories persisted.")
    return MemoryWriteResult()
