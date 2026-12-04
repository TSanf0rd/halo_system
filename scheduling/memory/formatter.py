"""Memory context formatting for LLM prompts.

Converts stored :class:`MemoryRecord` objects into a
human-readable string grouped by category, suitable for
injection into the extraction prompt.
"""

from __future__ import annotations

from typing import Any, Sequence


def format_memory_context(
    memories: Sequence[Any],
    owner_name: str,
) -> str:
    """Format memory records as an LLM context string.

    Groups memories by category and formats each as a bullet
    point under a category header.

    Args:
        memories: Sequence of :class:`MemoryRecord` objects
            (or any object with ``category``, ``key``, and
            ``value`` attributes).
        owner_name: Display name of the memory owner.

    Returns:
        Formatted string, or empty string if no memories.
    """
    if not memories:
        return ""

    # Group by category.
    grouped: dict[str, list[str]] = {}
    for mem in memories:
        cat = getattr(mem, "category", "general")
        entry = f"{getattr(mem, 'key', '')}: {getattr(mem, 'value', '')}"
        grouped.setdefault(cat, []).append(entry)

    lines = [f"Known information about {owner_name}:"]
    for category in sorted(grouped):
        lines.append(f"\n## {category.replace('_', ' ').title()}")
        for entry in grouped[category]:
            lines.append(f"  - {entry}")

    return "\n".join(lines)
