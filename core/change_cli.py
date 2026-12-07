"""
Command-line front end for the Change and Enablement agent (T11).

    python tower.py pathway Finance           the learning pathway and the rule behind it
    python tower.py change Finance [--roles "Manager,Senior"] [--notes "..."] [--json]
                                              the evidence pack Claude drafts the plan from;
                                              saved as outputs/packs/PACK-....json
    python tower.py change check PLAN.md      check a drafted plan against its pack
    python tower.py change submit PLAN.md     check it, freeze it as outputs/plans/PLAN-nnnn.md
                                              and raise approval A3 (programme lead)

Standard-library Python only.
"""

import json
import re
import sys
from pathlib import Path

from core import change, pathway, plan_check
from core.adoption import AdoptionError
from core.store import StoreError


def _opt(args, name):
    if name in args:
        i = args.index(name)
        if i + 1 < len(args) and not args[i + 1].startswith("--"):
            return args[i + 1]
        raise change.ChangeError(f"{name} needs a value")
    return None


def print_pack(p):
    req = p["request"]
    print(f"CHANGE AND ENABLEMENT EVIDENCE PACK {p['pack_id']} - SYNTHETIC DATA")
    print(f"Audience: {req['audience']}. As of {p['as_of_date']}. Config version {p['config_version']}.")
    u = p["usage"]["function"]
    print(f"Usage: {u['status']}, weekly active {u['latest_rate_pct']}% (target "
          f"{p['usage']['adoption_target']}%), change {u['change_points']:+} points.")
    print("Signals (fixed rules; ADKAR as vocabulary only):")
    for s in p["signals"]:
        print(f"  {s['element']:<14}{s['status']}")
        for line in s["evidence"]:
            print(f"      {line}")
    print(f"Starting hypothesis: {p['starting_hypothesis'] or 'none - no element flagged'}")
    print(f"Pathway: {p['pathway']['recommended']} ({p['pathway']['rule']})")
    c = p["champions"]
    print(f"Champions: {c['count']} of {c['headcount']} ({c['coverage_pct']}%); suggested "
          f"{c['suggested_range'][0]} to {c['suggested_range'][1]}")
    print("Measures to watch:")
    for m in p["measures_to_watch"]:
        print(f"  {m['measure']}: now {m['now']}; first check {m['first_check']}")
    if req["notes"]:
        print(f"Notes (unverified context): {change.safe(req['notes'])}")
    if req["notes_flags"]:
        print("Flagged in the notes (monitoring only): " + ", ".join(req["notes_flags"]))
    a3, a4 = p["approvals"]["A3"], p["approvals"]["A4"]
    print(f"Approvals: A3 {a3['name']} ({a3['role']}), then A4 {a4['name']} ({a4['role']}).")
    if not p["plan_indicated"]:
        print("NO PLAN: " + p["no_plan_reason"])


def main(args):
    try:
        if args[:1] == ["pathway"] and len(args) == 2:
            r = pathway.pathway(args[1])
            print(json.dumps(r, indent=2, ensure_ascii=False))
            return 0
        if args[:2] == ["change", "check"] and len(args) == 3:
            text = Path(args[2]).read_text(encoding="utf-8")
            m = change.PACK_LINE.search(text)
            pack = change.load_pack(m.group(1) if m else None)
            req = pack["request"]
            fresh = change.build_pack(req["function"], req["role_levels"], req["notes"])
            problems = plan_check.check(text, pack)
            if fresh["pack_id"] != pack["pack_id"]:
                problems.insert(0, "the evidence pack does not match the current data and settings "
                                   "(data changed, or the pack was edited); run 'change' again")
            print("PASS" if not problems else "FAIL\n  - " + "\n  - ".join(problems))
            return 0 if not problems else 1
        if args[:2] == ["change", "submit"] and len(args) >= 3:
            out = change.submit_plan(args[2], request=_opt(args, "--request")
                                     or "Draft an intervention plan")
            print(f"Submitted {out['plan_id']} ({out['file'].as_posix()}), fingerprint "
                  f"{out['fingerprint'][:12]}.")
            print(f"Approval {out['approval_id']} (A3) sent to {out['approver']['name']}, "
                  f"{out['approver']['role']}. A4 to the function lead follows only if A3 is "
                  "approved. Nothing has been sent to staff.")
            return 0
        if args[:1] == ["change"] and len(args) >= 2 and not args[1].startswith("--"):
            roles = _opt(args, "--roles")
            roles = [r.strip() for r in re.split(r"[;,]", roles) if r.strip()] if roles else None
            p = change.build_pack(args[1], roles, _opt(args, "--notes") or "")
            path = change.save_pack(p)
            if "--json" in args:
                print(json.dumps(p, indent=2, ensure_ascii=False))
            else:
                print_pack(p)
            note = f"Saved {path.relative_to(change.PROJECT_DIR).as_posix()}"
            print(note, file=sys.stderr) if "--json" in args else print("\n" + note)
            return 0
    except BrokenPipeError:
        raise
    except (change.ChangeError, pathway.PathwayError, AdoptionError, StoreError, OSError) as e:
        print("STOPPED: " + str(e))
        return 1
    print(__doc__.split("Standard-library")[0])
    return 2
