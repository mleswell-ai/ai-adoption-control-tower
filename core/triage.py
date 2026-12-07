"""Intake and Triage rules engine for the AI Adoption Control Tower (T07).

Applies the deterministic rules in rules/rules.json to one AI use-case idea.
The model never sets a tier: only apply_rules() does, and the same answers
always give the same result.

How a tier is set (explained in full in rules/rules.md):
  1. Each rule whose conditions all match "fires" and sets a minimum tier.
  2. The highest tier of any fired rule wins. A low-risk factor never
     averages away a high-risk one. This is a cautious judgement call; see
     rules.md, decision T07-D1, for the evidence and its limits.
  3. If three or more Amber rules fire together, the tier rises to Red.
  4. Any hard stop makes the idea Not permitted as designed.

Standard library only. Python 3.8 or later.

Usage:
    python core/triage.py idea.json            # print the result as JSON
    python core/triage.py idea.json 2026-12-03 # fix the triage date
"""

import json
import sys
from datetime import date, timedelta
from pathlib import Path

DEFAULT_RULES = Path(__file__).resolve().parent.parent / "rules" / "rules.json"


class TriageError(ValueError):
    """Raised when the rules file or an idea's answers are invalid."""


# ---------------------------------------------------------------------------
# Loading and checking the rules file
# ---------------------------------------------------------------------------

def load_rules(path=DEFAULT_RULES):
    """Read rules.json and check it is internally consistent."""
    try:
        with open(path, encoding="utf-8") as f:
            rules = json.load(f)
    except FileNotFoundError:
        raise TriageError(f"Rules file not found: {path}")
    except json.JSONDecodeError as e:
        raise TriageError(f"Rules file is not valid JSON: {e}")
    check_rules(rules)
    return rules


def check_rules(rules):
    """Fail loudly if a rule refers to a field, value, condition or source
    that does not exist. This catches typos before they change a tier."""
    problems = []
    for key in ("version", "tiers", "inputs", "derived", "rules", "combine",
                "conditions", "sources"):
        if key not in rules:
            problems.append(f"missing top-level key '{key}'")
    if problems:
        raise TriageError("; ".join(problems))

    tiers = {t["level"] for t in rules["tiers"]}
    if tiers != {1, 2, 3, 4}:
        problems.append("tiers must be levels 1 to 4")
    fields = set(rules["inputs"]) | set(rules["derived"])
    cond_ids = {c["id"] for c in rules["conditions"]}
    source_ids = set(rules["sources"])
    seen = set()

    def check_clauses(clauses, where):
        for c in clauses:
            if "any" in c:
                check_clauses(c["any"], where)
                continue
            if c.get("field") not in fields:
                problems.append(f"{where}: unknown field '{c.get('field')}'")
                continue
            if c.get("op", "in") not in ("in", "not_in", "contains_any"):
                problems.append(f"{where}: unknown op '{c.get('op')}'")
            spec = rules["inputs"].get(c["field"])
            if spec and "allowed" in spec:
                for v in c["values"]:
                    if v not in spec["allowed"]:
                        problems.append(f"{where}: value '{v}' not allowed for {c['field']}")

    for name, d in rules["derived"].items():
        check_clauses(d["any"], f"derived {name}")
    for r in rules["rules"]:
        if r["id"] in seen:
            problems.append(f"duplicate rule id {r['id']}")
        seen.add(r["id"])
        if r["tier"] not in tiers:
            problems.append(f"{r['id']}: tier {r['tier']} not defined")
        check_clauses(r["when"], r["id"])
        for cid in r.get("conditions", []):
            if cid not in cond_ids:
                problems.append(f"{r['id']}: unknown condition {cid}")
        for s in r.get("sources", []):
            if s not in source_ids:
                problems.append(f"{r['id']}: unknown source {s}")
    for k in rules.get("consistency_checks", []):
        check_clauses(k["when"], f"consistency check {k['id']}")
    for c in rules["conditions"]:
        for sid in c.get("superseded_by", []):
            if sid not in cond_ids:
                problems.append(f"{c['id']}: superseded_by unknown condition {sid}")
        if c["type"] not in ("set-up", "standing"):
            problems.append(f"{c['id']}: type must be set-up or standing")
    for cid in rules["always_conditions"]:
        if cid not in cond_ids:
            problems.append(f"always_conditions: unknown condition {cid}")
    if problems:
        raise TriageError("rules.json has problems: " + "; ".join(problems))


# ---------------------------------------------------------------------------
# Checking an idea's answers
# ---------------------------------------------------------------------------

def check_idea(idea, rules):
    """Return a clean copy of the answers, or raise TriageError listing every
    missing or invalid answer. Nothing is guessed: a missing answer is an
    error, and 'Unknown' must be given explicitly."""
    problems, clean = [], {}
    for name, spec in rules["inputs"].items():
        if name not in idea or idea[name] in (None, ""):
            if spec.get("required", True):
                problems.append(f"'{name}' is missing")
            continue
        value = idea[name]
        if spec["type"] == "list":
            if isinstance(value, str):
                value = [v.strip() for v in value.split(";") if v.strip()]
            bad = [v for v in value if v not in spec["allowed"]]
            if bad:
                problems.append(f"'{name}' has values not allowed: {bad}")
            value = sorted(set(value))
        elif spec["type"] == "choice":
            value = str(value).strip()
            if value not in spec["allowed"]:
                problems.append(f"'{name}' = '{value}' is not one of {spec['allowed']}")
        else:
            value = str(value).strip()
        clean[name] = value
    if problems:
        raise TriageError("Idea answers are incomplete or invalid: " + "; ".join(problems))
    return clean


# ---------------------------------------------------------------------------
# Applying the rules
# ---------------------------------------------------------------------------

def _clause_true(clause, facts):
    if "any" in clause:
        return any(_clause_true(c, facts) for c in clause["any"])
    value = facts[clause["field"]]
    op = clause.get("op", "in")
    if op == "contains_any":
        return bool(set(value) & set(clause["values"]))
    if op == "not_in":
        return value not in clause["values"]
    return value in clause["values"]


def _all_true(clauses, facts):
    return all(_clause_true(c, facts) for c in clauses)


def _add_months(d, months):
    """Same day N months later, clipped to the month's last day."""
    y, m = divmod(d.month - 1 + months, 12)
    y, m = d.year + y, m + 1
    for day in (d.day, 30, 29, 28):
        try:
            return date(y, m, day)
        except ValueError:
            continue


def apply_rules(idea, rules=None, as_of=None):
    """Triage one idea. Returns a dict with the tier, route, every rule that
    fired (with its plain-English reason), the conditions with owners and due
    dates, and the register entry to write with status 'Proposed'."""
    rules = rules or load_rules()
    as_of = as_of or date.today()
    if isinstance(as_of, str):
        as_of = date.fromisoformat(as_of)
    facts = check_idea(idea, rules)

    # Derived facts, for example has_personal = personal or special data,
    # with Unknown treated as Yes (design principle P6).
    for name, d in rules["derived"].items():
        facts[name] = any(_clause_true(c, facts) for c in d["any"])

    # Contradictory answers are rejected, not guessed: the proposer fixes them.
    clashes = [k["error"] for k in rules.get("consistency_checks", []) if _all_true(k["when"], facts)]
    if clashes:
        raise TriageError("Answers contradict each other: " + " ".join(clashes))

    fired = [r for r in rules["rules"] if _all_true(r["when"], facts)]
    tier = max([1] + [r["tier"] for r in fired])

    # Several moderate risks together are treated as one serious risk.
    combine = rules["combine"]
    amber_count = sum(1 for r in fired if r["tier"] == 2 and r.get("counts_for_combine", True))
    combined = tier == 2 and amber_count >= combine["min_amber_rules"]
    if combined:
        tier = combine["tier"]

    tier_info = next(t for t in rules["tiers"] if t["level"] == tier)
    function = facts["function"]
    owner_role = f"{function} lead"
    regulated_lead = rules["regulated_leads"].get(facts["regulated_output"], owner_role)

    def role(template):
        return (template.replace("{function} lead", owner_role)
                        .replace("{regulated_lead}", regulated_lead))

    reasons = [{"rule": r["id"], "tier": r["tier"], "reason": r["explain"]} for r in fired]
    if combined:
        reasons.append({"rule": combine["id"], "tier": combine["tier"], "reason": combine["explain"]})

    review_date = None
    if tier_info["review_months"]:
        review_date = _add_months(as_of, tier_info["review_months"]).isoformat()

    conditions = []
    if tier < 4:
        wanted = list(rules["always_conditions"])
        for r in fired:
            wanted += r.get("conditions", [])
        if combined:
            wanted += combine.get("conditions", [])
        by_id = {c["id"]: c for c in rules["conditions"]}
        wanted_set = set(wanted)
        seen = set()
        for cid in wanted:
            if cid in seen:
                continue
            # A lighter condition is dropped when a stricter one covers it,
            # for example "confirm the platform DPIA covers it" (C04) when a
            # full DPIA (C05) is already required.
            if set(by_id[cid].get("superseded_by", [])) & wanted_set:
                seen.add(cid)
                continue
            seen.add(cid)
            c = by_id[cid]
            if c["type"] == "set-up":
                due = (as_of + timedelta(days=c["due_days"])).isoformat()
            else:
                due = review_date
            conditions.append({"id": cid, "text": c["text"], "owner_role": role(c["owner"]),
                               "type": c["type"], "due_date": due})
        conditions.sort(key=lambda c: c["id"])

    rule_ids = [r["id"] for r in fired] + ([combine["id"]] if combined else [])
    redesign = [r["explain"] for r in fired if r["tier"] == 4]

    return {
        "rules_version": rules["version"],
        "triage_date": as_of.isoformat(),
        "tier": tier_info["name"],
        "tier_level": tier,
        "tier_meaning": tier_info["meaning"],
        "route": tier_info["route"],
        "approvals_needed": tier_info["approvals"],
        "rules_fired": rule_ids if rule_ids else ["BASELINE"],
        "reasons": reasons if reasons else [{"rule": "BASELINE", "tier": 1, "reason": rules["baseline_explain"]}],
        "redesign_needed": redesign,
        "conditions": conditions,
        "register_entry": {
            "idea_id": idea.get("idea_id", ""),
            "title": idea.get("title", ""),
            "function": function,
            "owner_role": owner_role,
            "tier": tier_info["name"],
            "route": tier_info["route"],
            "rules_fired": "; ".join(rule_ids) if rule_ids else "BASELINE",
            "status": "Proposed",
            "approved_by": "",
            "approved_date": "",
            "review_date": review_date or "",
        },
    }


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    try:
        with open(argv[1], encoding="utf-8") as f:
            idea = json.load(f)
        as_of = argv[2] if len(argv) > 2 else None
        result = apply_rules(idea, load_rules(), as_of)
    except (OSError, json.JSONDecodeError, TriageError, ValueError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
