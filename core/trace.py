"""
Trace for Control Tower version 2 (T33): the technical record of each run.

One folder per run, runs/RUN-.../ :
  run.json          what was asked: agent, task, limits, model, config version
  trace.jsonl       one line per event (fields in design spec 7.3)
  responses/        full model responses, keyed by agent and step, for replay
  results/          full tool results, stored beside the trace
  summary.json      one-line summary: status, steps, tokens, seconds, stop reason
  final.txt         the agent's final answer (stamped REPLAY in a replay)

Redaction (design spec 7.3): before any text is written, staff-ID patterns,
names listed in config.json and key-like strings are replaced. Request headers
and environment variables are never passed to this module, which is how the
key is kept out of every trace; tests search every file to check it.

Retention (design spec 7.3, D33): purge() deletes trace content, stored
results and stored responses older than trace_retention_days and keeps the
summary, which holds counts and references only. A purged run cannot be
replayed.

Tracing follows DSIT (2025) Code of Practice for the Cyber Security of AI
(log system and user actions) and NCSC (2026) on logging agent traces;
sources in RUNTIME.md.

Standard-library Python only.
"""

import hashlib
import json
import os
import re
import shutil
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

from core.model_client import STAFF_ID, name_pattern     # one definition for sending and tracing

KEY_PATTERNS = [re.compile(r"sk-ant-[A-Za-z0-9_\-]{6,}"),
                re.compile(r"(?i)bearer\s+[A-Za-z0-9_\-]{16,}"),
                re.compile(r"(?i)x-api-key")]
SUMMARY_LEN = 300


def utc_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def sha(text, length=16):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:length]


def canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def redact(text, names=()):
    text = STAFF_ID.sub("[STAFF-ID]", text)
    for name in names:
        if name:
            text = name_pattern(name).sub("[NAME]", text)
    for rx in KEY_PATTERNS:
        text = rx.sub("[REDACTED-KEY]", text)
    return text


def _redact_obj(obj, names):
    if isinstance(obj, str):
        return redact(obj, names)
    if isinstance(obj, list):
        return [_redact_obj(x, names) for x in obj]
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            key = base = redact(k, names) if isinstance(k, str) else k
            n = 1
            while key in out:                   # two keys can redact to the same text: keep both
                n += 1
                key = f"{base} ({n})"
            out[key] = _redact_obj(v, names)
        return out
    return obj


class Trace:
    """Writes one run's trace. Each run has its own Trace, so parallel runs
    never share a file; a lock guards the file within a run."""

    def __init__(self, run_dir, *, run_id, agent, parent_run_id=None, names=()):
        self.run_dir = run_dir
        self.run_id = run_id
        self.agent = agent
        self.parent_run_id = parent_run_id
        self.names = [n for n in names if n]
        self.lock = threading.Lock()
        for sub in ("responses", "results"):
            (run_dir / sub).mkdir(parents=True, exist_ok=True)
        self.path = run_dir / "trace.jsonl"

    def _write_json(self, path, obj):
        path.write_text(json.dumps(obj, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    def write_run(self, info):
        self._write_json(self.run_dir / "run.json", _redact_obj(info, self.names))

    def event(self, event, **fields):
        line = {"ts": utc_now(), "run_id": self.run_id, "parent_run_id": self.parent_run_id,
                "agent": self.agent, "event": event}
        line.update(fields)
        line = _redact_obj(line, self.names)
        with self.lock, self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(line, ensure_ascii=False) + "\n")

    def save_response(self, step, request_hash, raw):
        """Full model response for replay. Not redacted: replay must send back
        thinking blocks exactly as received. The model sees aggregates only
        (the outbound check blocks staff IDs and listed names), so these hold
        model-written text about aggregates, not staff data."""
        record = {"agent": self.agent, "step": step, "request_hash": request_hash, "response": raw}
        self._write_json(self.run_dir / "responses" / f"{self.agent}__{step:03d}.json", record)

    def save_result(self, step, call_id, name, result):
        """Store a tool result in full beside the trace; return (ref, hash, summary)."""
        text = canonical(result)
        result_hash = sha(text)
        # The call ID is model-written: only safe characters reach the file name.
        stem = f"{step:03d}_" + re.sub(r"[^A-Za-z0-9_\-]", "_", redact(str(call_id), self.names))[:80]
        ref, n = f"results/{stem}.json", 1
        while (self.run_dir / ref).exists():    # a repeated ID must not overwrite a result
            n += 1
            ref = f"results/{stem}_{n}.json"
        self._write_json(self.run_dir / ref, _redact_obj({"tool": name, "result": result}, self.names))
        summary = redact(text, self.names)
        if len(summary) > SUMMARY_LEN:
            summary = summary[:SUMMARY_LEN] + "..."
        return ref, result_hash, summary

    def write_final(self, text, *, replay=False):
        stamp = "REPLAY - re-run from saved model responses, not a live run.\n\n" if replay else ""
        (self.run_dir / "final.txt").write_text(stamp + redact(text, self.names) + "\n",
                                                encoding="utf-8")

    def write_summary(self, summary):
        self._write_json(self.run_dir / "summary.json", _redact_obj(summary, self.names))


def read_events(run_dir):
    path = run_dir / "trace.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def trace_fingerprint(run_dir):
    path = run_dir / "trace.jsonl"
    return sha(path.read_text(encoding="utf-8"), 12) if path.exists() else "purged"


def log_reference(run_dir):
    """The text a version 2 Decision Log row puts in its evidence column:
    references only, no personal data (design spec 7.2)."""
    return f"run:{run_dir.name} trace:{trace_fingerprint(run_dir)}"


def scan_for_secrets(root, literals=()):
    """Search every file under root for key-like patterns and for any literal
    given (for example the real key, passed in by a test). Returns hits as
    (relative path, what matched). Folders named "sealed" are never entered:
    nothing but the sealed checks may read them."""
    hits, paths = [], []
    for base, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d.lower() != "sealed"]     # pruned before it is listed
        paths += [Path(base) / f for f in files]
    for path in sorted(paths):
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for rx in KEY_PATTERNS:
            if rx.search(text):
                hits.append((str(path.relative_to(root)), rx.pattern))
        for lit in literals:
            if lit and lit in text:
                hits.append((str(path.relative_to(root)), "literal"))
    return hits


def purge(runs_dir, days, *, now=None, dry_run=True):
    """List, or delete, trace content older than `days`. Keeps only
    summary.json (counts and references) and marks the summary as purged. Returns the run folders affected."""
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=days)
    affected = []
    if not runs_dir.exists():
        return affected
    for run_dir in sorted(p for p in runs_dir.iterdir() if p.is_dir()):
        summary_path = run_dir / "summary.json"
        if not summary_path.exists():
            continue
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
        if summary.get("purged"):
            continue
        started = datetime.strptime(summary["started_at"], "%Y-%m-%dT%H:%M:%S.%fZ").replace(
            tzinfo=timezone.utc)
        if started >= cutoff:
            continue
        affected.append(run_dir.name)
        if dry_run:
            continue
        for name in ("trace.jsonl", "final.txt", "run.json"):
            if (run_dir / name).exists():
                (run_dir / name).unlink()
        for sub in ("responses", "results", "replays"):
            if (run_dir / sub).exists():
                shutil.rmtree(run_dir / sub)
        summary["purged"] = True
        summary["purged_at"] = utc_now()
        summary_path.write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    return affected
