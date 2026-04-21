# API Spec

REST API built with FastAPI. All responses are JSON. Base path: `/api/v1`.

**Source of truth:** This document describes canonical request/response shapes
and rules that aren't obvious from the code. For exhaustive per-field
validation, always check **Swagger at `/docs`** — it's auto-generated from the
Pydantic schemas and cannot drift. If this document and Swagger disagree,
Swagger wins.

---

## Route index

**[Accounts](#accounts)**

| Method | Path | Purpose |
|---|---|---|
| `POST` | [`/accounts`](#post-accounts) | Create account |
| `GET` | [`/accounts`](#get-accounts) | List all accounts |
| `GET` | [`/accounts/{id}`](#get-accountsid) | Get account |
| `PATCH` | [`/accounts/{id}`](#patch-accountsid) | Update account |
| `DELETE` | [`/accounts/{id}`](#delete-accountsid) | Delete account (cascades) |

**[Anchors](#anchors)**

| Method | Path | Purpose |
|---|---|---|
| `POST` | [`/anchors`](#post-anchors) | Register anchor |
| `GET` | [`/anchors?account_id=…`](#get-anchors) | List anchors visible to an account |
| `GET` | [`/anchors/{id}`](#get-anchorsid) | Get anchor |
| `PATCH` | [`/anchors/{id}`](#patch-anchorsid) | Update anchor |
| `DELETE` | [`/anchors/{id}`](#delete-anchorsid) | Delete anchor (cascades associations) |

**[Tags](#tags)**

| Method | Path | Purpose |
|---|---|---|
| `POST` | [`/tags`](#post-tags) | Register tag |
| `GET` | [`/tags?account_id=…`](#get-tags) | List tags for an account |
| `GET` | [`/tags/{id}`](#get-tagsid) | Get tag |
| `PATCH` | [`/tags/{id}`](#patch-tagsid) | Update tag |
| `DELETE` | [`/tags/{id}`](#delete-tagsid) | Delete tag (cascades associations) |

**[Anchor–Tag Associations](#anchortag-associations)**

| Method | Path | Purpose |
|---|---|---|
| `POST` | [`/anchors/{anchor_id}/tags/{tag_id}`](#post-anchorsanchor_idtagstag_id) | Link tag to anchor |
| `DELETE` | [`/anchors/{anchor_id}/tags/{tag_id}`](#delete-anchorsanchor_idtagstag_id) | Unlink tag from anchor |
| `GET` | [`/anchors/{anchor_id}/tags`](#get-anchorsanchor_idtags) | List tags linked to anchor |
| `GET` | [`/tags/{tag_id}/anchors`](#get-tagstag_idanchors) | List anchors linked to tag |

**[Calendars](#calendars)**

| Method | Path | Purpose |
|---|---|---|
| `POST` | [`/calendars`](#post-calendars) | Add calendar |
| `GET` | [`/calendars`](#get-calendars) | List calendars (optional filter) |
| `GET` | [`/calendars/{id}`](#get-calendarsid) | Get calendar |
| `PATCH` | [`/calendars/{id}`](#patch-calendarsid) | Update sync state |
| `DELETE` | [`/calendars/{id}`](#delete-calendarsid) | Remove calendar |

**[Notification Preferences](#notification-preferences)**

| Method | Path | Purpose |
|---|---|---|
| `POST` | [`/notifications/preferences`](#post-notificationspreferences) | Create preference |
| `GET` | [`/notifications/preferences`](#get-notificationspreferences) | List preferences (optional filter) |
| `GET` | [`/notifications/preferences/{id}`](#get-notificationspreferencesid) | Get preference |
| `PATCH` | [`/notifications/preferences/{id}`](#patch-notificationspreferencesid) | Update preference |
| `DELETE` | [`/notifications/preferences/{id}`](#delete-notificationspreferencesid) | Delete preference |

**[Admin dump routes](#admin-dump-routes)**

| Method | Path | Purpose |
|---|---|---|
| `GET` | [`/admin/*`](#admin-dump-routes) | Full-table dumps for debug UI (no auth) |

---

## Conventions

- **IDs** are UUID strings (36 chars, e.g. `fb305568-bd28-400c-b733-65bf6c978480`).
- **Timestamps** are UTC ISO-8601 with a `+00:00` offset (e.g. `2026-04-21T19:08:31.381705+00:00`). Applies to `created_at`, `updated_at`, `last_synced_at`.
- **PATCH** takes partial bodies — only fields present in the request are changed. Only `PATCH /calendars/{id}` rejects unknown fields with `422`; on the other four resources unknown fields are silently ignored (tracked in [#13](https://github.com/copper-head/halo_system/issues/13)).
- **DELETE** returns `204 No Content` on success with an empty body.
- **Errors** (see `backend/main.py` for mapping):
  - `404` — resource not found (or FK target missing, e.g. unknown `owner_account_id` or `account_id`)
  - `409` — uniqueness conflict (duplicate account `email`, re-linking an existing tag+anchor pair)
  - `403` — access denied (e.g., a tag trying to link to a private anchor it doesn't own)
  - `422` — request body/query fails Pydantic validation, invalid enum value (e.g. unknown `visibility`, unknown `alert_types`), or a domain rule violation (e.g. visibility/owner mismatch)

---

## Accounts

Root entity. Owns tags, calendars, notification preferences, and private anchors.
Deleting an account cascades to all of the above.

### `POST /accounts`

Create a new account.

**Request:**
```json
{
  "email": "patient@example.com",
  "patient_name": "Jane Doe",
  "patient_age": 72,
  "patient_diagnosis_stage": "early",
  "patient_notes": "",
  "caretaker_name": "John Doe",
  "caretaker_email": "john@example.com"
}
```

Required: `email`, `patient_name`, `patient_age`, `patient_diagnosis_stage`.
Optional: `patient_notes` (default `""`), `caretaker_name`, `caretaker_email`.

**Response `201`:**
```json
{
  "id": "fb305568-bd28-400c-b733-65bf6c978480",
  "email": "patient@example.com",
  "patient_name": "Jane Doe",
  "patient_age": 72,
  "patient_diagnosis_stage": "early",
  "patient_notes": "",
  "caretaker_name": "John Doe",
  "caretaker_email": "john@example.com",
  "created_at": "2026-04-21T19:08:31.381705+00:00",
  "updated_at": "2026-04-21T19:08:31.381714+00:00"
}
```

**Errors:** `409` if `email` already exists.

### `GET /accounts`

List all accounts. No query parameters, no pagination.

**Response `200`:** Array of account objects (same shape as `POST` response).

### `GET /accounts/{id}`

Fetch one account by UUID.

**Response `200`:** Account object. **`404`** if not found.

### `PATCH /accounts/{id}`

Partial update. Any omitted field is left unchanged.

**Request (all fields optional):**
```json
{
  "patient_notes": "Started new medication",
  "caretaker_email": "newcaretaker@example.com"
}
```

Patchable fields: `email`, `patient_name`, `patient_age`, `patient_diagnosis_stage`, `patient_notes`, `caretaker_name`, `caretaker_email`.

**Response `200`:** Updated account object. **`404`** if not found, **`409`** on email uniqueness conflict.

### `DELETE /accounts/{id}`

Deletes the account and cascades to every tag, calendar, notification preference,
and private anchor owned by it. Public anchors are **not** deleted.

**Response `204`:** empty body. **`404`** if not found.

---

## Anchors

Stationary proximity receivers. Two flavors:

- **Public** (`visibility: "public"`) — no owner, visible to every account. `owner_account_id` must be `null`.
- **Private** (`visibility: "private"`) — owned by one account (`owner_account_id` required), not visible to others.

Creating or updating an anchor with a mismatched visibility/owner pair returns
`422`. Public anchors cannot be given an owner; private anchors cannot drop
theirs.

### `POST /anchors`

Register a new anchor.

**Request (public):**
```json
{
  "label": "Front door",
  "visibility": "public"
}
```

**Request (private):**
```json
{
  "label": "Bedside",
  "visibility": "private",
  "owner_account_id": "fb305568-bd28-400c-b733-65bf6c978480",
  "signal_threshold": -68.0,
  "status": "active"
}
```

Required: `label`. Defaults: `visibility="public"`, `signal_threshold=-70.0`, `status="active"`.

**Response `201`:**
```json
{
  "id": "2d03f4b1-9e3e-4c7a-aa87-97dbde3ef6f2",
  "label": "Front door",
  "visibility": "public",
  "owner_account_id": null,
  "signal_threshold": -70.0,
  "status": "active",
  "created_at": "2026-04-21T19:10:00.000000+00:00",
  "updated_at": "2026-04-21T19:10:00.000000+00:00"
}
```

**Errors:** `422` if the visibility/owner pair is invalid; `404` if `owner_account_id` references a nonexistent account.

### `GET /anchors`

List anchors **visible to a specific account** — all public anchors plus any
private anchors owned by that account.

**Required query parameter:** `account_id`. Omitting it returns `422`.

```
GET /api/v1/anchors?account_id=fb305568-bd28-400c-b733-65bf6c978480
```

**Response `200`:** Array of anchor objects.

### `GET /anchors/{id}`

Fetch one anchor by UUID. No visibility check — returns any anchor by ID.

**Response `200`:** Anchor object. **`404`** if not found.

### `PATCH /anchors/{id}`

Partial update. Patchable fields: `label`, `visibility`, `owner_account_id`, `signal_threshold`, `status`.

**Visibility-change rules** (enforced in `backend/devices/service.py:107`):
- Changing `visibility` to `"public"` automatically clears `owner_account_id` to `null`.
- Changing `visibility` to `"private"` requires `owner_account_id` in the same request body; otherwise `422`.

**Response `200`:** Updated anchor object. **`404`** if the anchor doesn't exist *or* a new `owner_account_id` references a missing account. **`422`** on visibility/owner mismatch.

### `DELETE /anchors/{id}`

Deletes the anchor; the FK cascade removes all tag associations pointing at it.

**Response `204`:** empty body. **`404`** if not found.

---

## Tags

Patient-worn devices. Each tag belongs to exactly one account (`account_id`
required at creation, immutable thereafter). Deleting an account cascades to
its tags; deleting a tag cascades to its anchor associations.

### `POST /tags`

**Request:**
```json
{
  "account_id": "fb305568-bd28-400c-b733-65bf6c978480",
  "label": "Jane's keychain"
}
```

Required: `account_id`. Optional: `label` (nullable), `status` (default `"active"`).

**Response `201`:**
```json
{
  "id": "88ae12d4-3e1a-4a5f-b2f6-6d21d0b95dd1",
  "account_id": "fb305568-bd28-400c-b733-65bf6c978480",
  "label": "Jane's keychain",
  "status": "active",
  "created_at": "2026-04-21T19:11:00.000000+00:00",
  "updated_at": "2026-04-21T19:11:00.000000+00:00"
}
```

**Errors:** `404` if `account_id` references a nonexistent account.

### `GET /tags`

List all tags for a specific account.

**Required query parameter:** `account_id`. Omitting it returns `422`.

```
GET /api/v1/tags?account_id=fb305568-bd28-400c-b733-65bf6c978480
```

**Response `200`:** Array of tag objects.

### `GET /tags/{id}`

**Response `200`:** Tag object. **`404`** if not found.

### `PATCH /tags/{id}`

Partial update. Patchable fields: `label`, `status` only. Other fields (including `account_id`) are silently ignored — see [#13](https://github.com/copper-head/halo_system/issues/13).

**Response `200`:** Updated tag object. **`404`** if not found.

### `DELETE /tags/{id}`

Cascades to anchor associations via FK.

**Response `204`.** **`404`** if not found.

---

## Anchor–Tag Associations

Composite primary key `(anchor_id, tag_id)` — no UUID. These routes hang off the
anchor and tag prefixes for natural URL nesting.

**Access rule** (enforced in `backend/devices/service.py:222`): a tag may only
be linked to a **public** anchor *or* a **private** anchor owned by the tag's
account. Attempting anything else returns `403`.

### `POST /anchors/{anchor_id}/tags/{tag_id}`

Link a tag to an anchor. Body is empty.

**Response `201`:**
```json
{
  "anchor_id": "2d03f4b1-9e3e-4c7a-aa87-97dbde3ef6f2",
  "tag_id": "88ae12d4-3e1a-4a5f-b2f6-6d21d0b95dd1",
  "created_at": "2026-04-21T19:12:00.000000+00:00"
}
```

**Errors:**
- `404` if either the anchor or the tag doesn't exist
- `403` if the tag's account can't see the anchor (private anchor, different owner)
- `409` if the association already exists

### `DELETE /anchors/{anchor_id}/tags/{tag_id}`

Unlink. **Response `204`.** **`404`** if no such association.

### `GET /anchors/{anchor_id}/tags`

List association rows for one anchor. **Response `200`:** array of association objects. (Not a list of full tag objects — just the link rows.)

### `GET /tags/{tag_id}/anchors`

List association rows for one tag. Same shape as above.

---

## Calendars

External calendar metadata for scheduling sync. `provider` and
`external_calendar_id` are set at creation and **cannot be patched** — the only
patchable fields are `sync_status` and `last_synced_at`. Trying to PATCH
anything else returns `422` (enforced by `model_config = {"extra": "forbid"}`
in `backend/api/calendars.py:34`).

### `POST /calendars`

**Request:**
```json
{
  "account_id": "fb305568-bd28-400c-b733-65bf6c978480",
  "provider": "google",
  "external_calendar_id": "primary"
}
```

All three fields required.

**Response `201`:**
```json
{
  "id": "12f4c5b8-9a7d-4e0e-ad22-55a8a3c1f22e",
  "account_id": "fb305568-bd28-400c-b733-65bf6c978480",
  "provider": "google",
  "external_calendar_id": "primary",
  "sync_status": "syncing",
  "last_synced_at": null,
  "created_at": "2026-04-21T19:13:00.000000+00:00",
  "updated_at": "2026-04-21T19:13:00.000000+00:00"
}
```

### `GET /calendars`

List calendars, **optionally** filtered by account.

```
GET /api/v1/calendars                                      # all calendars
GET /api/v1/calendars?account_id=fb305568-bd28-400c-b733… # scoped
```

**Response `200`:** Array of calendar objects.

### `GET /calendars/{id}`

**Response `200`:** Calendar object. **`404`** if not found.

### `PATCH /calendars/{id}`

**Request (both fields optional, both patchable):**
```json
{
  "sync_status": "synced",
  "last_synced_at": "2026-04-21T19:15:00+00:00"
}
```

Attempting to patch `provider`, `external_calendar_id`, or `account_id` returns `422`.

**Response `200`:** Updated calendar object.

### `DELETE /calendars/{id}`

**Response `204`.** **`404`** if not found.

---

## Notification Preferences

Per-account alert routing. Stored under `/notifications/preferences`.

**`alert_types` normalization** (see `backend/notifications/service.py:29`):
- Valid values: `"mozo_departure"`, `"schedule_confirmation"`, `"schedule_conflict"`. Any other value returns `422`.
- Duplicates are removed, preserving input order.
- `"schedule_confirmation"` is **always appended** if not provided — users cannot opt out.

### `POST /notifications/preferences`

**Request:**
```json
{
  "account_id": "fb305568-bd28-400c-b733-65bf6c978480",
  "alert_email": "alerts@example.com",
  "alert_types": ["mozo_departure"]
}
```

All three fields required.

**Response `201`:**
```json
{
  "id": "44c19df7-0bae-4ad3-9c72-5e12f8a51b0b",
  "account_id": "fb305568-bd28-400c-b733-65bf6c978480",
  "alert_email": "alerts@example.com",
  "alert_types": ["mozo_departure", "schedule_confirmation"],
  "created_at": "2026-04-21T19:16:00.000000+00:00",
  "updated_at": "2026-04-21T19:16:00.000000+00:00"
}
```

Note `schedule_confirmation` auto-appended.

**Errors:** `404` if `account_id` doesn't exist; `422` on unknown alert type.

### `GET /notifications/preferences`

Optionally filtered by `account_id`.

```
GET /api/v1/notifications/preferences
GET /api/v1/notifications/preferences?account_id=fb305568-bd28-400c-b733…
```

**Response `200`:** Array of preference objects.

### `GET /notifications/preferences/{id}`

**Response `200`:** Preference object. **`404`** if not found.

### `PATCH /notifications/preferences/{id}`

Patchable fields: `alert_email`, `alert_types` only. Other fields are silently ignored — see [#13](https://github.com/copper-head/halo_system/issues/13).
`alert_types` is re-normalized on update (dedup + `schedule_confirmation` enforced).
Passing `alert_types: null` returns `422`.

**Response `200`:** Updated preference object. **`404`** if not found.

### `DELETE /notifications/preferences/{id}`

**Response `204`.** **`404`** if not found.

---

## Admin dump routes

Debug-only routes that return raw rows for the frontend table browser. **No
authentication. No authorization. No pagination — capped at 10 000 rows per
table.** These routes expose patient data and must be removed or gated behind
a private network boundary before any public deployment (see warning banner at
`backend/api/admin.py:1`).

| Method | Path | Returns |
|---|---|---|
| `GET` | `/admin/accounts` | All accounts |
| `GET` | `/admin/anchors` | All anchors (public + private) |
| `GET` | `/admin/tags` | All tags |
| `GET` | `/admin/associations` | All anchor-tag link rows |
| `GET` | `/admin/calendars` | All calendars |
| `GET` | `/admin/preferences` | All notification preferences |

Each returns a JSON array of the same row shape documented under its resource
section above.
