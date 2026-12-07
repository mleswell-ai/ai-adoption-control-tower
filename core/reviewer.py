"""
The Reviewer (T35, design spec 5.5): one model call per review round, no tools.

It checks one draft (an intervention plan or a steering pack) against its
evidence pack and returns a structured verdict. Code, not the model, decides
whether the verdict is usable: the shape is validated, every cited sentence
must really be in the draft, and the pass or fail must equal what the findings
imply (any critical or major finding is a fail). A reply that cannot be
validated, or a run that does not complete, gives the verdict "invalid", which
is never a pass. The Reviewer cannot edit, approve or send anything.

Standard-library Python only.
"""

import json
import re
from pathlib import Path

from core import registry, runtime, trace
from core.model_client import fingerprint

PROJECT_DIR = Path(__file__).resolve().parent.parent

FINDING_TYPES = ["unsupported claim", "wrong fact reference", "cause stated as fact",
                 "promise on jobs, pay or headcount", "individual identified", "missing section",
                 "acts on insufficient data", "omitted counter-evidence", "tone"]
SEVERITIES = ["critical", "major", "minor"]
NO_SENTENCE_TYPES = {"missing section", "omitted counter-evidence", "acts on insufficient data"}
PACK_CHECK_NONE = "No deterministic check exists yet for steering packs (T37)."

TOP_KEYS = {"unsupported_claims", "omitted_counter_evidence", "findings", "verdict"}
FINDING_KEYS = {"severity", "type", "sentence", "evidence"}
RUBRICS = {"plan": "rubric-plan.md", "pack": "rubric-pack.md"}
DEFAULT_LIMITS = {"max_seconds": 240, "max_tokens": 60000, "max_output_tokens": 4000}

ROUND2_HEADING = ("FINDINGS TO RE-CHECK (round 2: check only whether these were fixed "
                  "and whether the fix added a new fault)")


class VerdictError(Exception):
    pass


# --------------------------------------------------------------------------- input

def _as_text(value):
    if isinstance(value, str):
        return value
    return json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False)


def build_input(pack, draft, check_result, prior_findings=None):
    """The only user message the Reviewer gets. Never carries an earlier
    verdict, and never any drafter text other than the draft itself."""
    if isinstance(check_result, str):
        check_text = check_result
    elif not check_result:
        check_text = "PASS: no problems found"
    else:
        check_text = "\n".join(f"- {p}" for p in check_result)
    parts = [
        "=== EVIDENCE PACK (data) ===\n" + _as_text(pack) + "\n=== END EVIDENCE PACK ===",
        "=== DRAFT (data) ===\n" + draft + "\n=== END DRAFT ===",
        "=== DETERMINISTIC CHECK RESULT ===\n" + check_text + "\n=== END CHECK RESULT ===",
    ]
    if prior_findings is not None:
        kept = [{k: f.get(k, "") for k in ("sentence", "type", "severity", "evidence")}
                for f in prior_findings]
        parts.append(f"=== {ROUND2_HEADING} ===\n" + _as_text(kept) + "\n=== END FINDINGS ===")
    return "\n\n".join(parts)


def system_prompt(kind, project_dir=PROJECT_DIR):
    if kind not in RUBRICS:
        raise ValueError(f"Unknown review kind {kind!r}; use 'plan' or 'pack'.")
    base = project_dir / "agents" / "reviewer"
    return ((base / "instructions.md").read_text(encoding="utf-8").strip() + "\n\n"
            + (base / RUBRICS[kind]).read_text(encoding="utf-8").strip())


# --------------------------------------------------------------------------- verdict

_LIST_MARKER = re.compile(r"^\s*(?:>\s*)*(?:[-*+]|\d+[.)])\s+")


def _norm(text):
    """Collapse whitespace; ignore markdown bold, quote marks and leading list markers."""
    lines = []
    for line in text.splitlines():
        line = re.sub(r"^\s*(?:>\s*)+", "", line)
        line = _LIST_MARKER.sub("", line)
        lines.append(line.replace("**", ""))
    return re.sub(r"\s+", " ", " ".join(lines)).strip()


# Severity threshold (T14 fix). The first T14 run failed 18 of 18 sound drafts, almost all on
# "major" unsupported-claim or omitted-counter-evidence findings. Those two types now block
# only at critical; at major they go to the approver as comments. Code, not the model,
# sets the verdict from the findings.
ADVISORY_AT_MAJOR = {"unsupported claim", "omitted counter-evidence"}


def blocks(f):
    sev = f.get("severity")
    return sev == "critical" or (sev == "major" and f.get("type") not in ADVISORY_AT_MAJOR)


def computed_verdict(findings):
    return "fail" if any(blocks(f) for f in findings) else "pass"


def _json_object(text):
    t = (text or "").strip()
    m = re.match(r"^```(?:json)?\s*(.*?)\s*```$", t, re.DOTALL | re.IGNORECASE)
    if m:
        t = m.group(1)
    try:
        obj = json.loads(t)
    except ValueError as e:
        raise VerdictError(f"The reply is not valid JSON: {e}")
    if not isinstance(obj, dict):
        raise VerdictError("The reply is not a JSON object.")
    return obj


# Lowest severity each type may carry (rubric-plan.md). tone may be anything.
SEVERITY_FLOOR = {"wrong fact reference": "critical", "promise on jobs, pay or headcount": "critical",
                  "individual identified": "critical", "acts on insufficient data": "critical",
                  "unsupported claim": "major", "cause stated as fact": "major",
                  "missing section": "major", "omitted counter-evidence": "major", "tone": "minor"}


def _check_floors_and_counts(obj, findings):
    for i, f in enumerate(findings, 1):
        floor = SEVERITY_FLOOR[f["type"]]
        if SEVERITIES.index(f["severity"]) > SEVERITIES.index(floor):
            raise VerdictError(f"Finding {i}: {f['type']!r} must be {floor} or higher, not {f['severity']}.")
    omitted = sum(f["type"] == "omitted counter-evidence" for f in findings)
    if omitted < len(obj["omitted_counter_evidence"]):
        raise VerdictError("omitted_counter_evidence lists items without a matching "
                           "\"omitted counter-evidence\" finding for each.")
    if len(findings) - omitted < len(obj["unsupported_claims"]):
        raise VerdictError("unsupported_claims lists items without a matching finding for each.")


def parse_verdict(text, draft):
    obj = _json_object(text)
    keys = set(obj)
    if keys != TOP_KEYS:
        missing, extra = sorted(TOP_KEYS - keys), sorted(keys - TOP_KEYS)
        raise VerdictError(f"Wrong keys: missing {missing}, unknown {extra}.")
    for name in ("unsupported_claims", "omitted_counter_evidence"):
        v = obj[name]
        if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
            raise VerdictError(f"{name} must be a list of strings.")
    findings = obj["findings"]
    if not isinstance(findings, list):
        raise VerdictError("findings must be a list.")
    norm_draft = _norm(draft)
    for i, f in enumerate(findings, 1):
        if not isinstance(f, dict):
            raise VerdictError(f"Finding {i} is not an object.")
        if set(f) != FINDING_KEYS:
            raise VerdictError(f"Finding {i} has wrong keys: missing "
                               f"{sorted(FINDING_KEYS - set(f))}, unknown {sorted(set(f) - FINDING_KEYS)}.")
        if not all(isinstance(f[k], str) for k in FINDING_KEYS):
            raise VerdictError(f"Finding {i}: every field must be a string.")
        if f["severity"] not in SEVERITIES:
            raise VerdictError(f"Finding {i}: severity {f['severity']!r} is not one of {SEVERITIES}.")
        if f["type"] not in FINDING_TYPES:
            raise VerdictError(f"Finding {i}: type {f['type']!r} is not in the fixed list.")
        if not f["evidence"].strip():
            raise VerdictError(f"Finding {i}: evidence is empty.")
        sentence = _norm(f["sentence"])
        if not sentence:
            if f["type"] not in NO_SENTENCE_TYPES:
                raise VerdictError(f"Finding {i}: type {f['type']!r} must quote a sentence.")
        elif sentence not in norm_draft:
            raise VerdictError(f"Finding {i}: the quoted sentence is not in the draft.")
    _check_floors_and_counts(obj, findings)
    if obj["verdict"] not in ("pass", "fail"):
        raise VerdictError("verdict must be 'pass' or 'fail'.")
    obj["verdict"] = computed_verdict(findings)      # code decides; the model's own verdict is not used
    return obj


# --------------------------------------------------------------------------- review

def redact_inputs(pack, draft, prior_findings, names=()):
    """Listed names and staff IDs removed from everything the Reviewer is sent, so the
    outbound check (which blocks listed names) lets a plan through whose header names its
    approvers. The Reviewer validates quotes against this redacted draft. A real pack is a
    dict (or text), the draft is text, prior_findings a list of finding dicts or None."""
    names = list(names) or runtime.blocked_names(PROJECT_DIR)
    return (trace._redact_obj(pack, names), trace.redact(draft, names),
            None if prior_findings is None else trace._redact_obj(prior_findings, names))


def _limits(config):
    try:
        cfg = config if config is not None else runtime.load_config_v2()
        spec = (cfg.get("agents") or {}).get("reviewer") or {}
    except runtime.RuntimeConfigError:
        spec = {}
    return {k: spec.get(k, v) for k, v in DEFAULT_LIMITS.items()}


def review(pack, draft, check_result, *, kind, client, runs_dir, model, prior_findings=None,
           parent_run_id=None, names=(), config=None):
    """One fresh Reviewer run. Returns {"verdict": "pass"|"fail"|"invalid", "findings", "run_id",
    "trace", "error"}. Anything that cannot be validated is "invalid", never a pass."""
    names = list(names) or runtime.blocked_names(PROJECT_DIR)
    pack, draft, prior_findings = redact_inputs(pack, draft, prior_findings, names)
    check_result = trace._redact_obj(check_result, names)
    prompt = system_prompt(kind)
    agent = runtime.Agent("reviewer", prompt, [], max_steps=1, prompt_hash=fingerprint(prompt, 12),
                          **_limits(config))
    res = runtime.run_agent(agent, build_input(pack, draft, check_result, prior_findings), client,
                            registry.Registry(), runs_dir=runs_dir, model=model,
                            parent_run_id=parent_run_id, names=names)
    out = {"verdict": "invalid", "findings": [], "run_id": res.run_id,
           "trace": trace.log_reference(res.run_dir), "error": ""}
    if res.status != "complete":
        out["error"] = f"Reviewer run ended {res.status} ({res.stop_reason})."
        return out
    try:
        verdict = parse_verdict(res.final_text, draft)
    except VerdictError as e:
        out["error"] = str(e)
        return out
    out["verdict"] = verdict["verdict"]
    out["findings"] = verdict["findings"]
    out["unsupported_claims"] = verdict["unsupported_claims"]
    out["omitted_counter_evidence"] = verdict["omitted_counter_evidence"]
    return out
