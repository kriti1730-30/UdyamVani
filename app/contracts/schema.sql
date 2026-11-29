CREATE TABLE profiles (
    id INTEGER PRIMARY KEY,
    wa_id TEXT,
    bsuid TEXT,
    pin_hash TEXT,
    role TEXT CHECK (role IN ('owner', 'family_helper', 'sahayak')),
    sahayak_pan_enc BLOB,
    language TEXT,
    mode TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX profiles_wa_id ON profiles (wa_id);

CREATE TABLE cases (
    id INTEGER PRIMARY KEY,
    profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    legacy_user_id INTEGER UNIQUE,
    pan_enc BLOB,
    business_type TEXT,
    stage TEXT,
    loan_route TEXT,
    status_token_view TEXT UNIQUE,
    status_token_approve TEXT UNIQUE,
    loan_approved_at TEXT,
    deleted_at TEXT,
    CHECK (status_token_view IS NULL OR status_token_approve IS NULL
           OR status_token_view != status_token_approve)
);
CREATE INDEX cases_profile ON cases (profile_id);

CREATE TABLE document_files (
    id INTEGER PRIMARY KEY,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    account_id TEXT,
    page_no INTEGER CHECK (page_no > 0),
    sha256 TEXT,
    wa_media_id TEXT,
    source TEXT CHECK (source IN ('whatsapp', 'aa', 'portal', 'web')),
    file_path_enc BLOB,
    received_at TEXT,
    superseded_by INTEGER,
    provenance_level TEXT CHECK (provenance_level IN ('L1', 'L2', 'L3', 'L4')),
    verification_status TEXT NOT NULL DEFAULT 'unverified'
        CHECK (verification_status IN ('verified', 'unverified', 'tamper_fail')),
    UNIQUE (document_id, sha256),
    UNIQUE (document_id, id),
    CHECK (superseded_by IS NULL OR superseded_by != id),
    FOREIGN KEY (document_id, superseded_by) REFERENCES document_files(document_id, id)
);

CREATE TABLE consents (
    id INTEGER PRIMARY KEY,
    case_id INTEGER NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('dpdp', 'aa', 'eri', 'loan_handoff')),
    docs_json TEXT,
    provenance_snapshot TEXT,
    lender TEXT,
    purpose TEXT,
    actor_wa_id TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('owner', 'family_helper', 'sahayak')),
    channel TEXT NOT NULL,
    confirm_method TEXT NOT NULL,
    contact_relationship TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (kind != 'loan_handoff' OR
           (role = 'owner' AND docs_json IS NOT NULL AND provenance_snapshot IS NOT NULL AND
            lender IS NOT NULL AND purpose IS NOT NULL))
);
CREATE INDEX consents_case ON consents (case_id);
CREATE TRIGGER consents_immutable BEFORE UPDATE ON consents
BEGIN
    SELECT RAISE(ABORT, 'Consent records are immutable');
END;
CREATE TRIGGER consents_no_replacement BEFORE INSERT ON consents
WHEN EXISTS (SELECT 1 FROM consents WHERE id = NEW.id)
BEGIN
    SELECT RAISE(ABORT, 'Consent records are immutable');
END;
CREATE TRIGGER consents_delete_with_case BEFORE DELETE ON consents
WHEN EXISTS (SELECT 1 FROM cases WHERE id = OLD.case_id)
BEGIN
    SELECT RAISE(ABORT, 'Remove consent records through case deletion');
END;
