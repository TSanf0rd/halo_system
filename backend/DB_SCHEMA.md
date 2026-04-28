# Backend DB Schema

Current backend database schema as defined by the SQLModel models and Alembic
migrations.

```mermaid
erDiagram
    ACCOUNTS {
        string id PK
        datetime created_at
        datetime updated_at
        string email UK
        string patient_name
        int patient_age
        string patient_diagnosis_stage
        string patient_notes
        string caretaker_name
        string caretaker_email
    }

    ANCHORS {
        string id PK
        datetime created_at
        datetime updated_at
        string label
        string visibility
        string owner_account_id FK
        float signal_threshold
        string status
    }

    TAGS {
        string id PK
        datetime created_at
        datetime updated_at
        string account_id FK
        int hardware_id UK
        string label
        string status
    }

    ANCHOR_TAG_ASSOCIATIONS {
        string anchor_id PK, FK
        string tag_id PK, FK
        datetime created_at
    }

    CALENDARS {
        string id PK
        datetime created_at
        datetime updated_at
        string account_id FK
        string provider
        string external_calendar_id
        string sync_status
        datetime last_synced_at
    }

    NOTIFICATION_PREFERENCES {
        string id PK
        datetime created_at
        datetime updated_at
        string account_id FK
        string alert_email
        json alert_types
    }

    ACCOUNTS ||--o{ TAGS : owns
    ACCOUNTS ||--o{ CALENDARS : owns
    ACCOUNTS ||--o{ NOTIFICATION_PREFERENCES : owns
    ACCOUNTS ||--o{ ANCHORS : owns_private
    ANCHORS ||--o{ ANCHOR_TAG_ASSOCIATIONS : links
    TAGS ||--o{ ANCHOR_TAG_ASSOCIATIONS : links
```

Notes:

- `accounts.email` is unique.
- `tags.hardware_id` is unique and nullable; the service auto-generates it when omitted.
- `anchor_tag_associations` uses a composite primary key of `anchor_id` and `tag_id`.
- Account deletion cascades to tags, calendars, notification preferences, and private anchors.
- Anchor or tag deletion cascades to matching anchor-tag associations.

## Proposed Schema

This proposal separates device configuration from telemetry. Tags only
broadcast; anchors report observed tags to the backend in periodic batches.

```mermaid
erDiagram
    ACCOUNTS {
        string id PK
        datetime created_at
        datetime updated_at
        string email UK
        string patient_name
        int patient_age
        string patient_diagnosis_stage
        string patient_notes
        string caretaker_name
        string caretaker_email
    }

    ANCHORS {
        string id PK
        datetime created_at
        datetime updated_at
        string owner_account_id FK
        string label
        float signal_threshold
        string status
        float latitude
        float longitude
        datetime last_seen_at
    }

    TAGS {
        string id PK
        datetime created_at
        datetime updated_at
        string account_id FK
        int hardware_id UK
        string label
        string status
    }

    ANCHOR_PING_BATCHES {
        string id PK
        datetime created_at
        string anchor_id FK
        datetime observed_at
        int observed_count
        json payload
    }

    ANCHOR_TAG_OBSERVATIONS {
        string id PK
        datetime created_at
        string batch_id FK
        string anchor_id FK
        string tag_id FK
        int hardware_id
        datetime observed_at
    }

    TAG_LOCATION_STATES {
        string tag_id PK, FK
        string anchor_id FK
        datetime observed_at
        string status
    }

    CALENDARS {
        string id PK
        datetime created_at
        datetime updated_at
        string account_id FK
        string provider
        string external_calendar_id
        string sync_status
        datetime last_synced_at
    }

    NOTIFICATION_PREFERENCES {
        string id PK
        datetime created_at
        datetime updated_at
        string account_id FK
        string alert_email
        json alert_types
    }

    ACCOUNTS ||--o{ TAGS : owns
    ACCOUNTS ||--o{ ANCHORS : owns
    ACCOUNTS ||--o{ CALENDARS : owns
    ACCOUNTS ||--o{ NOTIFICATION_PREFERENCES : owns
    ANCHORS ||--o{ ANCHOR_PING_BATCHES : sends
    ANCHOR_PING_BATCHES ||--o{ ANCHOR_TAG_OBSERVATIONS : contains
    ANCHORS ||--o{ ANCHOR_TAG_OBSERVATIONS : reports
    TAGS ||--o{ ANCHOR_TAG_OBSERVATIONS : observed
    TAGS ||--|| TAG_LOCATION_STATES : has_current_location
    ANCHORS ||--o{ TAG_LOCATION_STATES : last_seen_at
```

Proposed notes:

- `anchors.visibility` is removed; anchors are account-owned physical devices.
- `anchors.latitude` and `anchors.longitude` identify the anchor's physical location.
- `anchor_ping_batches` records one backend report from an anchor, expected roughly once per minute.
- `anchor_tag_observations` records one normalized row per tag observed in a batch.
- `tag_location_states` is the current/latest location state projection for fast lookups.
- Backend batch ingestion resolves each `hardware_id` to `tags.id` and verifies the anchor and tag belong to the same account.
- `anchor_ping_batches.payload` can store a compact JSON snapshot of the submitted payload for debugging/audit while normalized observation rows remain the source of truth.
- RSSI and battery readings are intentionally omitted for now.
