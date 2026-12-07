"""
Change and Enablement version 2: the plan drafted by a model with three tools (T35).

The pack is built in code first. If no plan is indicated, or the data cannot
support one, no model is called. Otherwise the agent (config_v2.json,
"change_enablement": 5 steps) calls its three tools in order and writes the plan.
plan_check.check runs on the text and its problems are reported; the review loop
(core/review_loop.py) decides what to do with them. Nothing here raises A3:
core/change.py submit_plan is unchanged.

Standard-library Python only.
"""

import json
import re
from pathlib import Path

from core import change, plan_check, runtime, trace
from tools import change_tools

PROJECT_DIR = runtime.PROJECT_DIR
REQUEST = "Draft an intervention plan"
# The version 1 agent read these two files itself; the version 2 model has no file access,
# so code appends them to its system prompt (found in the T35 T11 re-run, attempt 1).
KNOWLEDGE = ("agents/change-enablement/plan-template.md", "knowledge/change-principles.md")
KNOWLEDGE_NOTE = ("In version 2 every figure comes from your evidence_pack tool, not from tower.py. "
                  "Code writes the header; start at section 1.")


def system_prompt(base, project_dir):
    parts = [base, KNOWLEDGE_NOTE]
    for rel in KNOWLEDGE:
        parts.append(f"=== {rel} ===\n" + (Path(project_dir) / rel).read_text(encoding="utf-8"))
    return "\n\n".join(parts)


def build_header(pack):
    """The plan header, written by code from the real pack in the layout plan_check requires."""
    a = pack["approvals"]
    return (f"# Intervention plan (DRAFT) - {pack['request']['audience']}\n\n"
            f"Evidence pack: {pack['pack_id']} | As of {pack['as_of_date']} | Synthetic data - "
            f"Fictional Services (fictional organisation) | Config version {pack['config_version']}\n"
            f"Status: Draft for approval. Nothing in this plan has been sent to anyone. Approvals: "
            f"A3 {a['A3']['name']} ({a['A3']['role']}) for the plan, then "
            f"A4 {a['A4']['name']} ({a['A4']['role']}) for the messages.\n\n")


def with_header(pack, text):
    """Code's header, then the model's text from its first "## " heading. Any header block
    the model wrote before that is dropped."""
    m = re.search(r"(?m)^## ", text)
    return build_header(pack) + (text[m.start():] if m else text.lstrip())


def draft_plan(function, *, client, project_dir=PROJECT_DIR, role_levels=None, notes="",
               feedback=None, runs_dir=None, data_root=None):
    """Returns {"status", "text", "pack", "run", "problems"}. status is "no_plan",
    "drafted" or the run's own status (incomplete, timed_out, failed ...)."""
    project_dir = Path(project_dir)
    root = Path(data_root or project_dir)
    out = {"status": "", "text": "", "pack": None, "run": None, "problems": [],
           "reason": ""}
    try:
        pack = change.build_pack(function, role_levels, notes, root)
    except change.ChangeError as e:
        return dict(out, status="no_plan", reason=str(e))
    out["pack"] = pack
    if not pack["plan_indicated"]:
        return dict(out, status="no_plan", reason=pack["no_plan_reason"])

    config = runtime.load_config_v2(project_dir)
    agent = runtime.load_agent("change_enablement", config, project_dir)
    agent.system_prompt = system_prompt(agent.system_prompt, project_dir)
    agent.prompt_hash = runtime.fingerprint(agent.system_prompt, 12)
    registry, state = change_tools.build_registry(project_dir, function, role_levels, notes, data_root)
    names = runtime.blocked_names(project_dir)
    # Check problems and findings can quote a plan header that names the approvers; the
    # outbound check would refuse the request, so listed names and staff IDs are removed.
    feedback = trace._redact_obj(feedback, names)
    task = json.dumps({"function": function, "role_levels": role_levels, "request": REQUEST,
                       "feedback": feedback}, ensure_ascii=False, sort_keys=True)
    res = runtime.run_agent(agent, task, client, registry, runs_dir=runs_dir or project_dir / "runs",
                            model=config["model"], names=names,
                            config_version=config.get("version", ""))
    out.update(run=res, state=state)
    if res.status == "complete" and state["done"] != change_tools.ORDER:
        # A plan written without all three tools has no evidence behind it (T11 re-run).
        out.update(status="tools_not_called",
                   problems=["the three tools were not all called, in order, before the plan"])
    elif res.status == "complete":
        text = with_header(pack, res.final_text)
        out.update(status="drafted", text=text)
        out["problems"] = plan_check.check(text, pack)
    else:
        out["status"] = res.status
    return out


def make_draft_fn(function, **kw):
    """The drafter for core/review_loop.run_loop: draft_fn(feedback) -> plan text."""
    def draft_fn(feedback):
        res = draft_plan(function, feedback=feedback, **kw)
        draft_fn.last = res
        return res["text"]
    draft_fn.last = None
    return draft_fn

