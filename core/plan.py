"""
The Chief of Staff's planning call and the pack budget (T37; design spec 3.1, 4.2).

One model call chooses which investigations to run this week. Code, not the
model, decides what is launched:

  - the top issue by rule always takes slot 1 as menu item M1, whatever the
    model answers, and also when the call fails, times out or is not JSON;
  - a choice is kept only if it is an eligible menu item, every slot value is
    in the week's flags, it is not a duplicate, it has a one-line reason and
    the budget still has room (at most 3 chosen by the model, 4 runs in all);
  - every dropped choice is recorded with one of the fixed DROP_REASONS;
  - the question text always comes from the eligible list (built by code from
    the menu). The model never writes a question.

One round only: choose() is called once per pack and never sees an
Investigator's output.

Budget is the pack's shared token budget. Every model stage reserves its run's
token cap before it starts and settles what it used afterwards, so the total
can never pass tokens_per_pack. It is safe to use from several threads.

Standard-library Python only.
"""

import json
import re
import threading
from pathlib import Path

from core import investigation, registry, runtime, trace

AGENT = "chief_of_staff"
ROLE = "planning"
TOP_ISSUE_MENU = "M1"
RULE_REASON = "top issue by rule"
MAX_REASON_CHARS = 200
CHOICE_TEXT_CHARS = 300
CHOICE_KEYS = ("menu_id", "slots", "reason")

MALFORMED = "malformed choice"
NOT_ON_MENU = "not on the menu"
NOT_ELIGIBLE = "not eligible this week"
SLOT_NOT_IN_FLAGS = "slot value not in the flags"
DUPLICATE = "duplicate"
NO_REASON = "no one-line reason"
OVER_BUDGET = "over budget"
DROP_REASONS = (MALFORMED, NOT_ON_MENU, NOT_ELIGIBLE, SLOT_NOT_IN_FLAGS, DUPLICATE, NO_REASON,
                OVER_BUDGET)

# The only parts of the flags the planning call is sent (contract section 5.1).
FLAG_KEYS = ("week", "as_of", "adoption_target", "functions", "top_issue", "sentiment_shifts",
             "capability_gaps", "unverified_claims", "new_claims", "overdue_conditions", "risks",
             "events", "not_available")
# Free-text columns. core/flags.py never returns them; this is a second guard.
FREE_TEXT_KEYS = {"comment", "description", "note", "notes", "summary", "title", "condition"}


# --------------------------------------------------------------------------- budget

class Budget:
    """The pack's limits (config_v2.json "budget" and "parallel") and what has been spent."""

    def __init__(self, config):
        try:
            b, p = config["budget"], config["parallel"]
            self.max_runs = int(b["investigator_runs_per_pack"])
            self.max_model_runs = int(b["model_chosen_runs"])
            self.tokens_per_pack = int(b["tokens_per_pack"])
            self.retries = int(b["retries_per_failed_run"])
            self.max_at_once = int(p["max_runs_at_once"])
            self.stagger = float(p["stagger_seconds"])
        except (KeyError, TypeError, ValueError) as e:
            raise runtime.RuntimeConfigError(
                f"config_v2.json has no usable budget or parallel settings ({type(e).__name__}: {e}). "
                "A change needs approval A8.")
        if (self.max_runs < 1 or self.max_model_runs < 0 or self.tokens_per_pack <= 0
                or self.retries < 0 or self.max_at_once < 1 or self.stagger < 0):
            raise runtime.RuntimeConfigError("config_v2.json budget: a limit is out of range.")
        self.used = 0
        self.reserved = 0
        self.stopped = False
        self.rows = []
        self.max_at_once_observed = 0
        self._lock = threading.Lock()

    def reserve(self, cap):
        """Set aside one run's token cap. True only if the pack total cannot then be passed."""
        cap = int(cap)
        with self._lock:
            if self.stopped or cap < 0 or self.used + self.reserved + cap > self.tokens_per_pack:
                return False
            self.reserved += cap
            return True

    def settle(self, cap, used):
        """Release a reservation and add what the run really used."""
        with self._lock:
            self.reserved = max(0, self.reserved - int(cap))
            self.used += int(used)

    def stop(self):
        """A spend cap was seen: nothing further starts."""
        with self._lock:
            self.stopped = True

    def observe(self, at_once):
        with self._lock:
            self.max_at_once_observed = max(self.max_at_once_observed, int(at_once))

    def add_row(self, role, result, max_seconds=None):
        """One cost row per model run. `result` is a RunResult or a dict with the same names."""
        get = result.get if isinstance(result, dict) else lambda k, d=None: getattr(result, k, d)
        row = {"role": role, "run_id": get("run_id", "") or "", "status": get("status", "") or "",
               "steps": get("steps", 0) or 0, "tokens_in": get("tokens_in", 0) or 0,
               "tokens_out": get("tokens_out", 0) or 0, "seconds": get("seconds", 0) or 0,
               "max_seconds": max_seconds if max_seconds is not None else get("max_seconds")}
        with self._lock:
            self.rows.append(row)
        return row


# --------------------------------------------------------------------------- input

def _same(a, b):
    return a["menu_id"] == b["menu_id"] and a["slots"] == b["slots"]


def slot_one(flags, eligible):
    """The run the rule fixes: M1 for the top issue's function, or None."""
    issue = (flags or {}).get("top_issue")
    if not isinstance(issue, dict) or not issue.get("function"):
        return None
    item = {"menu_id": TOP_ISSUE_MENU, "slots": {"function": issue["function"]}, "question": ""}
    for e in eligible or []:
        if _same(e, item):
            item["question"] = e.get("question", "")
            break
    return item


def allowed_model_runs(flags, eligible, budget):
    taken = 1 if slot_one(flags, eligible) else 0
    return max(0, min(budget.max_model_runs, budget.max_runs - taken))


def _strip_free_text(obj):
    if isinstance(obj, dict):
        return {k: _strip_free_text(v) for k, v in obj.items() if k not in FREE_TEXT_KEYS}
    if isinstance(obj, list):
        return [_strip_free_text(x) for x in obj]
    return obj


def plan_input(flags, eligible, budget):
    """Everything the planning call is sent. No staff text and no Investigator prose."""
    first = slot_one(flags, eligible)
    rest = [{"menu_id": e["menu_id"], "slots": dict(e["slots"]), "question": e.get("question", "")}
            for e in eligible or [] if not (first and _same(e, first))]
    return {"week": (flags or {}).get("week"),
            "flags": _strip_free_text({k: flags[k] for k in FLAG_KEYS if k in (flags or {})}),
            "already_included": first,
            "eligible": rest,
            "runs_you_may_choose": allowed_model_runs(flags, eligible, budget)}


# --------------------------------------------------------------------------- the answer

def parse_choices(text):
    """(choices, "") or (None, why). Accepts the JSON object alone or inside one code fence."""
    t = (text or "").strip()
    m = re.match(r"^```(?:json)?\s*(.*?)\s*```$", t, re.DOTALL | re.IGNORECASE)
    if m:
        t = m.group(1)
    try:
        obj = json.loads(t)
    except ValueError:
        return None, "the planning answer is not JSON"
    if not isinstance(obj, dict) or not isinstance(obj.get("choices"), list):
        return None, "the planning answer has no 'choices' list"
    return obj["choices"], ""


def flag_values(flags):
    """Slot name -> every value the flags hold under that name (function, measure, use_case)."""
    found = {}

    def walk(obj):
        if isinstance(obj, dict):
            for k, v in obj.items():
                if isinstance(v, str):
                    found.setdefault(k, set()).add(v)
                else:
                    walk(v)
        elif isinstance(obj, list):
            for x in obj:
                walk(x)

    walk(flags or {})
    return found


def _choice_text(choice):
    try:
        text = choice if isinstance(choice, str) else json.dumps(choice, ensure_ascii=False,
                                                                 sort_keys=True)
    except (TypeError, ValueError):
        text = repr(choice)
    return trace.redact(" ".join(text.split()))[:CHOICE_TEXT_CHARS]


def _drop_reason(choice, kept, first, eligible, values, menu_ids, allowed):
    if (not isinstance(choice, dict) or any(k not in choice for k in CHOICE_KEYS)
            or not isinstance(choice["menu_id"], str) or not isinstance(choice["slots"], dict)):
        return MALFORMED
    menu_id, slots = choice["menu_id"], choice["slots"]
    if menu_id not in menu_ids:
        return NOT_ON_MENU
    if not any(e["menu_id"] == menu_id for e in eligible):
        return NOT_ELIGIBLE
    if any(not isinstance(v, str) or v not in values.get(k, ()) for k, v in slots.items()):
        return SLOT_NOT_IN_FLAGS
    if not any(e["menu_id"] == menu_id and e["slots"] == slots for e in eligible):
        return NOT_ELIGIBLE
    if any(_same(choice, r) for r in ([first] if first else []) + kept):
        return DUPLICATE
    reason = choice["reason"]
    if (not isinstance(reason, str) or not reason.strip() or len(reason.strip()) > MAX_REASON_CHARS
            or "\n" in reason.strip() or "\r" in reason.strip()):
        return NO_REASON
    if len(kept) >= allowed:
        return OVER_BUDGET
    return None


def enforce(choices, flags, eligible, budget, menu_ids=None):
    """Apply the menu, the flags and the budget to the model's choices, in the order given.
    Returns {"runs": [...], "dropped": [...]}; slot 1 is the rule's run when there is a top issue."""
    eligible = list(eligible or [])
    if menu_ids is None:
        menu_ids = set(investigation.load_menu())
    first = slot_one(flags, eligible)
    values = flag_values(flags)
    allowed = allowed_model_runs(flags, eligible, budget)
    kept, dropped = [], []
    for choice in choices or []:
        why = _drop_reason(choice, kept, first, eligible, values, menu_ids, allowed)
        if why is not None:
            dropped.append({"choice": _choice_text(choice), "reason": why})
            continue
        item = next(e for e in eligible if _same(e, choice))
        kept.append({"menu_id": item["menu_id"], "slots": dict(item["slots"]),
                     "question": item.get("question", ""),       # code's question, never the model's
                     "chosen_by": "model", "reason": trace.redact(choice["reason"].strip())})
    runs = []
    if first:
        runs.append(dict(first, slot=1, chosen_by="rule", reason=RULE_REASON))
    for i, k in enumerate(kept):
        runs.append(dict(k, slot=2 + i))
    return {"runs": runs, "dropped": dropped}


# --------------------------------------------------------------------------- the call

def choose(flags, eligible, *, client, project_dir, budget, parent_run_id, run_options=None):
    """The one planning call for a pack. Returns {"runs", "dropped", "model_status", "run_id",
    "problem"}. Slot 1 never depends on the model."""
    project_dir = Path(project_dir)
    eligible = list(eligible or [])
    first = slot_one(flags, eligible)
    if first and not first["question"]:
        try:
            built = investigation.build_question(first["menu_id"], first["slots"],
                                                 project_dir=project_dir)
            eligible = eligible + [built]
        except (investigation.QuestionError, OSError, KeyError):
            pass                                  # the run itself will then report why it failed
    menu_ids = set(investigation.load_menu(project_dir))
    out = {"model_status": "not_called", "run_id": "", "problem": ""}
    choices = []
    payload = plan_input(flags, eligible, budget)

    if not payload["eligible"] or not payload["runs_you_may_choose"]:
        out["problem"] = "nothing left to choose, so the planning call was not made"
    else:
        try:
            config = runtime.load_config_v2(project_dir)
            agent = runtime.load_agent(AGENT, config, project_dir)
        except (runtime.RuntimeConfigError, KeyError) as e:
            agent = None
            out.update(model_status="failed", problem=f"the planning agent could not be loaded: {e}")
        if agent is not None and not budget.reserve(agent.max_tokens):
            out["problem"] = ("a spend cap was seen earlier, so the planning call was not made"
                              if budget.stopped else
                              "the pack token budget cannot cover the planning call")
        elif agent is not None:
            used, res = 0, None
            try:
                res = runtime.run_agent(
                    agent, json.dumps(payload, sort_keys=True, ensure_ascii=False), client,
                    registry.Registry(), runs_dir=project_dir / "runs", model=config["model"],
                    parent_run_id=parent_run_id, names=runtime.blocked_names(project_dir),
                    config_version=config.get("version", ""), **(run_options or {}))
                used = res.tokens_in + res.tokens_out
            finally:
                budget.settle(agent.max_tokens, used)
            budget.add_row(ROLE, res, max_seconds=agent.max_seconds)
            if res.stop_pack:
                budget.stop()
            out.update(model_status=res.status, run_id=res.run_id)
            if res.status == "complete":
                choices, out["problem"] = parse_choices(res.final_text)
                choices = choices or []
            else:
                detail = " ".join(x for x in (res.stop_reason, res.error_type) if x)
                out["problem"] = f"the planning call ended {res.status}" + (f" ({detail})" if detail else "")

    result = enforce(choices, flags, eligible, budget, menu_ids=menu_ids)
    assert len(result["runs"]) <= budget.max_runs, "more runs planned than the budget allows"
    return dict(result, **out)
