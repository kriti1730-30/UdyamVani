import json
import sqlite3
from pathlib import Path
import unittest
from unittest.mock import patch

from app.contracts.adapters import ProviderUnavailable, invoke
from app.contracts.migrate import migrate

ROOT = Path(__file__).resolve().parents[2]


def load(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


class InterviewContracts(unittest.TestCase):
    def test_first_reply_contract_in_every_language(self):
        messages = load("data/messages.json")
        languages = load("data/rules.json")["flow"]["languages"]
        intake = load("data/intake.json")
        routes = intake["start_questions"]["language"]["entry_paths"]
        for path in ("picker", "auto_detect"):
            self.assertEqual(routes[path]["compose"][:2], ["greeting", "trust_line"])
            for lang in languages:
                self.assertTrue(messages["greeting"][lang])
                self.assertIn("OTP", messages["trust_line"][lang])

    def test_foundation_cutover_preserves_owner_and_does_not_promote_evidence(self):
        from sqlalchemy import create_engine
        from sqlmodel import SQLModel
        from app import db as database, models

        engine = create_engine("sqlite://")
        SQLModel.metadata.create_all(engine)
        with engine.begin() as conn:
            conn.exec_driver_sql(
                "INSERT INTO users(channel, wa_id, status_token, stage, created_at) "
                "VALUES ('meta','fixture-owner','old-link','S4',CURRENT_TIMESTAMP)"
            )
            conn.exec_driver_sql(
                "INSERT INTO documents(user_id,code,status) VALUES (1,'D4','verified')"
            )
        with patch.object(database, "get_engine", return_value=engine):
            database.init_db()
            database.init_db()
        with engine.connect() as conn:
            self.assertEqual(conn.exec_driver_sql(
                "SELECT case_id, verification_status FROM documents"
            ).one(), (1, "unverified"))
            self.assertEqual(conn.exec_driver_sql(
                "SELECT wa_id FROM profiles"
            ).scalar_one(), "fixture-owner")
            self.assertIsNone(conn.exec_driver_sql("SELECT status_token_approve FROM cases").scalar_one())
        self.assertIn("pan_enc", models.BorrowerCase.__table__.c)
        engine.dispose()

    def test_personas_and_tables(self):
        self.assertEqual([p["id"] for p in load("fixtures/personas.json")["personas"]], list(range(1, 11)))
        rules = load("data/rules.json")
        words = load(rules["speech"]["number_words_tables"])["words"]
        self.assertEqual(set(words), set(rules["flow"]["languages"]))
        for table in words.values():
            self.assertEqual(len(set(table)), 99)
            self.assertEqual(len(table), 99)

    def test_every_fixture_reports_actual_mode(self):
        for service, operations in load("fixtures/integrations.json").items():
            for operation in operations:
                result = invoke(service, operation, {}, "Spec-mock")
                self.assertEqual(result.badge, "Spec-mock")
                self.assertTrue(result.payload["simulated"])

    def test_sandbox_outage_and_denial_are_distinct(self):
        def unavailable(operation, request):
            raise ProviderUnavailable()

        result = invoke("aa", "request_consent", {}, "Sandbox", unavailable)
        self.assertEqual(result.badge, "Spec-mock")
        self.assertEqual(result.payload["consent"], "awaiting_owner")
        denied = invoke("aa", "request_consent", {}, "Sandbox", lambda op, req: {"consent": "denied"})
        self.assertEqual((denied.badge, denied.payload["consent"]), ("Sandbox", "denied"))
        with self.assertRaises(ProviderUnavailable):
            invoke("aa", "request_consent", {}, "Live", unavailable)
        self.assertEqual(invoke("gst", "search_taxpayer", {}, "Live", unavailable).badge, "Spec-mock")
        with self.assertRaises(KeyError):
            invoke("whatsapp", "send", {}, "Spec-mock")

    def test_migration_preserves_profiles_and_prevents_cross_file_replacement(self):
        with sqlite3.connect(":memory:") as db:
            migrate(db)
            db.executemany("INSERT INTO profiles(wa_id) VALUES (?)", [("family",), ("family",)])
            db.executemany("INSERT INTO cases(profile_id) VALUES (?)", [(1,), (2,)])
            db.executemany("INSERT INTO documents(case_id,code,status) VALUES (?,'D4','received')", [(1,), (2,)])
            db.executemany("INSERT INTO document_files(document_id) VALUES (?)", [(1,), (2,)])
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE document_files SET superseded_by=2 WHERE id=1")
            db.commit()
            migrate(db)
            self.assertEqual(db.execute("SELECT count(*) FROM profiles").fetchone()[0], 2)
