// Static fixture data for the visual mockup. No backend, no MSW — pages call
// `getMockData(accountId)` and read `{ account, tags, anchors }`.
//
// Contract (from epic spec):
//   - `acc-1`     → populated Account + 3–5 hand-written tags + 3–5 anchors.
//   - `acc-empty` → populated Account but empty tags/anchors arrays (drives the
//                   empty-state UI, reachable at `/accounts/acc-empty/portal`
//                   without source edits).
//   - any other id → safe empty shape (synthesized placeholder Account, empty
//                    arrays). NEVER throws. This is what lets the navbar derive
//                    `accountId` from `useParams()` for arbitrary URLs without
//                    blowing up the page.
//
// Field shapes mirror the backend SQLModel tables in
// `backend/accounts/models.py` and `backend/devices/models.py` so swapping in
// real data later is a drop-in.
//
// Dates are ISO-8601 strings (what the backend serialises) so the Portal can
// format them with `new Date(...).toLocaleDateString()`.

export interface MockAccount {
  id: string;
  email: string;
  patient_name: string;
  patient_age: number;
  patient_diagnosis_stage: string;
  patient_notes: string;
  caretaker_name: string | null;
  caretaker_email: string | null;
}

export interface MockTag {
  id: string;
  label: string;
  hardware_id: number | null;
  created_at: string;
}

export interface MockAnchor {
  id: string;
  label: string;
  visibility: 'public' | 'private';
  owner_account_id: string | null;
}

export interface MockData {
  account: MockAccount;
  tags: MockTag[];
  anchors: MockAnchor[];
}

const ACC_1: MockAccount = {
  id: 'acc-1',
  email: 'jane.doe@example.com',
  patient_name: 'Jane Doe',
  patient_age: 72,
  patient_diagnosis_stage: 'moderate',
  patient_notes:
    'Tends to wander after dinner. Calmest with classical music. Daughter visits Sundays.',
  caretaker_name: 'Robert Doe',
  caretaker_email: 'robert.doe@example.com',
};

const ACC_1_TAGS: MockTag[] = [
  {
    id: 'tag-1',
    label: 'Bedroom Tag',
    hardware_id: 10001,
    created_at: '2026-01-12T14:30:00Z',
  },
  {
    id: 'tag-2',
    label: 'Front Door Tag',
    hardware_id: 10002,
    created_at: '2026-02-03T09:15:00Z',
  },
  {
    id: 'tag-3',
    label: 'Kitchen Tag',
    hardware_id: 10003,
    created_at: '2026-02-20T17:45:00Z',
  },
  {
    id: 'tag-4',
    label: 'Backyard Tag',
    hardware_id: null,
    created_at: '2026-03-08T11:00:00Z',
  },
];

const ACC_1_ANCHORS: MockAnchor[] = [
  {
    id: 'anchor-1',
    label: 'Living Room Anchor',
    visibility: 'private',
    owner_account_id: 'acc-1',
  },
  {
    id: 'anchor-2',
    label: 'Garage Anchor',
    visibility: 'private',
    owner_account_id: 'acc-1',
  },
  {
    id: 'anchor-3',
    label: 'Front Porch Anchor',
    visibility: 'public',
    owner_account_id: 'acc-1',
  },
  {
    id: 'anchor-4',
    label: 'Neighborhood Mailbox Anchor',
    visibility: 'public',
    owner_account_id: 'acc-7',
  },
];

const ACC_EMPTY: MockAccount = {
  id: 'acc-empty',
  email: 'empty@example.com',
  patient_name: 'New Patient',
  patient_age: 65,
  patient_diagnosis_stage: 'early',
  patient_notes: '',
  caretaker_name: null,
  caretaker_email: null,
};

function emptyAccount(accountId: string): MockAccount {
  // Synthesised placeholder for unknown accountIds. Mirrors `acc-empty` in
  // shape but keys on the requested id so Settings still pre-fills sensibly
  // (e.g. routing URL stays consistent with `account.id`).
  return {
    id: accountId,
    email: '',
    patient_name: '',
    patient_age: 0,
    patient_diagnosis_stage: '',
    patient_notes: '',
    caretaker_name: null,
    caretaker_email: null,
  };
}

export function getMockData(accountId: string | undefined): MockData {
  if (accountId === 'acc-1') {
    return { account: ACC_1, tags: ACC_1_TAGS, anchors: ACC_1_ANCHORS };
  }
  if (accountId === 'acc-empty') {
    return { account: ACC_EMPTY, tags: [], anchors: [] };
  }
  // Safe empty fallback for unknown / undefined ids. Never throws — this is
  // what lets the navbar's `useParams()`-derived links survive arbitrary URLs.
  return { account: emptyAccount(accountId ?? 'unknown'), tags: [], anchors: [] };
}
