"""Prompt builders for the Gemini extraction LLM.

Constructs the system and user prompts for the event extraction call,
including few-shot examples, negative examples, and the output format
specification.
"""

from __future__ import annotations

from scheduling.models.transcript import Utterance


def build_system_prompt(
    owner_name: str,
    current_datetime,
    calendar_context: str = "",
    memory_context: str = "",
) -> str:
    """Build the system prompt for Gemini event extraction.

    Includes the full extraction ruleset: 14 "Do NOT Extract" rules,
    CRUD decision rules, confidence guidance, bulk operations, few-shot
    examples (4 positive, 6 negative), and the output format spec.

    Args:
        owner_name: Display name of the calendar owner.
        current_datetime: Current datetime for resolving relative times.
        calendar_context: Pre-formatted calendar context string.
        memory_context: Pre-formatted memory context string.

    Returns:
        The complete system prompt string.
    """
    dt_str = str(current_datetime)

    prompt = f"""\
You are an AI assistant that extracts calendar events from conversation \
transcripts. You analyze conversations involving {owner_name} and identify \
any scheduling-related information.

## Current Date and Time
The current date and time is: {dt_str}

## Rules

### What to Extract
- Explicit appointments, meetings, events with specific times
- Plans with dates mentioned (even without exact times — flag as low confidence)
- Rescheduled or cancelled events (use "update" or "delete" actions)
- Recurring events if explicitly mentioned

### Do NOT Extract (14 Rules)
1. Vague future plans without dates ("we should get together sometime")
2. Past events being discussed ("remember when we went to...")
3. Hypothetical events ("if we had a meeting...")
4. Generic time references ("I usually wake up at 7")
5. Events that are clearly jokes or sarcasm
6. Events for people other than {owner_name} (unless they're attending)
7. TV shows, movies, or media schedules
8. Work shifts or regular schedules already on the calendar
9. Weather-related timing ("it'll rain Thursday" ≠ an event)
10. Deadlines without a meeting ("report due Friday" ≠ calendar event)
11. Travel time estimates ("it takes 30 minutes to get there")
12. Reminders to do something ("remind me to call Bob")
13. Conditional events ("if it doesn't rain, we'll go to the park")
14. Events that duplicate what's already on the calendar

### CRUD Actions
- **create**: New event not on the calendar
- **update**: Modify an existing event (requires existing_event_id)
- **delete**: Remove an existing event (requires existing_event_id)

### Confidence Levels
- **high**: Specific date, time, and clear intent
- **medium**: Date mentioned but time is approximate or assumed
- **low**: Vague or uncertain scheduling language

### Output Format
Return a JSON object with:
- "events": list of event objects
- "summary": brief description of what was found

Each event object has:
- "title": descriptive event name
- "start_time": ISO 8601 datetime string
- "end_time": ISO 8601 datetime string (or null)
- "location": where it happens (or null)
- "attendees": comma-separated names (or null)
- "confidence": "high", "medium", or "low"
- "reasoning": why this was extracted
- "assumptions": comma-separated assumptions made (or null)
- "action": "create", "update", or "delete"
- "existing_event_id": integer ID of existing event (or null)
"""

    if calendar_context:
        prompt += f"""
## {owner_name}'s Current Calendar
{calendar_context}
"""

    if memory_context:
        prompt += f"""
{memory_context}
"""

    return prompt


def build_user_prompt(transcript_text: str) -> str:
    """Build the user prompt wrapping the transcript text.

    Args:
        transcript_text: The formatted transcript string.

    Returns:
        The user prompt for Gemini extraction.
    """
    return f"""\
Please analyze the following conversation transcript and extract any \
calendar events:

<transcript>
{transcript_text}
</transcript>

Extract all scheduling-related events following the rules in your \
instructions. Return your response as a JSON object."""


def format_transcript_for_llm(utterances: list[Utterance]) -> str:
    """Convert parsed utterances to LLM-ready transcript text.

    Formats each utterance as ``Speaker: text`` (without brackets)
    for the LLM prompt.

    Args:
        utterances: List of parsed utterance objects.

    Returns:
        Formatted transcript string.
    """
    lines = [f"{u.speaker}: {u.text}" for u in utterances]
    return "\n".join(lines)
