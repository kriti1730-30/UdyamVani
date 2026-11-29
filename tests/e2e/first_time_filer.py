"""The first-time filer journey (Persona 1, Dada ji, and the "first-time filer at the two-lakh
boundary" verification case in fixtures/personas.json), from the language picker to the
readiness result, as steps both channels can play.

Each step: (kind, value, the message ids expected back, flattened across the composed bubbles).
kind is "text", "tap", "voice" or "file". Papers are made-up bytes; the engine's document port
fixture accepts them as the paper asked for (fixtures/engine_ports.json, all SIMULATED).
"""

from __future__ import annotations

PLAN = ["plan_summary", "plan_docs_list", "plan_business_docs", "plan_quotation", "plan_timing",
        "plan_bank_will_ask", "plan_start_ask"]
RECEIVED = "doc_received_progress"


def steps(lang: str) -> list[tuple[str, object, list[str]]]:
    return [
        ("text", "namaste", ["greeting", "trust_line", "greeting", "trust_line", "language_ask"]),
        ("tap", f"language_ask:{lang}", ["trust_line", "welcome", "trust_promise", "consent_ask"]),
        ("tap", "consent_ask:start", ["mode_ask"]),
        ("tap", "mode_ask:slow", ["lang_note", "q1_sector"]),
        ("tap", "q1_sector:service", ["q2_purpose"]),
        ("tap", "q2_purpose:term", ["q2_readback"]),
        ("tap", "q2_readback:yes", ["q3_amount"]),
        ("voice", "200000", ["q3_readback"]),  # spoken digits; words need Lane L's scale tables
        ("tap", "q3_readback:yes", ["q4_history"]),
        ("tap", "q4_history:never", ["q5_business_type"]),
        ("tap", "q5_business_type:sole_prop", PLAN),
        ("tap", "plan_start_ask:start_itr", ["itr_stage_intro", "d1_ask"]),
        ("file", ("aadhaar.pdf", "application/pdf"), ["d1_received", RECEIVED, "d2_ask"]),
        ("file", ("pan.jpg", "image/jpeg"), ["d2_received", RECEIVED, "bt_proof_ask_sole_prop"]),
        ("tap", "bt_proof_ask_sole_prop:udyam_certificate", ["bt_proof_send"]),
        ("file", ("udyam.pdf", "application/pdf"), ["bt_proof_ok", "bank_set_sole_prop"]),
        ("tap", "bank_set_sole_prop:dont_have", ["d3_ask"]),
        ("tap", "d3_ask:dont_have", ["d3_dont_have", "d4_ask"]),
        ("file", ("statement.pdf", "application/pdf"), ["d4_received", RECEIVED, "itr_login_check"]),
        ("tap", "itr_login_check:no", ["itr_register_guide", "itr_register_done_ask"]),
        ("tap", "itr_register_done_ask:done", ["d5_ask"]),
        ("file", ("26as.pdf", "application/pdf"), ["d5_received", RECEIVED, "d6_ask"]),
        ("file", ("ais.pdf", "application/pdf"), ["d6_received", RECEIVED, "d7_ask"]),
        ("tap", "d7_ask:no_gst", ["d7_no_gst", "d9_ask"]),  # D8 skipped with D7
        ("file", ("bill.jpg", "image/jpeg"), ["d9_ask"]),  # more bills, or [Sent all]
        ("tap", "d9_ask:done", ["d10_ask"]),
        ("tap", "d10_ask:dont_have", ["d10_dont_have", "d11_ask"]),
        ("tap", "d11_ask:dont_have", ["d11_dont_have", "skip_not_needed", "d13_ask"]),  # D12: Q4 never
        ("file", ("tis.pdf", "application/pdf"), ["d13_received", RECEIVED, "d14_ask"]),
        ("tap", "d14_ask:dont_have", ["d11_dont_have", "l1_ask"]),
        ("file", ("quotation.jpg", "image/jpeg"),
         ["l1_received", RECEIVED, "checks_intro", "warn_fix", "warn_fix", "warn_fix", "warn_inform",
          "itr_intro", "itr_consent_ask"]),
        ("tap", "itr_consent_ask:send",
         ["itr_consent_sent", "itr_consent_approved", "itr_filed", "itr_verified", "loan_ready", "status_link",
          "ask_applied"]),
    ]


def check_readiness(result: dict) -> None:
    """The readiness result of a first-time filer asking for ₹2 lakh (the document line)."""
    assert result["ready"] is True
    assert (result["route"], result["category"], result["loan_type"]) == ("mudra", "kishor", "term")
    assert result["blocking"] == []
    assert result["inform"] == ["W_GST_NOT_REGISTERED"]
    assert result["first_time_financials"] is True
    assert result["package"] == ["filing_fy_verified_itr", "filing_fy_d11", "filing_fy_d14",
                                 "projected_balance_sheet_and_pnl", "current_fy_sales_to_date_from_d4"]
    assert result["missing_second_year"] == "inform_only"
    assert result["itr"]["filed"] and result["itr"]["verified"]
    assert result["papers"]["D3"] == "dont_have" and result["papers"]["L1"] == "received"
