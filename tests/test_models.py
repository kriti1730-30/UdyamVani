from datetime import timedelta

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import inspect, text

from app import config
from app.db import EncryptionKeyMissing, decrypt_bytes, encrypt_bytes, get_engine, session_scope
from app.models import BusinessDoc, Document, Profile, User

# The tables and fields of "Data model" in 04_WHATSAPP_VOICE_TECH.md.
DATA_MODEL = {
    "users": "id channel wa_id web_session first_name language mode consent_at status_token stage "
    "created_at last_inbound_at loan_approved_at deleted_at",
    "profile": "user_id sector agri_purpose loan_type amount category route loan_history business_type "
    "business_pan gst_registered gst_scheme presumptive filed_itr_before audited who_files",
    "documents": "id user_id code status file_path extracted_json checks_json received_at "
    "case_id owner_type owner_id account_id period_from period_to provenance_level verification_status",
    "contract_migrations": "revision",
    "profiles": "id wa_id bsuid pin_hash role sahayak_pan_enc language mode created_at",
    "cases": "id profile_id legacy_user_id pan_enc business_type stage loan_route "
    "status_token_view status_token_approve loan_approved_at deleted_at",
    "document_files": "id document_id account_id page_no sha256 wa_media_id source file_path_enc "
    "received_at superseded_by provenance_level verification_status",
    "consents": "id case_id kind docs_json provenance_snapshot lender purpose actor_wa_id role "
    "channel confirm_method contact_relationship created_at binding_snapshot_enc approval_request_id",
    "business_docs": "id user_id kind item person_index status file_path extracted_json",
    "warnings": "id user_id code bucket where status created_at resolved_at",
    "itr": "user_id ay form who_files login_status client_status requested_at approved_at prefill_json "
    "return_json ack_no filed_at everify_due verified_at",
    "reminders": "id user_id kind due_at sent_at template_name language",
    "messages_log": "id user_id direction type message_id text transcript confidence language created_at",
    "events": "id user_id name value created_at",
}


def test_tables_have_the_fields_of_the_data_model(database):
    inspector = inspect(get_engine())
    assert set(inspector.get_table_names()) == set(DATA_MODEL)
    for table, fields in DATA_MODEL.items():
        assert {column["name"] for column in inspector.get_columns(table)} == set(fields.split()), table


def test_a_new_user_starts_in_s0_with_a_status_token(database):
    with session_scope() as session:
        first = User(channel="web", web_session="session-one")
        second = User(channel="meta", wa_id="919800000001")
        session.add_all([first, second])
    assert first.stage == second.stage == "S0"
    assert first.status_token and first.status_token != second.status_token
    with session_scope() as session:
        assert session.get(User, first.id).created_at.utcoffset() == timedelta(0)


def test_pans_and_file_paths_are_encrypted_at_rest(database):
    with session_scope() as session:
        user = User(channel="web", web_session="session-one")
        session.add(user)
        session.flush()
        session.add(Profile(user_id=user.id, business_pan="ABCDE1234F"))
        session.add(Document(user_id=user.id, code="D3", file_path="files/itr_ack.pdf", extracted_json={"ay": "2025-26"}))
        session.add(BusinessDoc(user_id=user.id, kind="type_proof", item="udyam", file_path="files/udyam.pdf"))

    with get_engine().connect() as connection:
        stored = [
            connection.execute(text("select business_pan from profile")).scalar_one(),
            connection.execute(text("select file_path from documents")).scalar_one(),
            connection.execute(text("select file_path from business_docs")).scalar_one(),
        ]
    assert not any(plain in value for value in stored for plain in ("ABCDE1234F", "files/"))

    with session_scope() as session:
        assert session.get(Profile, user.id).business_pan == "ABCDE1234F"
        document = session.get(Document, 1)
        assert document.file_path == "files/itr_ack.pdf"
        assert document.extracted_json == {"ay": "2025-26"}


def test_file_bytes_round_trip_with_a_passphrase_or_a_fernet_key(monkeypatch):
    assert decrypt_bytes(encrypt_bytes(b"pdf bytes")) == b"pdf bytes"
    monkeypatch.setenv("DATA_ENCRYPTION_KEY", Fernet.generate_key().decode())
    config.get_settings.cache_clear()
    token = encrypt_bytes(b"pdf bytes")
    assert token != b"pdf bytes" and decrypt_bytes(token) == b"pdf bytes"


def test_encryption_needs_a_key(monkeypatch):
    monkeypatch.setenv("DATA_ENCRYPTION_KEY", "")
    config.get_settings.cache_clear()
    with pytest.raises(EncryptionKeyMissing):
        encrypt_bytes(b"pdf bytes")
