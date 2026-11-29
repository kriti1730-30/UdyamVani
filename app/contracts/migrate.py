"""Install the H0–H3 SQLite contracts at cutover.

Run `python -m app.contracts.migrate PATH_TO_DATABASE` on a fresh database or
after foundation initialization. Field encryption stays with the owning lane.
An upgrade copies existing encrypted PANs and paths as opaque ciphertext.
An older status token, consent timestamp or 'verified' checklist item is
never promoted into evidence of identity, provenance or handoff approval.
"""

import argparse
from pathlib import Path
import sqlite3


REVISION = "h0_h3_borrower_cases_v1"
HANDOFF_REVISION = "h0_h3_handoff_binding_v2"
OLD_DOCUMENT_COLUMNS = {
    "id", "user_id", "code", "status", "file_path", "extracted_json",
    "checks_json", "received_at",
}


def _apply_schema(db: sqlite3.Connection) -> None:
    # sqlite3.executescript implicitly commits, including on a failed upgrade.
    statement = ""
    for line in Path(__file__).with_name("schema.sql").read_text(encoding="utf-8").splitlines(True):
        statement += line
        if sqlite3.complete_statement(statement):
            db.execute(statement)
            statement = ""
    if statement.strip():
        raise RuntimeError("Incomplete schema migration")


def _check_foundation(db: sqlite3.Connection, tables: set[str]) -> None:
    if not {"users", "profile", "documents"} <= tables:
        raise ValueError("Incomplete foundation schema")
    columns = {row[1] for row in db.execute("PRAGMA table_info(documents)")}
    if columns != OLD_DOCUMENT_COLUMNS:
        raise ValueError("Unsupported foundation documents schema")
    # The foundation has one ordinary index here. Never silently discard new
    # constraints, triggers or downstream references from another revision.
    for kind, name in db.execute(
        "SELECT type, name FROM sqlite_master WHERE tbl_name='documents' AND type!='table'"
    ):
        if (kind, name) != ("index", "ix_documents_user_id"):
            raise ValueError("Unrecognized documents index or trigger")
    for table in tables:
        references = db.execute("SELECT \"table\" FROM pragma_foreign_key_list(?)", (table,))
        if any(parent == "documents" for (parent,) in references):
            raise ValueError("Existing foreign key to legacy documents requires a later migration")


def _create_documents(db: sqlite3.Connection, foundation: bool) -> None:
    legacy_reference = "REFERENCES users(id)" if foundation else ""
    db.execute(f"""
        CREATE TABLE new_case_documents (
            id INTEGER PRIMARY KEY,
            user_id INTEGER {legacy_reference},
            code TEXT NOT NULL,
            status TEXT NOT NULL,
            file_path TEXT,
            extracted_json JSON,
            checks_json JSON,
            received_at TEXT,
            case_id INTEGER REFERENCES cases(id) ON DELETE CASCADE,
            owner_type TEXT CHECK (owner_type IN ('person', 'entity')),
            owner_id TEXT,
            account_id TEXT,
            period_from TEXT,
            period_to TEXT,
            provenance_level TEXT CHECK (provenance_level IN ('L1','L2','L3','L4')),
            verification_status TEXT NOT NULL DEFAULT 'unverified'
                CHECK (verification_status IN ('verified','unverified','tamper_fail')),
            CHECK (case_id IS NOT NULL OR user_id IS NOT NULL),
            CHECK (period_to IS NULL OR period_from IS NULL OR period_from <= period_to)
        )
    """)
    if foundation:
        db.execute("""
            INSERT INTO profiles (id, wa_id, language, mode, created_at)
            SELECT id, wa_id, language, mode, created_at FROM users
        """)
        db.execute("""
            INSERT INTO cases (
                profile_id, legacy_user_id, pan_enc, business_type, stage,
                loan_route, loan_approved_at, deleted_at
            )
            SELECT u.id, u.id, p.business_pan, p.business_type, u.stage,
                   p.route, u.loan_approved_at, u.deleted_at
            FROM users u LEFT JOIN profile p ON p.user_id = u.id
        """)
        db.execute("""
            INSERT INTO new_case_documents (
                id, user_id, code, status, file_path, extracted_json, checks_json,
                received_at, case_id
            )
            SELECT d.id, d.user_id, d.code, d.status, d.file_path, d.extracted_json,
                   d.checks_json, d.received_at, c.id
            FROM documents d JOIN cases c ON c.legacy_user_id = d.user_id
        """)
        if db.execute("SELECT count(*) FROM documents").fetchone() != db.execute(
            "SELECT count(*) FROM new_case_documents"
        ).fetchone():
            raise ValueError("A legacy document has no borrower")
        db.execute("DROP TABLE documents")
    db.execute("ALTER TABLE new_case_documents RENAME TO documents")
    db.execute("CREATE INDEX ix_documents_user_id ON documents(user_id)")
    db.execute("CREATE INDEX documents_case ON documents(case_id, code)")
    db.execute("""
        CREATE UNIQUE INDEX documents_account_window ON documents(
            case_id, code, owner_type, owner_id, account_id, period_from, period_to
        ) WHERE code='D4'
    """)
    if foundation:
        db.execute("""
            INSERT INTO document_files (document_id, file_path_enc, received_at, source)
            SELECT d.id, d.file_path, d.received_at,
                   CASE u.channel WHEN 'meta' THEN 'whatsapp' WHEN 'web' THEN 'web' END
            FROM documents d JOIN users u ON u.id = d.user_id
            WHERE d.file_path IS NOT NULL
        """)


def migrate(db: sqlite3.Connection) -> None:
    """Apply once, atomically. Caller owns an idle SQLite connection."""
    if db.in_transaction:
        raise ValueError("Migration needs an idle connection")
    db.execute("PRAGMA foreign_keys = ON")
    db.execute("BEGIN IMMEDIATE")
    try:
        db.execute("CREATE TABLE IF NOT EXISTS contract_migrations (revision TEXT PRIMARY KEY)")
        installed = db.execute("SELECT revision FROM contract_migrations").fetchall()
        revisions = {row[0] for row in installed}
        if revisions not in (set(), {REVISION}, {REVISION, HANDOFF_REVISION}):
            raise ValueError("Unrecognized contract revision")
        if not installed:
            tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            foundation = bool(tables & {"users", "documents", "profile"})
            if foundation:
                _check_foundation(db, tables)
            _apply_schema(db)
            _create_documents(db, foundation)
            if db.execute("PRAGMA foreign_key_check").fetchone():
                raise ValueError("Foreign key validation failed")
            db.execute("INSERT INTO contract_migrations VALUES (?)", (REVISION,))
        if HANDOFF_REVISION not in revisions:
            db.execute("ALTER TABLE consents ADD COLUMN binding_snapshot_enc BLOB")
            db.execute("ALTER TABLE consents ADD COLUMN approval_request_id TEXT")
            db.execute("CREATE UNIQUE INDEX consent_approval_request ON consents(approval_request_id)")
            db.execute("""
                CREATE TRIGGER prevent_approval_replay BEFORE INSERT ON consents
                WHEN EXISTS (SELECT 1 FROM consents WHERE approval_request_id=NEW.approval_request_id)
                BEGIN
                    SELECT RAISE(ABORT, 'Approval already recorded');
                END
            """)
            db.execute("""
                CREATE TRIGGER require_handoff_binding BEFORE INSERT ON consents
                WHEN NEW.kind='loan_handoff' AND (
                    NEW.binding_snapshot_enc IS NULL OR NEW.approval_request_id IS NULL
                )
                BEGIN
                    SELECT RAISE(ABORT, 'Handoff needs a bound request and borrower confirmation');
                END
            """)
            db.execute("INSERT INTO contract_migrations VALUES (?)", (HANDOFF_REVISION,))
        db.commit()
    except BaseException:
        db.rollback()
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    with sqlite3.connect(parser.parse_args().database) as connection:
        migrate(connection)
