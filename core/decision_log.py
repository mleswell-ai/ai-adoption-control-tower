"""
Decision Log - the audit trail (T08).

Answers "who decided what, when, on what advice, and why?" (design spec 7.2).

Four rules make it trustworthy:
1. Append-only. Rows are never edited or deleted. A mistake is fixed with a
   new Correction row that points to the original (design spec decision D3).
2. Only a person records a decision. A Decision row can be written only by
   the `tower decide` command, and the approver must be a person named in
   config.json. An agent's row can never say "Approved".
3. Fingerprint chain. Each row stores a SHA-256 fingerprint of itself plus
   the fingerprint of the row before, so changing, inserting or deleting an
   earlier row breaks the chain and `verify_chain` says which row.
   Limits, stated openly: deleting the newest row leaves a valid chain, and
   anyone who can edit the file could recompute every fingerprint. So the
   chain catches careless or casual edits, not a determined insider. NIST
   SP 800-92 (Section 4.2) says the fingerprints themselves must be stored
   securely; a real deployment keeps the latest one elsewhere (in Microsoft
   365, the platform's own audit log). `log verify` prints the row count and
   latest fingerprint so they can be noted outside the file.
4. Checked writes. Every new row is checked before it is written, and
   nothing is written if the existing log fails verification.

Free text is stored as data, on one line, up to MAX_TEXT characters. Text that
starts with = + - @ (or their full-width forms) is prefixed with a single
quote, so a spreadsheet will not run it as a formula (OWASP, "CSV Injection",
https://community.owasp.org/attacks/CSV_Injection). OWASP notes this may not
survive Excel saving and reopening the file, so read the log with
`python tower.py log show`, not Excel.

Standard-library Python only.
"""

import csv
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from core.schema import (DECISION_WRITER, ENTRY_TYPES, LOG_WRITERS, MAX_TEXT,
                         UTC_FORMAT, column_names)

PROJECT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_LOG = PROJECT_DIR / "data" / "decision_log.csv"
COLUMNS = column_names("decision_log.csv")
GENESIS_HASH = "0" * 64           # the "previous fingerprint" of the first row
# OWASP "CSV Injection" lists these, plus tab, carriage return and line feed;
# clean_text already removes leading whitespace, so those three cannot lead.
FORMULA_STARTS = ("=", "+", "-", "@", "＝", "＋", "－", "＠")

# Which human_decision value each kind of row must carry (design spec 7.2).
DECISION_FOR_ENTRY = {
    "Routing": {"n/a"},
    "Recommendation": {"Pending"},
    "Decision": {"Approved", "Rejected"},
    "Correction": {"n/a"},
}


class LogError(Exception):
    """Raised when a row is refused or the log cannot be trusted."""


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def utc_now():
    """Current time in UTC, to the second, for example 2026-12-03T14:05:09Z."""
    return datetime.now(timezone.utc).strftime(UTC_FORMAT)


def is_utc_timestamp(text):
    """True only for a real date and time written as YYYY-MM-DDTHH:MM:SSZ."""
    try:
        datetime.strptime(text, UTC_FORMAT)
    except (TypeError, ValueError):
        return False
    return re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", text) is not None


def clean_text(value):
    """Store free text as one safe, bounded line of data."""
    text = "" if value is None else str(value)
    text = text.replace("\x00", "")             # NUL characters break CSV reading
    text = " ".join(text.split())               # one line, single spaces
    if len(text) > MAX_TEXT:
        text = text[:MAX_TEXT - 15] + " [text cut]"
    if text.startswith(FORMULA_STARTS):
        text = "'" + text                       # neutralise spreadsheet formulas
    return text


def row_fingerprint(row):
    """SHA-256 of every column except row_hash, in column order.

    The unit separator character (\\x1f) joins the values, so "a" + "bc" and
    "ab" + "c" give different fingerprints.
    """
    joined = "\x1f".join(row[c] for c in COLUMNS if c != "row_hash")
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()


def load_config(project_dir=PROJECT_DIR):
    """config.json as a dictionary, or {} if it cannot be read."""
    try:
        with open(Path(project_dir) / "data" / "config.json", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def rules_version(project_dir=PROJECT_DIR):
    """Versions of config.json and rules/rules.json in force, for every row."""
    config = load_config(project_dir)
    parts = ["config " + str(config.get("version", "missing"))]
    rules_path = Path(project_dir) / "rules" / "rules.json"
    if rules_path.exists():
        try:
            with open(rules_path, encoding="utf-8") as f:
                data = json.load(f)
            version = data.get("version", "unversioned") if isinstance(data, dict) else "unversioned"
            parts.append("rules " + str(version))
        except (OSError, ValueError):
            parts.append("rules unreadable")
    else:
        parts.append("rules not yet created")
    # From T13 (R13.6): the routing table and every agent's instructions also
    # shape behaviour, so each row records their fingerprints too (DSIT, 2025,
    # Code of Practice for the Cyber Security of AI, provision 8.3).
    routing = Path(project_dir) / "data" / "routing.csv"
    parts.append("routing " + (hashlib.sha256(routing.read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:12]
                               if routing.exists() else "not yet created"))
    files = sorted((Path(project_dir) / "agents").glob("*/instructions.md"))
    digest = hashlib.sha256()
    for f in files:
        digest.update(f.parent.name.encode("utf-8") + b"\x1f" + f.read_bytes().replace(b"\r\n", b"\n") + b"\x1e")
    parts.append("instructions " + (digest.hexdigest()[:12] if files else "none"))
    return "; ".join(parts)


# ---------------------------------------------------------------------------
# Reading and checking
# ---------------------------------------------------------------------------

def ensure_log(path=DEFAULT_LOG):
    """Create an empty log with just the header row, if it does not exist."""
    path = Path(path)
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", newline="", encoding="utf-8") as f:
            csv.writer(f, lineterminator="\n").writerow(COLUMNS)
    return path


def read_log(path=DEFAULT_LOG):
    """Return every row as a dictionary, oldest first. Raises LogError if the
    file cannot be read as the Decision Log."""
    path = Path(path)
    if not path.exists():
        return []
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            if reader.fieldnames != COLUMNS:
                raise LogError(f"{path.name}: header does not match the design spec "
                               f"(found {reader.fieldnames})")
            rows = list(reader)
    except (csv.Error, UnicodeDecodeError) as e:
        raise LogError(f"{path.name} cannot be read as a UTF-8 CSV file: {e}") from e
    for number, row in enumerate(rows, start=1):
        if None in row or any(v is None for v in row.values()):
            raise LogError(f"{path.name}: row {number} has the wrong number of values")
    return rows


def verify_chain(path=DEFAULT_LOG):
    """Recalculate every fingerprint. Returns (ok, message)."""
    try:
        rows = read_log(path)
    except LogError as e:
        return False, str(e)
    expected_prev = GENESIS_HASH
    for number, row in enumerate(rows, start=1):
        expected_id = f"LOG-{number:06d}"
        if row["log_id"] != expected_id:
            return False, (f"Row {number}: log_id is {row['log_id']} but {expected_id} "
                           "was expected - a row may have been deleted or inserted")
        if row["prev_hash"] != expected_prev:
            return False, (f"{row['log_id']}: previous-row fingerprint does not match - "
                           "the row before it was changed, deleted or inserted")
        if row["row_hash"] != row_fingerprint(row):
            return False, f"{row['log_id']}: this row has been changed since it was written"
        expected_prev = row["row_hash"]
    latest = rows[-1]["row_hash"] if rows else "none (empty log)"
    return True, f"Chain intact: {len(rows)} row(s) checked. Latest fingerprint: {latest}"


def check_entry(row, earlier_ids, approver_names=None):
    """Rules every row must meet. Returns a list of problems (empty if fine).

    approver_names: the people named in config.json. When given, a Decision
    row's approver must be one of them.
    """
    problems = []
    for column in ("request", "agent", "entry_type"):
        if not row[column]:
            problems.append(f"{column} is required")
    if row["agent"] and row["agent"] not in LOG_WRITERS:
        problems.append(f"agent '{row['agent']}' is not a known agent or command")
    entry = row["entry_type"]
    if entry and entry not in ENTRY_TYPES:
        problems.append(f"entry_type must be one of {ENTRY_TYPES}")
    elif entry and row["human_decision"] not in DECISION_FOR_ENTRY[entry]:
        problems.append(f"a {entry} row needs human_decision "
                        f"{' or '.join(sorted(DECISION_FOR_ENTRY[entry]))}")
    if entry == "Recommendation" and not row["recommendation"]:
        problems.append("a Recommendation row needs the recommendation")
    if entry == "Decision":
        if row["agent"] != DECISION_WRITER:
            problems.append(f"only the '{DECISION_WRITER}' command, run by a person, "
                            "can record a Decision")
        if not row["approver"]:
            problems.append("a Decision row needs the approver's name")
        elif row["approver"] in LOG_WRITERS:
            problems.append("the approver must be a person, not an agent or command")
        elif approver_names is not None and row["approver"] not in approver_names:
            problems.append(f"approver '{row['approver']}' is not a person named in config.json")
        if not row["reason"]:
            problems.append("a Decision row needs the approver's reason")
        if not re.fullmatch(r"APR-[0-9]{4,}", row["item_ref"]):
            problems.append("a Decision row must name the approval it decides (item_ref APR-0001)")
    if entry == "Correction":
        if row["item_ref"] not in earlier_ids:
            problems.append("a Correction row must point (item_ref) to an earlier LOG- row")
        if not row["reason"]:
            problems.append("a Correction row needs a reason")
    if row["approver"] and entry in ("Routing", "Recommendation"):
        problems.append(f"a {entry} row cannot carry an approver")
    return problems


def approver_names(project_dir=PROJECT_DIR):
    """Every person named as an approver in config.json."""
    approvers = load_config(project_dir).get("approvers", {})
    return set(approvers.values()) if isinstance(approvers, dict) else set()


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------

def append_entry(request, agent, entry_type, human_decision, *, item_ref="",
                 recommendation="", evidence="", approver="", reason="",
                 path=DEFAULT_LOG, timestamp=None, project_dir=PROJECT_DIR):
    """Check a new row, add it to the end of the log and return it.

    Refuses (raises LogError) if the existing log fails verification or the
    new row breaks a rule. Nothing is written in either case. Assumes one
    writer at a time (the demo has a single user).
    """
    path = ensure_log(path)
    ok, message = verify_chain(path)
    if not ok:
        raise LogError("Log not trusted, nothing written. " + message)
    rows = read_log(path)

    row = {
        "log_id": f"LOG-{len(rows) + 1:06d}",
        "timestamp": timestamp or utc_now(),
        "request": clean_text(request),
        "agent": clean_text(agent),
        "entry_type": clean_text(entry_type),
        "item_ref": clean_text(item_ref),
        "recommendation": clean_text(recommendation),
        "evidence": clean_text(evidence),
        "human_decision": clean_text(human_decision),
        "approver": clean_text(approver),
        "reason": clean_text(reason),
        "rules_version": rules_version(project_dir),
        "prev_hash": rows[-1]["row_hash"] if rows else GENESIS_HASH,
        "row_hash": "",
    }
    problems = []
    if not is_utc_timestamp(row["timestamp"]):
        problems.append("timestamp must be a real UTC time, for example 2026-12-03T14:05:09Z")
    problems += check_entry(row, {r["log_id"] for r in rows}, approver_names(project_dir))
    if problems:
        raise LogError("Row refused, nothing written: " + "; ".join(problems))
    row["row_hash"] = row_fingerprint(row)

    with open(path, "a", newline="", encoding="utf-8") as f:
        csv.writer(f, lineterminator="\n").writerow([row[c] for c in COLUMNS])
    return row


def find_entry(log_id, path=DEFAULT_LOG):
    """Read one row back by its log_id, or None if it is not there."""
    for row in read_log(path):
        if row["log_id"] == log_id:
            return row
    return None
