"""Google Calendar authentication (stub).

The real implementation uses ``google-auth-oauthlib`` to manage
OAuth2 credentials with token refresh.  This stub exports the
function signature so that ``scheduling.pipeline`` can import it
without error during ``--dry-run`` execution.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any


def get_calendar_credentials(
    credentials_path: Path,
    token_path: Path,
) -> Any:
    """Obtain Google Calendar OAuth2 credentials.

    Stub — raises :class:`NotImplementedError` when called outside
    dry-run mode.

    Args:
        credentials_path: Path to ``credentials.json``.
        token_path: Path to ``token.json``.

    Returns:
        OAuth2 ``Credentials`` object.

    Raises:
        NotImplementedError: Always (stub).
    """
    raise NotImplementedError(
        "Calendar auth stub — set up credentials.json and token.json "
        "to enable live calendar sync."
    )
