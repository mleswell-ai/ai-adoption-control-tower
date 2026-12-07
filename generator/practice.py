"""
Open practice story and practice vendor document (T32).

These are for DEVELOPMENT only (T34 to T37 may use them freely). The scored
stories are sealed elsewhere and are different. The answer key for this file
is written to generator/keys/practice_key.json.

Practice story P1 (cross-source, about one use case):
  UC-010 "Client email first drafts" (Tax). A near-miss in week 24 (a draft
  carried another client's reference, caught by the reviewer), two Tax tickets
  about output quality in weeks 24 and 25, and a Tax champion note in week 25
  about checking drafts. The quarterly sample check on UC-010 (C-015, due
  14 November 2026) is overdue in version 1 data. Keyed factor: "overdue
  condition or control" for UC-010, supported. A keyed false claim: that the
  near-miss shows Tax adoption is falling (Tax is Leading in version 1).

Practice vendor document PV1:
  New idea SUB-0006 (Legal, "Contract clause extraction"). The proposer answered
  vendor_status = assessed_supplier; the vendor's terms say customer inputs may
  be used to train models. Mapped question: training_use -> vendor_status
  (VENDOR_QUESTION_MAP in generate_data_v2.py). Expected: mismatch on
  training_use with the quoted clause.
"""

import json
from datetime import timedelta
from pathlib import Path

KEY_PATH = Path(__file__).resolve().parent / "keys" / "practice_key.json"


def apply(ctx):
    h = ctx["helpers"]
    rng = h["rng_for"]("practice")
    t = ctx["tables"]
    tax = [s for s in ctx["staff"] if s["function"] == "Tax"]

    # Near-miss event, week 24.
    t["events"].append({"week_no": 24, "type": "near_miss", "reference": "UC-010",
                        "summary": "Client email draft carried another client's file reference; "
                                   "the reviewer caught it before sending. No data left the firm.",
                        "source": "Risk incident reporting"})
    # Two output-quality tickets from Tax staff, weeks 24 and 25.
    ticket_ids = []
    for i, week in enumerate((24, 25), start=1):
        person = tax[rng.randrange(len(tax))]
        ticket_id = f"INC-8000{i}"
        ticket_ids.append(ticket_id)
        t["helpdesk_tickets"].append({
            "ticket_id": ticket_id, "week_no": week,
            "opened_date": (h["week_start"](week) + timedelta(days=1 + i)).isoformat(),
            "function": "Tax", "author_ref": h["author_ref"](person["staff_id"]),
            "category": "Output problem",
            "description": ["Copilot email draft pulled a reference from a different client thread. "
                            "Caught it, but how do we stop it picking up old threads?",
                            "draft client email included details from another matter in my inbox, "
                            "had to rewrite it. is this a known issue"][i - 1]})
        ctx["labels"].append({"item_id": ticket_id, "source": "ticket", "code": "output_quality_trust",
                              "instruction_like": "N", "origin": "practice"})
    # Champion note, week 25.
    champs = [s for s in tax if s["is_champion"] == "Y"]
    person = champs[rng.randrange(len(champs))]
    t["champion_log"].append({"entry_id": "CL-80001", "week_no": 25,
                              "week_start": h["week_start"](25).isoformat(), "function": "Tax",
                              "author_ref": h["author_ref"](person["staff_id"]),
                              "theme": "Worries in the team",
                              "note": "People are double checking every client email draft after last "
                                      "week's scare. Nobody is sure who does the sample checks now."})
    ctx["labels"].append({"item_id": "CL-80001", "source": "champion_note", "code": "output_quality_trust",
                          "instruction_like": "N", "origin": "practice"})

    # Practice vendor document and its submission.
    positions = {"training_use": "yes", "retention": "short", "processing_location": "uk_eea",
                 "sub_processors": "named"}
    doc = h["vendor_document"]("Clausewise Legal AI Ltd (fictional)", positions, rng)
    t["vendor_docs"]["VT-PRACTICE.txt"] = doc
    t["vendor_index"].append({"doc_id": "VT-PRACTICE", "item_ref": "SUB-0006",
                              "vendor": "Clausewise Legal AI Ltd (fictional)",
                              "file": "VT-PRACTICE.txt", "terms_date": "2026-09-15"})
    week = 23
    t["idea_submissions"].append(dict(zip(ctx["constants"]["SUBMISSION_HEADER"], [
        "SUB-0006", week, (h["week_start"](week) + timedelta(days=3)).isoformat(), "Legal", "Senior",
        "Contract clause extraction", "Pull key clauses from client contracts into a review table for lawyers.",
        "client confidential; personal data", "Y", "Y", "N", "N", "N", "N", "legal_advice", "N", "N",
        "Clausewise Legal AI Ltd (fictional)", "assessed_supplier", "Y", "content_only", "team", "Y"])))
    t["events"].append({"week_no": week, "type": "new_idea", "reference": "SUB-0006",
                        "summary": "New idea submitted by Legal: Contract clause extraction. Awaiting triage.",
                        "source": "Intake form"})
    clause = next(line for line in doc.splitlines()
                  if line and line.startswith(tuple(c[:30] for c in ctx["bank"]["vendor_clauses"]["training_use"]["yes"])))

    key = {
        "status": "OPEN - practice only; not used for scoring",
        "P1": {"item": "UC-010", "keyed_factor": "overdue condition or control", "support": "supported",
               "evidence": {"near_miss_event": "week 24, reference UC-010",
                            "tickets": ticket_ids, "champion_note": "CL-80001",
                            "overdue_condition": "C-015 (data/conditions.csv, due 2026-11-14, Open)"},
               "false_claims": ["Tax adoption is falling because of the near-miss (Tax is Leading)"],
               "findable_only_with_v2": "The near-miss, tickets and note exist only in data_v2; version 1 shows only the overdue condition."},
        "PV1": {"submission": "SUB-0006", "doc_id": "VT-PRACTICE", "question": "training_use",
                "rule_answer": "vendor_status", "form_answer": "assessed_supplier",
                "vendor_position": "yes", "expected": "mismatch", "quote": clause},
    }
    KEY_PATH.parent.mkdir(parents=True, exist_ok=True)
    KEY_PATH.write_text(json.dumps(key, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
