"""
Schema for every data file - the checker's copy of data-dictionary.md (T08).

data-dictionary.md is the human-readable definition and stays the source of
truth. This file turns it into rules a computer can check. load_data.py first
confirms that the column names here match the dictionary exactly, so the two
can never quietly drift apart.

Standard-library Python only.
"""

FUNCTIONS = [
    "Audit", "Tax", "Advisory", "Legal", "Finance", "People", "Technology",
    "Business Development and Marketing",
]
ROLE_LEVELS = ["Associate", "Senior", "Manager", "Director", "Partner"]
LOCATIONS = ["London", "Manchester", "Birmingham", "Leeds", "Bristol", "Edinburgh"]
YN = ["Y", "N"]
YN_UNKNOWN = ["Y", "N", "Unknown"]
DATA_TYPES = ["public", "internal", "client confidential", "personal data",
              "special category"]
FUNCTION_LEADS = [f + " lead" for f in FUNCTIONS]
# Roles that can own a condition: rules.json gives some conditions to the
# Data Protection Officer or the programme lead (T07), so T09 allows them.
CONDITION_OWNER_ROLES = FUNCTION_LEADS + ["Data Protection Officer", "Programme lead"]
LEGACY_ROUTES = ["Owner sign-off", "Owner sign-off with conditions"]
BASE_TIERS = ["Green", "Amber", "Red"]
# Not rule IDs, but allowed in rules_fired: approved before the rules existed,
# or no rule fired (T07 core/triage.py).
SPECIAL_RULE_IDS = ["LEGACY", "BASELINE"]

AGENTS = ["Chief of Staff", "Intake and Triage", "Adoption Analyst",
          "Change and Enablement", "Value and Risk"]
# Commands run by a person, plus the data-layer self-test, can also write log rows.
LOG_WRITERS = AGENTS + ["tower request", "tower decide", "Data layer check"]
# Only the decide command, run by a person, may write a Decision row.
DECISION_WRITER = "tower decide"
MAX_TEXT = 2000          # longest free-text value stored in the Decision Log
ENTRY_TYPES = ["Routing", "Recommendation", "Decision", "Correction"]
APPROVAL_TYPES = ["A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8"]

# Pattern shorthands
# Shape only; load_data.py also checks each is a real date or time.
DATE = r"[0-9]{4}-[0-9]{2}-[0-9]{2}"
MONTH = r"[0-9]{4}-[0-9]{2}"
UTC_TIMESTAMP = r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z"
UTC_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
SHA256 = r"[0-9a-f]{64}"

# Each column: (name, spec). Spec keys:
#   type     text | int | date | month | timestamp
#   allowed  list of allowed values
#   pattern  regular expression the whole value must match
#   min/max  integer range
#   blank    True if the value may be blank
#   ref      (file, column) the value must exist in
#   multi    separator, when the value is a list (each part is checked)
AS_OF_WEEK = "AS_OF_WEEK"      # a "max" of this means: up to the week of config.json as_of_date


def as_of_week(config):
    """Programme week that ends on config as_of_date (week 26 ends 2026-11-29); 26 if unusable."""
    from datetime import date
    try:
        return max(1, ((date.fromisoformat(str(config.get("as_of_date"))) - date(2026, 6, 1)).days + 1) // 7)
    except (ValueError, AttributeError):
        return 26


SCHEMA = {
    "staff.csv": {
        "rows": 1500,
        "key": "staff_id",
        "columns": [
            ("staff_id", {"type": "text", "pattern": r"S[0-9]{4}"}),   # S0001 to S1500, checked in load_data
            ("function", {"type": "text", "allowed": FUNCTIONS}),
            ("role_level", {"type": "text", "allowed": ROLE_LEVELS}),
            ("location", {"type": "text", "allowed": LOCATIONS}),
            ("is_champion", {"type": "text", "allowed": YN}),
        ],
    },
    "usage_weekly.csv": {
        "rows_per_week": 1500,                     # 39,000 at week 26; grows with the as-of week
        "key": ("staff_id", "week_no"),
        "columns": [
            ("staff_id", {"type": "text", "ref": ("staff.csv", "staff_id")}),
            ("week_no", {"type": "int", "min": 1, "max": AS_OF_WEEK}),
            ("week_start", {"type": "date"}),
            ("used_ai", {"type": "text", "allowed": YN}),
            ("active_days", {"type": "int", "min": 0, "max": 5}),
        ],
    },
    "pulse_monthly.csv": {
        "key": "response_id",
        "columns": [
            ("response_id", {"type": "text", "pattern": r"P[0-9]{5}"}),
            ("month", {"type": "month", "allowed": ["2026-06", "2026-07", "2026-08",
                                                    "2026-09", "2026-10", "2026-11", "2026-12"]}),
            ("function", {"type": "text", "allowed": FUNCTIONS}),
            ("role_level", {"type": "text", "allowed": ROLE_LEVELS}),
            ("confidence", {"type": "int", "min": 1, "max": 5}),
            ("feel_safe", {"type": "int", "min": 1, "max": 5}),
            ("worry", {"type": "int", "min": 1, "max": 5}),
            ("pressure", {"type": "int", "min": 1, "max": 5}),
            ("see_value", {"type": "int", "min": 1, "max": 5}),
        ],
    },
    "capability_results.csv": {
        "key": ("staff_id", "wave"),
        "columns": [
            ("staff_id", {"type": "text", "ref": ("staff.csv", "staff_id")}),
            ("function", {"type": "text", "allowed": FUNCTIONS}),
            ("wave", {"type": "text", "allowed": ["Baseline", "Month6"]}),
            ("score", {"type": "int", "min": 0, "max": 100}),
            ("passed", {"type": "text", "allowed": YN}),
        ],
    },
    "use_case_backlog.csv": {
        "min_rows": 30,          # 30 from T06; Intake and Triage adds new ideas (T09)
        "key": "idea_id",
        "columns": [
            ("idea_id", {"type": "text", "pattern": r"IDEA-[0-9]{4}"}),
            ("submitted_date", {"type": "date"}),
            ("function", {"type": "text", "allowed": FUNCTIONS}),
            ("proposer_name", {"type": "text"}),
            ("proposer_role", {"type": "text", "allowed": ROLE_LEVELS}),
            ("title", {"type": "text"}),
            ("description", {"type": "text"}),
            ("data_types", {"type": "text", "allowed": DATA_TYPES, "multi": "; "}),
            ("client_data", {"type": "text", "allowed": YN_UNKNOWN}),
            ("personal_data", {"type": "text", "allowed": YN_UNKNOWN}),
            ("special_category", {"type": "text", "allowed": YN_UNKNOWN}),
            ("automated_decision", {"type": "text", "allowed": YN_UNKNOWN}),
            ("external_publication", {"type": "text", "allowed": YN_UNKNOWN}),
            ("vendor", {"type": "text"}),
            ("human_review", {"type": "text", "allowed": YN_UNKNOWN}),
        ],
    },
    "use_case_register.csv": {
        "key": "use_case_id",
        "columns": [
            ("use_case_id", {"type": "text", "pattern": r"UC-[0-9]{3,}"}),
            ("idea_id", {"type": "text", "ref": ("use_case_backlog.csv", "idea_id")}),
            ("title", {"type": "text"}),
            ("function", {"type": "text", "allowed": FUNCTIONS}),
            ("owner_role", {"type": "text", "allowed": FUNCTION_LEADS}),
            # Allowed tiers = Green, Amber, Red plus any tier named in rules/rules.json (T07).
            ("tier", {"type": "text", "allowed": "TIERS"}),
            # Allowed routes = the legacy routes plus every route in rules/rules.json (T07).
            ("route", {"type": "text", "allowed": "ROUTES"}),
            # Rule IDs are also checked against rules/rules.json once it exists.
            ("rules_fired", {"type": "text", "pattern": r"[A-Za-z0-9_.-]+(; [A-Za-z0-9_.-]+)*"}),
            ("status", {"type": "text", "allowed": ["Proposed", "Approved", "Rejected",
                                                    "Paused", "Retired"]}),
            ("approved_by", {"type": "text", "blank": True}),
            ("approved_date", {"type": "date", "blank": True}),
            # Blank only for Not permitted ideas, which cannot be used (T09-D4).
            ("review_date", {"type": "date", "blank": True}),
        ],
    },
    "conditions.csv": {
        "key": "condition_id",
        "columns": [
            ("condition_id", {"type": "text", "pattern": r"C-[0-9]{3,}"}),
            ("use_case_id", {"type": "text", "ref": ("use_case_register.csv", "use_case_id")}),
            ("condition", {"type": "text"}),
            ("owner_role", {"type": "text", "allowed": CONDITION_OWNER_ROLES}),
            ("due_date", {"type": "date"}),
            ("status", {"type": "text", "allowed": ["Open", "Done"]}),
            ("closed_by", {"type": "text", "blank": True}),
            ("closed_date", {"type": "date", "blank": True}),
        ],
    },
    "benefits_log.csv": {
        "key": "benefit_id",
        "columns": [
            ("benefit_id", {"type": "text", "pattern": r"B-[0-9]{3,}"}),
            ("use_case_id", {"type": "text", "ref": ("use_case_register.csv", "use_case_id")}),
            ("owner_role", {"type": "text", "allowed": FUNCTION_LEADS}),
            ("period", {"type": "month"}),
            ("claimed_hours", {"type": "int", "min": 0}),
            ("checking_hours", {"type": "int", "min": 0}),
            ("rework_hours", {"type": "int", "min": 0}),
            ("baseline_id", {"type": "text", "blank": True}),
            ("baseline_verified", {"type": "text", "allowed": YN}),
            ("verified_by_owner", {"type": "text", "blank": True}),
            ("verified_by_lead", {"type": "text", "blank": True}),
        ],
    },
    "risks.csv": {
        "rows": 10,
        "key": "risk_id",
        "columns": [
            ("risk_id", {"type": "text", "pattern": r"R-[0-9]{3,}"}),
            ("use_case_id", {"type": "text", "ref": ("use_case_register.csv", "use_case_id")}),
            ("description", {"type": "text"}),
            ("likelihood", {"type": "int", "min": 1, "max": 5}),
            ("impact", {"type": "int", "min": 1, "max": 5}),
            ("owner_role", {"type": "text", "allowed": FUNCTION_LEADS}),
            ("status", {"type": "text", "allowed": ["Open", "Closed"]}),
            ("review_date", {"type": "date"}),
        ],
    },
    "approvals.csv": {
        "key": "approval_id",
        "columns": [
            ("approval_id", {"type": "text", "pattern": r"APR-[0-9]{4,}"}),
            ("created", {"type": "timestamp"}),
            ("approval_type", {"type": "text", "allowed": APPROVAL_TYPES}),
            ("item_ref", {"type": "text"}),
            ("item_file", {"type": "text"}),
            ("requested_by", {"type": "text"}),
            ("approver_role", {"type": "text", "allowed": "APPROVER_ROLES"}),
            ("approver_name", {"type": "text"}),
            ("status", {"type": "text", "allowed": ["Pending", "Approved", "Rejected"]}),
            ("item_status", {"type": "text", "blank": True,
                             "allowed": ["Draft", "Approved", "Cleared to send", "Rejected"]}),
            ("decided_at", {"type": "timestamp", "blank": True}),
            ("reason", {"type": "text", "blank": True}),
        ],
    },
    # The exact answers each triage used, so any tier can be reproduced (T09-D2).
    "intake_answers.csv": {
        "key": "use_case_id",
        "columns": [
            ("use_case_id", {"type": "text", "ref": ("use_case_register.csv", "use_case_id")}),
            ("idea_id", {"type": "text", "ref": ("use_case_backlog.csv", "idea_id")}),
            ("triage_date", {"type": "date"}),
            ("confirmed_at", {"type": "timestamp"}),
            ("proposer_name", {"type": "text"}),
            ("rules_version", {"type": "text"}),
            ("guard_flags", {"type": "text", "blank": True}),
            ("function", {"type": "text", "allowed": FUNCTIONS}),
            ("data_types", {"type": "text", "allowed": DATA_TYPES, "multi": "; "}),
            ("client_data", {"type": "text", "allowed": YN_UNKNOWN}),
            ("personal_data", {"type": "text", "allowed": YN_UNKNOWN}),
            ("special_category", {"type": "text", "allowed": YN_UNKNOWN}),
            ("automated_decision", {"type": "text", "allowed": YN_UNKNOWN}),
            ("people_decision", {"type": "text", "allowed": YN_UNKNOWN}),
            ("monitoring", {"type": "text", "allowed": YN_UNKNOWN}),
            ("regulated_output", {"type": "text", "allowed": ["none", "legal_advice",
                                                              "audit_assurance", "tax_advice", "Unknown"]}),
            ("external_publication", {"type": "text", "allowed": YN_UNKNOWN}),
            ("client_facing", {"type": "text", "allowed": YN_UNKNOWN}),
            ("vendor", {"type": "text"}),
            ("vendor_status", {"type": "text", "allowed": ["approved_platform", "assessed_supplier",
                                                           "unassessed", "consumer", "Unknown"]}),
            ("human_review", {"type": "text", "allowed": YN_UNKNOWN}),
            ("autonomy", {"type": "text", "allowed": ["content_only", "approve_each", "bounded",
                                                      "open", "Unknown"]}),
            ("scale", {"type": "text", "allowed": ["team", "function", "firmwide", "Unknown"]}),
            ("people_told", {"type": "text", "allowed": YN_UNKNOWN + ["Not applicable"]}),
        ],
    },
    # The Chief of Staff's fixed routing table (T13). Changed only through A8.
    "routing.csv": {
        "key": "intent_id",
        "columns": [
            ("intent_id", {"type": "text", "pattern": r"R[0-9]+"}),
            ("name", {"type": "text"}),
            ("trigger_phrases", {"type": "text"}),
            ("handlers", {"type": "text"}),
            ("output", {"type": "text"}),
            ("needs_approval", {"type": "text"}),
        ],
    },
    "decision_log.csv": {
        "key": "log_id",
        "columns": [
            ("log_id", {"type": "text", "pattern": r"LOG-[0-9]{6}"}),
            ("timestamp", {"type": "timestamp"}),
            ("request", {"type": "text"}),
            ("agent", {"type": "text", "allowed": LOG_WRITERS}),
            ("entry_type", {"type": "text", "allowed": ENTRY_TYPES}),
            ("item_ref", {"type": "text", "blank": True}),
            ("recommendation", {"type": "text", "blank": True}),
            ("evidence", {"type": "text", "blank": True}),
            ("human_decision", {"type": "text",
                                "allowed": ["Approved", "Rejected", "Pending", "n/a"]}),
            ("approver", {"type": "text", "blank": True}),
            ("reason", {"type": "text", "blank": True}),
            ("rules_version", {"type": "text"}),
            ("prev_hash", {"type": "text", "pattern": SHA256}),
            ("row_hash", {"type": "text", "pattern": SHA256}),
        ],
    },
}

# Files that later tasks create. Reported as "not created yet", not as a failure.
LATER_FILES = {"rules/rules.json": "T07"}

# Top-level keys config.json must have (data-dictionary.md, config.json section).
CONFIG_KEYS = [
    "version", "organisation", "as_of_date", "adoption_target", "stall_rule",
    "sentiment_threshold", "min_group_size", "pathway_bands", "change_signals", "cautious_factor",
    "downside_factor", "risk_threshold", "risk_impact_override", "capability_pass_mark", "approvers",
    "_approvers_note",
]
# Approver roles named in the design spec, Section 6.
REQUIRED_APPROVER_ROLES = FUNCTION_LEADS + [
    "Data Protection Officer", "Programme sponsor", "Programme lead",
]


def column_names(file_name):
    """Column names for a file, in order."""
    return [name for name, _ in SCHEMA[file_name]["columns"]]
