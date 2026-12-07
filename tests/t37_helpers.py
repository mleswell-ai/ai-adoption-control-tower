"""
Shared helpers for tests/test_t37_integration.py (T37, builder B6).

  make_project()    a temporary copy of the NAMED folders only (never a sealed folder), plus
                    load_data.py, tower.py and the root data-dictionary.md, with
                    data/approvals.csv and data/decision_log.csv reset to header only and the
                    routing_v2 fingerprint written into the copy's config_v2.json
  remove_project()  removal that clears the Windows read-only bit and retries
  Roles             one scripted client per role; an unscripted role fails cleanly
  happy_roles()     the scripted answers for a whole clean run on week 26
  stub_investigate() an investigate_fn stand-in that returns chosen facts and hypotheses

Standard-library Python only.
"""
import csv
import hashlib
import json
import os
import shutil
import stat
import sys
import tempfile
import threading
import time
from pathlib import Path

from core import change, runtime
from core import router_v2
from core.model_client import ModelError
from tests.test_change_v2 import CALLS, good_plan
from tests.test_runtime import ScriptedClient, text_reply, tool_reply

PROJECT = Path(__file__).resolve().parent.parent
COPY_DIRS = ["core", "tools", "agents", "knowledge", "rules", "data", "data_v2", "derived"]
COPY_FILES = ["load_data.py", "tower.py", "data-dictionary.md"]
IGNORE = shutil.ignore_patterns("__pycache__", ".git", "sealed")
SENTENCE_ON_EVERY_PAGE = ("Licence cost and hours are shown side by side and are never "
                          "netted into a cash figure.")
STEER = "Look first at Finance, where adoption has stalled, and then at the benefit claim still awaiting evidence."


def _clear_read_only(func, path, _exc):
    os.chmod(path, stat.S_IWRITE)
    func(path)


def remove_project(tmp):
    """shutil.rmtree that clears the read-only bit and retries (Windows)."""
    if sys.version_info >= (3, 12):
        shutil.rmtree(tmp, onexc=_clear_read_only)
    else:
        shutil.rmtree(tmp, onerror=_clear_read_only)


def header_only(path):
    with path.open(encoding="utf-8", newline="") as f:
        header = next(csv.reader(f))
    with path.open("w", encoding="utf-8", newline="") as f:
        csv.writer(f, lineterminator="\r\n").writerow(header)


def approve_routing_v2(tmp, config_edit=None):
    """Write the copy's own routing_v2 fingerprint into the copy's config_v2.json (disclosed in
    the tests: the master copy stays 'not approved')."""
    path = tmp / "data" / "config_v2.json"
    config = json.loads(path.read_text(encoding="utf-8"))
    config["routing_v2_fingerprint"] = router_v2.fingerprint(tmp)
    config["parallel"]["stagger_seconds"] = 0          # test copy only: no real 2 s pauses between launches
    if config_edit:
        config_edit(config)
    path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")


def make_project(prefix="ct_t37_int_", config_edit=None):
    tmp = Path(tempfile.mkdtemp(prefix=prefix))
    for d in COPY_DIRS:
        if (PROJECT / d).is_dir():
            shutil.copytree(PROJECT / d, tmp / d, ignore=IGNORE)
    for f in COPY_FILES:
        if (PROJECT / f).is_file():
            shutil.copy2(PROJECT / f, tmp / f)
    header_only(tmp / "data" / "approvals.csv")
    header_only(tmp / "data" / "decision_log.csv")
    approve_routing_v2(tmp, config_edit)
    return tmp


def sha_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------- scripted clients

class RoleClient(ScriptedClient):
    def __init__(self, role, replies):
        super().__init__(replies)
        self.role = role


class Roles:
    """Anything with .get(role). A scripted role gets its own client; any other role gets a client
    whose first call raises a clean ModelError, so a stage nobody scripted fails, never hangs."""

    def __init__(self, scripts=None, default_error=True):
        self.scripts = dict(scripts or {})
        self.clients = {}
        self.asked = []
        self.lock = threading.Lock()
        self.default_error = default_error

    def get(self, role):
        with self.lock:
            self.asked.append(role)
            if role not in self.clients:
                replies = self.scripts.get(role)
                if isinstance(replies, ScriptedClient):          # a ready-made client (a fake clock)
                    replies.role = role
                    self.clients[role] = replies
                    return replies
                if replies is None:
                    replies = [ModelError("no_script", f"no scripted answer for role {role}")]
                self.clients[role] = RoleClient(role, replies)
            return self.clients[role]

    @property
    def roles(self):
        return list(self.asked)

    def calls(self, role):
        c = self.clients.get(role)
        return len(c.bodies) if c else 0

    def total_calls(self):
        return sum(len(c.bodies) for c in self.clients.values())


def verdict_json(findings=()):
    findings = list(findings)
    return json.dumps({"unsupported_claims": [f["sentence"] for f in findings],
                       "omitted_counter_evidence": [], "findings": findings,
                       "verdict": "fail" if findings else "pass"})


PASS = verdict_json()
FAIL = verdict_json([{"severity": "critical", "type": "unsupported claim",
                      "sentence": SENTENCE_ON_EVERY_PAGE,
                      "evidence": "Evidence: no cash figure is derived anywhere in the pack."}])


def hyp(for_=("F1",), against=(), **kw):
    base = {"factor": "worry or job security", "about": "Finance", "support": "supported",
            "statement": "Worry about jobs may be holding adoption back.",
            "evidence_for": list(for_), "evidence_against": list(against),
            "would_settle": "A short survey of the function."}
    return dict(base, **kw)


def report(*hypotheses, **kw):
    base = {"status": "complete", "hypotheses": list(hypotheses), "no_finding_reason": "",
            "not_checked": [], "flags_for_people": []}
    return dict(base, **kw)


def investigator_replies(tin=1000, tout=100):
    """One tool call, then a report that passes check_report (the same as tests/test_wave.py)."""
    return [tool_reply(("adoption_summary", {}), tin=tin, tout=tout),
            text_reply(json.dumps(report(hyp())), tin=tin, tout=tout)]


def planning_reply(*choices):
    return text_reply(json.dumps({"choices": list(choices)}))


M4_UC004 = {"menu_id": "M4", "slots": {"use_case": "UC-004"}, "reason": "Unverified benefit claim."}
M6_TAX = {"menu_id": "M6", "slots": {"function": "Tax"}, "reason": "Leading function."}
M3_FINANCE = {"menu_id": "M3", "slots": {"function": "Finance"}, "reason": "Capability gap."}


def plan_stage_replies(root, verdict=PASS):
    """Change and Enablement drafter (three tool calls, then the plan) and its Reviewer."""
    pack = change.build_pack("Finance", None, "", root)
    return {"plan_change_enablement_1": CALLS + [text_reply(good_plan(pack))],
            "plan_reviewer_1": [text_reply(verdict)]}


def happy_scripts(root, *, choices=None, pack_verdicts=(PASS,), steer=STEER, plan_verdict=PASS,
                  investigators=(1, 2, 3)):
    choices = [M4_UC004, M6_TAX] if choices is None else choices
    scripts = {"planning": [planning_reply(*choices)]}
    for i in investigators:
        scripts[f"investigator_{i}"] = investigator_replies()
    scripts.update(plan_stage_replies(root, plan_verdict))
    for n, v in enumerate(pack_verdicts, start=1):
        scripts[f"pack_reviewer_{n}"] = [text_reply(v)]
        scripts[f"pack_chief_of_staff_steer_{n}"] = [text_reply(steer)]
    return scripts


def happy_roles(root, **kw):
    return Roles(happy_scripts(root, **kw))


# --------------------------------------------------------------------------- stand-in Investigators

def fact(fid, measure="weekly active rate", group="Finance", period="weeks 23 to 26", value=34.0,
         unit="%", source="data/usage_weekly.csv"):
    return {"id": fid, "measure": measure, "group": group, "period": period, "value": value,
            "unit": unit, "source": source, "call": "adoption_summary#1"}


def stub_investigate(script, default=None):
    """An investigate_fn driven by a per-role script: facts, hypotheses, status, tokens. The
    client it is given is a RoleClient, so its role is client.role."""
    script = script or {}

    def fn(menu_id, slots, *, client, project_dir, data_root, parent_run_id, **kw):
        role = getattr(client, "role", str(client))
        spec = dict(default or {}, **script.get(role, {}))
        time.sleep(spec.get("delay", 0))
        status = spec.get("status", "complete")
        rid = "RUN-" + hashlib.sha1(role.encode()).hexdigest()[:12]
        res = runtime.RunResult(rid, "investigator",
                                status if status in ("failed", "timed_out") else "complete")
        res.steps, res.seconds = 2, 1.5
        res.tokens_in, res.tokens_out = spec.get("tokens", (1000, 100))
        res.stop_reason = {"failed": "error", "timed_out": "max_seconds"}.get(status, "end_turn")
        res.error_type = spec.get("error_type", "rate_limit" if status == "failed" else "")
        usable = status in ("complete", "insufficient_data")
        return {"status": status, "problems": [], "markdown": "",
                "report": report(*spec.get("hypotheses", [hyp()])) if usable else None,
                "run": res, "facts": spec.get("facts", [fact("F1")]), "insufficient": [],
                "question": {"menu_id": menu_id, "slots": slots, "question": "q"}}
    return fn
