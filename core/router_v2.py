"""
Chief of Staff router, version 2 (T37) - a wrapper, not a rewrite.

core/router.py only loads data/routing.csv and only accepts ids like R1, so
it cannot read the v2 table (row R0b). This module loads data/routing_v2.csv,
checks it, and then reuses the unchanged v1 matcher:

  - rows R0 and R2 to R5 must equal the routing.csv rows field for field
    (their v2 handlers are not built in T37);
  - R1 keeps its trigger phrases and gets the v2 handler chain;
  - R0b refuses questions about individuals (groups of 10 or more only);
  - the fingerprint of routing_v2.csv must equal the one approved in
    data/config_v2.json (approval A8). Until then nothing is routed.

Standard-library Python only.
"""

import csv
import hashlib
import json
import re
from pathlib import Path

from core import router
from core.router import RoutingError  # noqa: F401  (re-exported)

PROJECT_DIR = router.PROJECT_DIR
ROUTING_FILE = Path("data") / "routing_v2.csv"
CONFIG_FILE = Path("data") / "config_v2.json"
COLUMNS = router.COLUMNS
REFUSE_INDIVIDUAL = "R0b"
KEPT_FROM_V1 = ["R0", "R2", "R3", "R4", "R5"]

V2_HANDLERS = {
    "flags": "build the week's flags from structured columns only (core/flags.py)",
    "choose_investigations": "one planning call; the model picks from the eligible menu items only",
    "investigator_runs": "up to 4 Investigator runs, at most 3 at once, from the fixed menu",
    "follow_up_check": "compare an approved plan's function before and after, if one is due",
    "reviewer": "the independent Reviewer reads the draft pack",
    "steering_pack_v2": "python tower.py pack-v2 --week N",
}
HANDLERS_V2 = {**router.HANDLERS, **V2_HANDLERS}
AGENT_FOR_V2 = {**router.AGENT_FOR, "flags": "Chief of Staff", "choose_investigations": "Chief of Staff",
                "investigator_runs": "Investigator", "follow_up_check": "Chief of Staff",
                "reviewer": "Reviewer", "steering_pack_v2": "Chief of Staff"}


def table_path(project_dir=PROJECT_DIR):
    return Path(project_dir) / ROUTING_FILE


def fingerprint(project_dir=PROJECT_DIR):
    """First 12 hex characters of the SHA-256 of routing_v2.csv (CRLF normalised)."""
    try:
        return hashlib.sha256(table_path(project_dir).read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:12]
    except OSError:
        return "missing"


def approved_fingerprint(project_dir=PROJECT_DIR):
    """The routing_v2.csv fingerprint approved through A8, kept in config_v2.json."""
    try:
        with open(Path(project_dir) / CONFIG_FILE, encoding="utf-8") as f:
            data = json.load(f)
        return str(data.get("routing_v2_fingerprint", "not approved")) if isinstance(data, dict) \
            else "not approved"
    except (OSError, ValueError):
        return "not approved"


def _read(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != COLUMNS:
            raise RoutingError(f"{Path(path).name} columns must be {COLUMNS}")
        return list(reader)


def load_table(project_dir=PROJECT_DIR):
    """Read and check routing_v2.csv. Raises RoutingError with every problem."""
    try:
        rows = _read(table_path(project_dir))
    except OSError as e:
        raise RoutingError(f"routing_v2.csv cannot be read: {e}")
    try:
        v1 = {r["intent_id"]: r for r in _read(router.table_path(project_dir))}
    except (OSError, RoutingError) as e:
        v1 = {}
        v1_problem = f"routing.csv cannot be compared: {e}"
    else:
        v1_problem = ""
    problems, seen = [], set()
    if v1_problem:
        problems.append(v1_problem)
    for r in rows:
        iid = r["intent_id"]
        if not re.fullmatch(r"R[0-9]+b?", iid or "") or iid in seen:
            problems.append(f"intent_id '{iid}' is missing, malformed or repeated")
        seen.add(iid)
        r["phrases"] = [p.strip().casefold() for p in r["trigger_phrases"].split("|") if p.strip()]
        r["handler_list"] = [h.strip() for h in r["handlers"].split(">") if h.strip()]
        if not r["phrases"]:
            problems.append(f"{iid}: no trigger phrases")
        unknown = [h for h in r["handler_list"] if h not in HANDLERS_V2]
        if not r["handler_list"] or unknown:
            problems.append(f"{iid}: unknown or missing handler(s) {unknown}")
    by_id = {r["intent_id"]: r for r in rows}
    for iid in KEPT_FROM_V1:
        if iid not in by_id:
            problems.append(f"routing_v2.csv must keep row {iid}")
        elif iid in v1 and any(by_id[iid][c] != v1[iid][c] for c in COLUMNS):
            problems.append(f"row {iid} differs from routing.csv (v2 handlers are built for R1 only)")
    if REFUSE_INDIVIDUAL not in by_id:
        problems.append("routing_v2.csv must keep row R0b (questions about individuals are refused)")
    else:
        r0b = by_id[REFUSE_INDIVIDUAL]
        if r0b["handler_list"] != ["refuse"] or not r0b["phrases"]:
            problems.append("row R0b must have handler 'refuse' and at least one trigger phrase")
    approved = approved_fingerprint(project_dir)
    if approved != fingerprint(project_dir):
        problems.append(f"routing_v2.csv ({fingerprint(project_dir)}) is not the approved version "
                        f"recorded in config_v2.json ({approved}); a routing change needs approval A8")
    if problems:
        raise RoutingError("routing_v2.csv is invalid, so nothing was routed: " + "; ".join(problems))
    return rows


def route(request, project_dir=PROJECT_DIR):
    """Route a request with the v2 table. Same keys as router.route, plus
    routing_v2_fingerprint. Raises RoutingError only for a broken or unapproved table."""
    table = load_table(project_dir)
    base = router.route(request, project_dir)
    fp = fingerprint(project_dir)
    if base["status"] == "refuse":
        return dict(base, routing_v2_fingerprint=fp)
    r0b = next(r for r in table if r["intent_id"] == REFUSE_INDIVIDUAL)
    own_words = router.IDEA_TEXT.split(str(request or ""), maxsplit=1)[0]
    from core import investigation
    reason = investigation.screen_question(own_words)
    hit = next((p for p in r0b["phrases"] if router.phrase_matches(p, own_words, 0)), None)
    if reason or hit:
        reason = reason or ("Refused: the Control Tower does not report on individuals. It can "
                            "report a function, or a group of 10 or more inside one.")
        return dict(base, status="refuse", intent_id=REFUSE_INDIVIDUAL, name=r0b["name"],
                    handlers=[], commands=[], function="", needs_approval=r0b["needs_approval"],
                    message=reason, routing_v2_fingerprint=fp,
                    matched=base["matched"] + [f"{REFUSE_INDIVIDUAL} ('{hit or 'wording monitor'}')"])
    if base["status"] == "route" and base["intent_id"] == "R1":
        r1 = next(r for r in table if r["intent_id"] == "R1")
        handlers = r1["handler_list"]
        return dict(base, handlers=handlers, commands=[HANDLERS_V2[h] for h in handlers],
                    needs_approval=r1["needs_approval"], routing_v2_fingerprint=fp,
                    message=f"Route {r1['intent_id']} {r1['name']}: "
                            + " > ".join(AGENT_FOR_V2[h] for h in handlers))
    return dict(base, routing_v2_fingerprint=fp)


def log_route(result, project_dir=PROJECT_DIR):
    """One Routing row per request. R0b has its own outcome text; the rest is v1's."""
    if result.get("intent_id") != REFUSE_INDIVIDUAL:
        return router.log_route(result, project_dir)
    from core import decision_log
    return decision_log.append_entry(
        request=result["request"] or "(empty request)", agent="Chief of Staff",
        entry_type="Routing", human_decision="n/a", item_ref=REFUSE_INDIVIDUAL,
        recommendation="refuse - question about individuals",
        evidence="matched: " + (", ".join(result["matched"]) or "nothing")
                 + f"; routing.csv {result['routing_fingerprint']}"
                 + f"; routing_v2.csv {result.get('routing_v2_fingerprint', 'missing')}",
        path=Path(project_dir) / "data" / "decision_log.csv", project_dir=project_dir)
