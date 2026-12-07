"""
Incident record for a held steering pack (T37, contract section 7).

When the Investigators disagree on a figure, the pack run holds approval A5
(the Decision Log has a Recommendation row starting "A5 held: figures
disagree"). Only the system owner, running `python tower.py incident record
RUN-... --cause "..."`, can release it. The command writes one Correction row
that points at the hold row. It releases nothing else and raises no approval:
the owner then runs `python tower.py pack-v2 submit RUN-...`.

No code, test on real data or agent runs `record`. Tests call it only inside a
temporary project copy.

Standard-library Python only.
"""

from pathlib import Path

from core import decision_log, runtime

PROJECT_DIR = runtime.PROJECT_DIR
HOLD_PREFIX = "A5 held: figures disagree"
WRITER = "tower request"          # an existing log writer run by a person (open question O3, option a)
MIN_CAUSE_CHARS = 10


class IncidentError(Exception):
    """The incident could not be recorded. Nothing was written."""


def _log_path(project_dir):
    return Path(project_dir) / "data" / "decision_log.csv"


def find_hold(pack_run_id, project_dir=PROJECT_DIR):
    """The "A5 held: figures disagree" row for this pack run, or None."""
    for r in decision_log.read_log(_log_path(project_dir)):
        if (r["agent"] == "Chief of Staff" and r["entry_type"] == "Recommendation"
                and r["item_ref"] == pack_run_id and r["recommendation"].startswith(HOLD_PREFIX)):
            return r
    return None


def hold_released(pack_run_id, project_dir=PROJECT_DIR):
    """True once a Correction row written by the incident command points at the hold row."""
    hold = find_hold(pack_run_id, project_dir)
    if hold is None:
        return False
    return any(r["entry_type"] == "Correction" and r["item_ref"] == hold["log_id"] and r["agent"] == WRITER
               for r in decision_log.read_log(_log_path(project_dir)))


def record(pack_run_id, cause, *, project_dir=PROJECT_DIR):
    """Owner only. Write one Correction row that releases the hold. Returns the row."""
    cause = " ".join(str(cause or "").split())
    hold = find_hold(pack_run_id, project_dir)
    if hold is None:
        raise IncidentError(f"{pack_run_id} has no held pack: there is no 'A5 held' row for it in "
                            "the Decision Log. Nothing was written.")
    if hold_released(pack_run_id, project_dir):
        raise IncidentError(f"The hold on {pack_run_id} has already been released. Nothing was written.")
    if len(cause) < MIN_CAUSE_CHARS:
        raise IncidentError(f"Give the cause in at least {MIN_CAUSE_CHARS} characters (--cause \"...\"). "
                            "Nothing was written.")
    return decision_log.append_entry(
        request=f"Incident record for {pack_run_id}: figures disagreed between Investigator runs",
        agent=WRITER, entry_type="Correction", human_decision="n/a", item_ref=hold["log_id"],
        recommendation=f"Cause of the figure disagreement recorded for {pack_run_id}; "
                       "the hold on A5 is released. Nothing is approved by this row.",
        evidence=f"pack-v2 run: {pack_run_id}; hold row: {hold['log_id']}",
        reason=cause, path=_log_path(project_dir), project_dir=project_dir)
