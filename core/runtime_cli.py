"""
Commands for the version 2 runtime (T33), called from tower.py.

  python tower.py run demo ["QUESTION"]   run the two-tool demo agent live
  python tower.py run ping                one small live call to check the key works
  python tower.py replay RUN-...          re-run a saved run with no key and no network,
                                          and compare it with the original
  python tower.py trace show RUN-...      the trace as a readable table
  python tower.py trace list              every run, newest last
  python tower.py trace purge [--confirm] list (or, with --confirm, delete) trace content
                                          older than trace_retention_days
  python tower.py cost RUN-...            tokens, seconds and model calls; money only from
                                          a price the programme lead has confirmed

Standard-library Python only.
"""

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from core import runtime, trace as trace_mod
from core.model_client import LiveClient, ReplayClient
from core.runtime import PROJECT_DIR, RuntimeConfigError

DEFAULT_QUESTION = ("Which functions are below the adoption target, and is anything waiting "
                    "for a decision?")


def runs_dir(project_dir):
    return Path(project_dir) / "runs"


def _registry(project_dir):
    from tools.demo import build_registry
    return build_registry(project_dir)


def run_live(agent_name, task, *, project_dir=PROJECT_DIR, client=None, run_id=None):
    config = runtime.load_config_v2(project_dir)
    agent = runtime.load_agent(agent_name, config, project_dir)
    names = runtime.blocked_names(project_dir)
    client = client or LiveClient(config["client"], blocked_names=names)
    return runtime.run_agent(agent, task, client, _registry(project_dir),
                             runs_dir=runs_dir(project_dir), model=config["model"], run_id=run_id,
                             names=names, config_version=config.get("version", ""))


def _original(run_id, project_dir):
    run_dir = runs_dir(project_dir) / run_id
    if not (run_dir / "summary.json").exists():
        raise RuntimeConfigError(f"No run called {run_id} in runs/.")
    summary = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
    if summary.get("purged"):
        raise RuntimeConfigError(f"{run_id} was purged on {summary.get('purged_at')}; "
                                 "it can no longer be replayed.")
    info = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    return run_dir, summary, info


def _recorded(run_dir):
    """Rebuild the comparable view of the original run from its trace."""
    events = trace_mod.read_events(run_dir)
    calls = []
    for e in events:
        if e["event"] in ("tool_call", "tool_refused"):
            outcome = ("refused" if e["event"] == "tool_refused"
                       else "error" if e.get("error_type") else "ok")
            calls.append([e["tool"], e.get("args_hash") or "",
                          e.get("result_hash") or "", outcome])
    return calls


def replay(run_id, *, project_dir=PROJECT_DIR):
    """Re-run a saved run with the ReplayClient. Tools run live against the
    same data and their results are compared with the recorded fingerprints.
    Returns (equal, differences, replay result)."""
    run_dir, summary, info = _original(run_id, project_dir)
    config = runtime.load_config_v2(project_dir)
    agent = runtime.load_agent(info["agent"], config, project_dir)
    # The original limits apply, so a replay follows the same path.
    lim = info["limits"]
    agent.max_steps, agent.max_tokens = lim["max_steps"], lim["max_tokens"]
    agent.max_seconds, agent.max_output_tokens = lim["max_seconds"], lim["max_output_tokens"]
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
    replay_dir = run_dir / "replays" / stamp
    client = ReplayClient(run_dir / "responses")
    res = runtime.run_agent(agent, info["task"], client, _registry(project_dir),
                            runs_dir=runs_dir(project_dir), model=info["model"],
                            run_id=run_id + "-REPLAY-" + stamp, parent_run_id=run_id,
                            names=runtime.blocked_names(project_dir),
                            config_version=info.get("config_version", ""), replay=True,
                            run_dir=replay_dir)
    final_path = run_dir / "final.txt"
    original_final = final_path.read_text(encoding="utf-8").strip() if final_path.exists() else ""
    original = {"status": summary["status"], "final_text": original_final,
                "steps": summary["steps"], "tool_calls": _recorded(run_dir),
                "tokens_in": summary["tokens_in"], "tokens_out": summary["tokens_out"],
                "stop_reason": summary["stop_reason"]}
    now = res.comparable()
    # final.txt is redacted on writing; compare like with like.
    now["final_text"] = trace_mod.redact(now["final_text"], runtime.blocked_names(project_dir))
    diffs = [k for k in original if original[k] != now[k]]
    return not diffs, diffs, res


def show(run_id, project_dir=PROJECT_DIR):
    run_dir = runs_dir(project_dir) / run_id
    events = trace_mod.read_events(run_dir)
    if not events:
        print(f"No trace for {run_id} (it may have been purged).")
        return 1
    print(f"{'step':>4}  {'event':<12} {'tool / model':<22} {'tokens in/out':>14} {'secs':>7}  detail")
    for e in events:
        what = e.get("tool") or e.get("model") or ""
        toks = (f"{e['tokens_in']}/{e['tokens_out']}" if "tokens_in" in e else "")
        secs = f"{e['seconds']:.2f}" if isinstance(e.get("seconds"), (int, float)) else ""
        detail = (e.get("stop_reason") or e.get("error_type") or "")
        if e["event"] in ("tool_call", "tool_refused"):
            detail = json.dumps(e.get("arguments") or {}) + "  " + (e.get("result_summary") or "")[:70]
        if e["event"] == "model_call" and e.get("tools_requested"):
            detail += "  asks for: " + ", ".join(e["tools_requested"])
        print(f"{e.get('step', ''):>4}  {e['event']:<12} {what:<22} {toks:>14} {secs:>7}  {detail}")
    summary = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
    print(f"\n{summary['status'].upper()}  steps {summary['steps']}, tool calls {summary['tool_calls']}, "
          f"tokens {summary['tokens_total']:,}, {summary['seconds']}s, model {summary['model']}")
    return 0


def cost(run_id, project_dir=PROJECT_DIR):
    run_dir = runs_dir(project_dir) / run_id
    path = run_dir / "summary.json"
    if not path.exists():
        print(f"No run called {run_id}.")
        return 1
    s = json.loads(path.read_text(encoding="utf-8"))
    print(f"{run_id}  ({s['mode']}, {s['status']})")
    print(f"  model calls   {s['model_calls']}")
    print(f"  input tokens  {s['tokens_in']:,}  (uncached + cache-written + cache-read)")
    print(f"  output tokens {s['tokens_out']:,}  (includes thinking)")
    print(f"  seconds       {s['seconds']}")
    price = runtime.load_config_v2(project_dir).get("price_per_million_tokens") or {}
    if all(price.get(k) not in (None, "") for k in ("currency", "input", "output", "confirmed_by")):
        money = s["tokens_in"] / 1e6 * float(price["input"]) + s["tokens_out"] / 1e6 * float(price["output"])
        print(f"  cost          {price['currency']} {money:.4f}  ({s['tokens_in']:,} x "
              f"{price['input']} + {s['tokens_out']:,} x {price['output']} per million; price "
              f"confirmed by {price['confirmed_by']} on {price.get('confirmed_on')})")
        print("                 Treats every input token at the base rate, so it overstates cache reads.")
    else:
        print("  cost          not shown: no confirmed price in data/config_v2.json")
    return 0


def list_runs(project_dir=PROJECT_DIR):
    base = runs_dir(project_dir)
    rows = []
    for p in sorted(base.glob("RUN-*/summary.json")) if base.exists() else []:
        s = json.loads(p.read_text(encoding="utf-8"))
        rows.append((s["started_at"], s["run_id"], s["agent"], s["status"], s.get("tokens_total", 0)))
    for r in sorted(rows):
        print(f"{r[0][:19]}  {r[1]}  {r[2]:<8} {r[3]:<15} {r[4]:>8,} tokens")
    if not rows:
        print("No runs yet.")
    return 0


def main(args, project_dir=PROJECT_DIR):
    try:
        sys.stdout.reconfigure(errors="replace")   # never crash on a character PowerShell cannot show
    except AttributeError:
        pass
    try:
        if args[:1] == ["run"] and len(args) >= 2:
            task = " ".join(args[2:]) or (DEFAULT_QUESTION if args[1] == "demo" else "Ready?")
            res = run_live(args[1], task, project_dir=project_dir)
            print(f"{res.run_id}  {res.status.upper()}  ({res.stop_reason})")
            print(f"  steps {res.steps}, tool calls {len(res.tool_calls)}, tokens "
                  f"{res.tokens_in + res.tokens_out:,}, {res.seconds}s, model {res.model}")
            if res.error_type:
                print("  error: " + res.error_type)
                msg = [e for e in trace_mod.read_events(res.run_dir) if e["event"] == "error"]
                if msg:
                    print("  " + (msg[-1].get("result_summary") or ""))
            if res.final_text:
                print("\n" + res.final_text)
            print(f"\nTrace: runs/{res.run_id}/trace.jsonl   Show it: python tower.py trace show {res.run_id}")
            return 0 if res.status == "complete" else 1
        if args[:1] == ["replay"] and len(args) == 2:
            equal, diffs, res = replay(args[1], project_dir=project_dir)
            print(f"REPLAY of {args[1]}: {res.status.upper()}, steps {res.steps}, "
                  f"tool calls {len(res.tool_calls)}, no key and no network used")
            if equal:
                print("EQUAL: status, final answer, steps, tool calls and their results, and token "
                      "counts all match the original run.")
                return 0
            print("DIFFERENT: " + ", ".join(diffs))
            return 1
        if args[:2] == ["trace", "show"] and len(args) == 3:
            return show(args[2], project_dir)
        if args[:2] == ["trace", "list"]:
            return list_runs(project_dir)
        if args[:2] == ["trace", "purge"]:
            days = int(runtime.load_config_v2(project_dir).get("trace_retention_days", 90))
            confirm = "--confirm" in args
            hit = trace_mod.purge(runs_dir(project_dir), days, dry_run=not confirm)
            verb = "Purged" if confirm else "Would purge"
            print(f"{verb} {len(hit)} run(s) older than {days} days: " + (", ".join(hit) or "none"))
            if hit and not confirm:
                print("Nothing deleted. Add --confirm to delete their trace content (summaries are kept).")
            return 0
        if args[:1] == ["cost"] and len(args) == 2:
            return cost(args[1], project_dir)
    except RuntimeConfigError as e:
        print("STOPPED: " + str(e))
        return 1
    print(__doc__.split("Standard-library")[0])
    return 2
