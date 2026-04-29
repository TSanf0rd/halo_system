"""Device service functions — Anchor, Tag, and AnchorTagAssociation CRUD."""

import random

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from backend.accounts.models import Account
from backend.core.exceptions import (
    AccessDeniedError,
    AlreadyExistsError,
    NotFoundError,
    ValidationError,
)
from backend.devices.models import Anchor, AnchorTagAssociation, Tag


# ---------------------------------------------------------------------------
# Visibility / owner coupling helpers
# ---------------------------------------------------------------------------


def _validate_visibility_owner(visibility: str, owner_account_id: str | None) -> None:
    """Enforce visibility/owner coupling rules."""
    if visibility not in ("public", "private"):
        raise ValidationError(
            f"visibility must be 'public' or 'private', got '{visibility}'"
        )
    if visibility == "public" and owner_account_id is not None:
        raise ValidationError("Public anchors must not have an owner_account_id")
    if visibility == "private" and owner_account_id is None:
        raise ValidationError("Private anchors require an owner_account_id")


def _validate_account_exists(session: Session, account_id: str) -> None:
    """Raise NotFoundError if account does not exist."""
    if not session.get(Account, account_id):
        raise NotFoundError(f"Account '{account_id}' not found")


# ---------------------------------------------------------------------------
# Patchable field allowlists
# ---------------------------------------------------------------------------

_ANCHOR_PATCHABLE_FIELDS = frozenset({
    "label", "visibility", "owner_account_id", "signal_threshold", "status",
})

_TAG_PATCHABLE_FIELDS = frozenset({"label", "status", "hardware_id"})


def _validate_hardware_id(session: Session, hardware_id: int | None) -> None:
    """Validate that hardware_id is a valid uint16.

    Uniqueness is enforced by the DB unique constraint; callers must rely on
    _flush_tag_or_raise to translate IntegrityError into AlreadyExistsError.
    """
    if hardware_id is None:
        return
    if not isinstance(hardware_id, int) or hardware_id < 1 or hardware_id > 65535:
        raise ValidationError(
            f"hardware_id must be an integer between 1 and 65535, got {hardware_id!r}"
        )


def _generate_hardware_id(session: Session) -> int:
    """Generate a random unique uint16 hardware_id.

    Reads all existing IDs in a single query and picks from the complement.
    Callers must still use _flush_tag_or_raise to guard the tiny race window.
    """
    existing_ids = {
        row[0]
        for row in session.exec(select(Tag.hardware_id)).all()
        if row[0] is not None
    }
    available = set(range(1, 65536)) - existing_ids
    if not available:
        raise AlreadyExistsError("No free hardware_id values remain")
    return random.choice(list(available))


def _flush_tag_or_raise(session: Session, hardware_id: int | None) -> None:
    """Flush the session and translate a hardware_id unique-constraint
    violation into AlreadyExistsError. Closes the TOCTOU window between
    _validate_hardware_id and the actual INSERT/UPDATE."""
    try:
        session.flush()
    except IntegrityError as exc:
        session.rollback()
        msg = str(exc.orig).lower()
        if "hardware_id" in msg or "uq_tags_hardware_id" in msg or "unique" in msg:
            raise AlreadyExistsError(
                f"hardware_id {hardware_id} is already in use"
            ) from exc
        raise


# ---------------------------------------------------------------------------
# Anchor service
# ---------------------------------------------------------------------------


def create_anchor(session: Session, **kwargs) -> Anchor:
    """Create an anchor. Validates visibility/owner coupling."""
    visibility = kwargs.get("visibility", "public")
    owner_account_id = kwargs.get("owner_account_id")
    _validate_visibility_owner(visibility, owner_account_id)

    if owner_account_id is not None:
        _validate_account_exists(session, owner_account_id)

    anchor = Anchor(**kwargs)
    session.add(anchor)
    session.flush()
    session.refresh(anchor)
    return anchor


def get_anchor(session: Session, anchor_id: str) -> Anchor:
    """Get an anchor by ID. Raises NotFoundError if not found."""
    anchor = session.get(Anchor, anchor_id)
    if not anchor:
        raise NotFoundError(f"Anchor '{anchor_id}' not found")
    return anchor


def list_anchors_for_account(session: Session, account_id: str) -> list[Anchor]:
    """Return all public anchors plus private anchors owned by account."""
    stmt = select(Anchor).where(
        (Anchor.visibility == "public")
        | (Anchor.owner_account_id == account_id)
    )
    return list(session.exec(stmt).all())


def update_anchor(session: Session, anchor_id: str, **kwargs) -> Anchor:
    """Partial-update an anchor. Enforces visibility/owner coupling on change."""
    anchor = session.get(Anchor, anchor_id)
    if not anchor:
        raise NotFoundError(f"Anchor '{anchor_id}' not found")

    # Reject fields that are not patchable
    disallowed = set(kwargs.keys()) - _ANCHOR_PATCHABLE_FIELDS
    if disallowed:
        raise ValidationError(
            f"Cannot patch fields: {sorted(disallowed)}. "
            f"Patchable fields: {sorted(_ANCHOR_PATCHABLE_FIELDS)}"
        )

    # Determine effective visibility and owner after update
    new_visibility = kwargs.get("visibility", anchor.visibility)
    new_owner = kwargs.get("owner_account_id", anchor.owner_account_id)

    # Visibility change rules
    if "visibility" in kwargs:
        if kwargs["visibility"] == "public":
            # Changing to public: null out owner
            new_owner = None
            kwargs["owner_account_id"] = None
        elif kwargs["visibility"] == "private":
            # Changing to private: owner must be provided in request
            if "owner_account_id" not in kwargs or kwargs["owner_account_id"] is None:
                raise ValidationError(
                    "Changing visibility to 'private' requires owner_account_id"
                )
            new_owner = kwargs["owner_account_id"]

    _validate_visibility_owner(new_visibility, new_owner)

    if new_owner is not None:
        _validate_account_exists(session, new_owner)

    for key, value in kwargs.items():
        setattr(anchor, key, value)

    session.add(anchor)
    session.flush()
    session.refresh(anchor)
    return anchor


def delete_anchor(session: Session, anchor_id: str) -> None:
    """Delete an anchor. Cascades to associations via FK constraints."""
    anchor = session.get(Anchor, anchor_id)
    if not anchor:
        raise NotFoundError(f"Anchor '{anchor_id}' not found")
    session.delete(anchor)
    session.flush()


# ---------------------------------------------------------------------------
# Tag service
# ---------------------------------------------------------------------------


def create_tag(session: Session, account_id: str, **kwargs) -> Tag:
    """Create a tag for an account. Auto-generates hardware_id if not provided."""
    _validate_account_exists(session, account_id)
    hardware_id = kwargs.get("hardware_id")
    if hardware_id is not None:
        _validate_hardware_id(session, hardware_id)
    else:
        kwargs["hardware_id"] = _generate_hardware_id(session)
    tag = Tag(account_id=account_id, **kwargs)
    session.add(tag)
    _flush_tag_or_raise(session, kwargs.get("hardware_id"))
    session.refresh(tag)
    return tag


def get_tag(session: Session, tag_id: str) -> Tag:
    """Get a tag by ID. Raises NotFoundError if not found."""
    tag = session.get(Tag, tag_id)
    if not tag:
        raise NotFoundError(f"Tag '{tag_id}' not found")
    return tag


def list_tags_for_account(session: Session, account_id: str) -> list[Tag]:
    """Return all tags for an account."""
    stmt = select(Tag).where(Tag.account_id == account_id)
    return list(session.exec(stmt).all())


def update_tag(session: Session, tag_id: str, **kwargs) -> Tag:
    """Partial-update a tag."""
    tag = session.get(Tag, tag_id)
    if not tag:
        raise NotFoundError(f"Tag '{tag_id}' not found")

    # Reject fields that are not patchable
    disallowed = set(kwargs.keys()) - _TAG_PATCHABLE_FIELDS
    if disallowed:
        raise ValidationError(
            f"Cannot patch fields: {sorted(disallowed)}. "
            f"Patchable fields: {sorted(_TAG_PATCHABLE_FIELDS)}"
        )

    if "hardware_id" in kwargs:
        new_hw = kwargs["hardware_id"]
        if new_hw is not None and new_hw != tag.hardware_id:
            _validate_hardware_id(session, new_hw)

    for key, value in kwargs.items():
        setattr(tag, key, value)

    session.add(tag)
    _flush_tag_or_raise(session, kwargs.get("hardware_id", tag.hardware_id))
    session.refresh(tag)
    return tag


def delete_tag(session: Session, tag_id: str) -> None:
    """Delete a tag. Cascades to associations via FK constraints."""
    tag = session.get(Tag, tag_id)
    if not tag:
        raise NotFoundError(f"Tag '{tag_id}' not found")
    session.delete(tag)
    session.flush()


# ---------------------------------------------------------------------------
# Association service
# ---------------------------------------------------------------------------


def _can_see_anchor(session: Session, tag_id: str, anchor_id: str) -> bool:
    """Check if the tag's account can see the anchor (public or owned)."""
    tag = session.get(Tag, tag_id)
    if not tag:
        return False
    anchor = session.get(Anchor, anchor_id)
    if not anchor:
        return False
    if anchor.visibility == "public":
        return True
    return anchor.owner_account_id == tag.account_id


def link_tag_to_anchor(
    session: Session, anchor_id: str, tag_id: str
) -> AnchorTagAssociation:
    """Link a tag to an anchor. Validates access and uniqueness."""
    # Verify both exist
    anchor = session.get(Anchor, anchor_id)
    if not anchor:
        raise NotFoundError(f"Anchor '{anchor_id}' not found")
    tag = session.get(Tag, tag_id)
    if not tag:
        raise NotFoundError(f"Tag '{tag_id}' not found")

    # Access check: tag's account must be able to see the anchor
    if not _can_see_anchor(session, tag_id, anchor_id):
        raise AccessDeniedError(
            f"Tag's account cannot access anchor '{anchor_id}'"
        )

    # Duplicate check
    existing = session.get(AnchorTagAssociation, (anchor_id, tag_id))
    if existing:
        raise AlreadyExistsError(
            f"Association between anchor '{anchor_id}' and tag '{tag_id}' already exists"
        )

    assoc = AnchorTagAssociation(anchor_id=anchor_id, tag_id=tag_id)
    session.add(assoc)
    try:
        session.flush()
    except IntegrityError as exc:
        session.rollback()
        msg = str(exc.orig).lower()
        if "unique" in msg or "duplicate" in msg or "primary" in msg:
            raise AlreadyExistsError(
                f"Association between anchor '{anchor_id}' and tag '{tag_id}' already exists"
            ) from exc
        raise
    session.refresh(assoc)
    return assoc


def unlink_tag_from_anchor(
    session: Session, anchor_id: str, tag_id: str
) -> None:
    """Remove the association between a tag and an anchor."""
    assoc = session.get(AnchorTagAssociation, (anchor_id, tag_id))
    if not assoc:
        raise NotFoundError(
            f"No association between anchor '{anchor_id}' and tag '{tag_id}'"
        )
    session.delete(assoc)
    session.flush()


def list_associations_for_anchor(
    session: Session, anchor_id: str
) -> list[AnchorTagAssociation]:
    """List all tag associations for an anchor."""
    stmt = select(AnchorTagAssociation).where(
        AnchorTagAssociation.anchor_id == anchor_id
    )
    return list(session.exec(stmt).all())


def list_associations_for_tag(
    session: Session, tag_id: str
) -> list[AnchorTagAssociation]:
    """List all anchor associations for a tag."""
    stmt = select(AnchorTagAssociation).where(
        AnchorTagAssociation.tag_id == tag_id
    )
    return list(session.exec(stmt).all())
