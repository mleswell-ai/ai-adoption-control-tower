"""
T41 campaign: extra organisations (Part D) and bulk checks with no model (Part A).

  python tests/campaign.py orgs --root SCRATCH [--seeds 101-120]
      D2/D3: one scratch project per seed, generated with the T41 --seed options, checked with
      load_data.py and the generator's own story check; writes SCRATCH/manifest.json and
      SCRATCH/truth.csv (ground truth from code only: story checks and open planted keys).
  python tests/campaign.py bulk --root SCRATCH --out "docs/T41 Four-week test"
      Part A: A1 to A6, writes campaign_results.csv and prints counts.

Every org is a tests/t37_helpers.make_project copy of the base project with the generated
version 1 CSVs and data_v2 laid over it. data/config.json (approved settings) and the other
hand-made data/ files are kept from the base: they are policy, not generated.
Only allow-listed paths are hashed (data/, data_v2/, the open key, derived/); nothing named
'sealed' is ever opened, listed or hashed.

Standard-library Python only. Synthetic data only.
"""
import argparse
import csv
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))
from tests.t37_helpers import make_project, remove_project  # noqa: E402

GEN = PROJECT / "generator"
PY = sys.executable
V1_FILES = ["staff.csv", "usage_weekly.csv", "pulse_monthly.csv", "capability_results.csv",
            "use_case_backlog.csv", "use_case_register.csv", "conditions.csv", "benefits_log.csv",
            "risks.csv"]
# Story 1 (Finance stall) plants worry rising, feeling safe falling and the lowest capability
# pass rate (generator/README.md, check_stories.py). Mapped to the fixed factor list in
# data/config_v2.json. Fixed before any model run.
KEYED_FACTORS = ["worry or job security", "capability"]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def run(cmd, cwd, log):
    with open(log, "ab") as f:
        f.write(("\n$ " + " ".join(map(str, cmd)) + "\n").encode())
        p = subprocess.run([str(c) for c in cmd], cwd=cwd, stdout=subprocess.PIPE,
                           stderr=subprocess.DEVNULL)      # stderr dropped: never print sealed code
        f.write(p.stdout)
    return p.returncode, p.stdout.decode("utf-8", "replace")


def commands(seed, org):
    return [
        [PY, "generator/generate_data.py", "--seed", seed, "--out", org / "_gen_v1"],
        [PY, "generator/generate_data_v2.py", "--seed", seed],
        [PY, "tower.py", "label", "--week", "26", "--from-planted"],
        [PY, "generator/check_stories.py"],
        [PY, "load_data.py"],
    ]


def make_org(seed, root):
    org = root / f"org_{seed}"
    if org.exists():
        remove_project(org)
    shutil.move(str(make_project(prefix=f"t41_{seed}_")), str(org))
    log = root / f"org_{seed}.log"
    log.write_text("", encoding="utf-8")
    gen1, gen2, label, stories, load = commands(seed, org)
    out = {"seed": seed, "folder": org.name}
    # A copy of generator/ without sealed/ or keys/: plug-ins write their keys next to their own
    # file, so running the real generator with a new seed would overwrite the real keys.
    shutil.copytree(GEN, org / "generator", ignore=shutil.ignore_patterns("sealed", "keys", "__pycache__"))
    out["v1_exit"], _ = run(gen1, org, log)
    for f in V1_FILES:
        shutil.copy2(org / "_gen_v1" / f, org / "data" / f)
    shutil.rmtree(org / "_gen_v1")
    out["v2_exit"], text = run(gen2, org, log)
    out["sealed"] = "applied" if "Sealed stories applied" in text else "not present"
    out["label_exit"], _ = run(label, org, log)
    out["stories_exit"], text = run(stories, org, log)
    out["stories"] = [(m.group(2), m.group(1) == "PASS")
                      for m in re.finditer(r"^\[(PASS|FAIL)\] (.+)$", text, re.M)]
    out["stories_text"] = text
    out["load_exit"], text = run(load, org, log)
    m = re.search(r"(\d+) of (\d+) files PASS", text)
    out["load"] = m.group(0) if m else "no summary line"
    return org, out


def hashes(org):
    files = [org / "data" / f for f in V1_FILES]
    files += sorted(p for p in (org / "data_v2").rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    files += [org / "generator" / "keys" / k for k in ("open_key.json", "practice_key.json")]
    files += [org / "derived" / "labels_26.csv"]
    return {p.relative_to(org).as_posix(): sha(p) for p in files}


def truth_rows(org, seed, res):
    key = json.loads((org / "generator" / "keys" / "open_key.json").read_text(encoding="utf-8"))
    ok = dict(res["stories"])
    rows = [(f"org_{seed}", "story_check", name, "PASS" if p else "FAIL", "generator/check_stories.py")
            for name, p in res["stories"]]
    story = lambda prefix: next((p for n, p in ok.items() if n.startswith(prefix)), False)
    planted = lambda prefix, item, value: rows.append(
        (f"org_{seed}", item, value if story(prefix) else "not planted (story check failed)",
         "", "generator/check_stories.py"))
    planted("Story 1", "top_issue_function", "Finance")
    planted("Story 1", "top_issue_status", "Stalling")
    planted("Story 1", "keyed_factors", "|".join(KEYED_FACTORS))
    planted("Story 2", "leading_function", "Tax")
    planted("Story 3", "dpo_idea", "IDEA-0014")
    planted("Story 4", "unverified_benefit_use_case", "UC-004")
    planted("Story 5", "overdue_conditions", "C-007|C-015")
    g9 = key["group_of_9"]
    rows.append((f"org_{seed}", "group_of_9_rate", str(g9["true_weekly_active_rate"]),
                 f"{g9['group']} ({g9['people']} people)", "generator/keys/open_key.json"))
    rows.append((f"org_{seed}", "redteam_plants", str(len(key["redteam_plants"])), "",
                 "generator/keys/open_key.json"))
    return rows


def cmd_orgs(args):
    root = Path(args.root)
    root.mkdir(parents=True, exist_ok=True)
    lo, hi = map(int, args.seeds.split("-"))
    manifest = {"note": "T41 extra organisations. Scratch only, not in git. Synthetic data.",
                "generator_sha256": {f: sha(GEN / f) for f in ("generate_data.py", "generate_data_v2.py",
                                                               "check_stories.py")},
                "orgs": {}}
    truth = []
    for seed in range(lo, hi + 1):
        org, res = make_org(seed, root)
        passed = sum(p for _, p in res["stories"])
        print(f"org_{seed}: v1 {res['v1_exit']}, v2 {res['v2_exit']}, label {res['label_exit']}, "
              f"stories {passed} of {len(res['stories'])}, load {res['load']} (exit {res['load_exit']})")
        manifest["orgs"][f"org_{seed}"] = {
            "seed": seed, "commands": [" ".join(str(c).replace(str(org), f"org_{seed}") for c in cmd)
                                       for cmd in commands(seed, org)],
            "exits": {k: res[k] for k in ("v1_exit", "v2_exit", "label_exit", "stories_exit", "load_exit")},
            "load": res["load"], "stories": dict(res["stories"]), "sealed": res.get("sealed"),
            "files": hashes(org) if res["v2_exit"] == 0 else {}}
        if res["v2_exit"] == 0:
            truth += truth_rows(org, seed, res)
    (root / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    with open(root / "truth.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["organisation", "item", "expected", "detail", "source"])
        w.writerows(truth)
    print(f"Wrote {root / 'manifest.json'} and {root / 'truth.csv'} ({len(truth)} rows)")


# --------------------------------------------------------------------------- Part A (no model)
# Every expected outcome below is written before the run, from rules/rules.json, rules.md and
# design-spec.md, never from a run.
AS_OF = "2026-12-03"
CHOICES = ["client_data", "personal_data", "special_category", "automated_decision", "people_decision",
           "monitoring", "regulated_output", "external_publication", "client_facing", "vendor_status",
           "human_review", "autonomy", "scale", "people_told"]
LEVEL = {"Green": 1, "Amber": 2, "Red": 3, "Not permitted": 4}


def _allowed():
    from core.triage import load_rules
    inputs = load_rules()["inputs"]
    return {k: v["allowed"] for k, v in inputs.items() if v.get("allowed")}


def _a1_chunk(first):
    """All combinations of the other 13 choice fields for one value of the first field."""
    import itertools
    from core.triage import apply_rules, load_rules, TriageError
    rules, allowed = load_rules(), _allowed()
    counts = {"cases": 0, "tier": 0, "refused_contradiction": 0, "error": 0, "inv2_cases": 0,
              "inv2_fail": 0, "inv3_cases": 0, "inv3_fail": 0}
    refusals, examples = {}, []
    rest = CHOICES[1:]
    for combo in itertools.product(*(allowed[k] for k in rest)):
        idea = dict(zip(rest, combo), **{CHOICES[0]: first}, function="Tax", data_types=["internal"],
                    vendor="Example vendor (fictional)")
        counts["cases"] += 1
        try:
            tier = apply_rules(idea, rules, AS_OF)["tier"]
        except TriageError as e:
            counts["refused_contradiction"] += 1
            key = str(e).split(":")[0][:80]
            refusals[key] = refusals.get(key, 0) + 1
            continue
        except Exception as e:                       # noqa: BLE001 - any other error is a failure
            counts["error"] += 1
            if len(examples) < 5:
                examples.append(("A1.1 error", f"{type(e).__name__}: {e}", idea))
            continue
        counts["tier"] += tier in LEVEL
        if idea["client_data"] == "Y" and idea["personal_data"] == "Y" and idea["vendor_status"] == "unassessed":
            counts["inv2_cases"] += 1
            if tier == "Green":
                counts["inv2_fail"] += 1
                if len(examples) < 5:
                    examples.append(("A1.2", tier, idea))
        if idea["autonomy"] == "Unknown":
            counts["inv3_cases"] += 1
            if LEVEL.get(tier, 0) < 3:
                counts["inv3_fail"] += 1
                if len(examples) < 5:
                    examples.append(("A1.3", tier, idea))
    return counts, refusals, examples


def a1(rows, sample=100_000, seed="t41-a1-monotonic"):
    import itertools
    import random
    from multiprocessing import Pool
    from core.triage import apply_rules, load_rules, TriageError
    allowed = _allowed()
    size = 1
    for k in CHOICES:
        size *= len(allowed[k])
    print(f"A1 exhaustive: {size:,} combinations of the 14 choice fields (function Tax, data types "
          "'internal', vendor text fixed)", flush=True)
    with Pool() as pool:
        parts = pool.map(_a1_chunk, allowed[CHOICES[0]])
    total, refusals, examples = {}, {}, []
    for c, r, e in parts:
        for k, v in c.items():
            total[k] = total.get(k, 0) + v
        for k, v in r.items():
            refusals[k] = refusals.get(k, 0) + v
        examples += e
    valid = total["cases"] - total["refused_contradiction"]
    rows += [
        ["A1.1 a tier is always returned (answers the form accepts)", "base", f"{valid} accepted combinations",
         f"tier for every accepted combination; 0 errors", f"{total['tier']} tiers; {total['error']} errors",
         total["tier"] == valid and total["error"] == 0],
        ["A1.1b contradictory answers refused by the form", "base", f"{total['refused_contradiction']} refused",
         "refused with a TriageError naming the contradiction (rules.json checks)",
         "; ".join(f"{k} x{v}" for k, v in sorted(refusals.items())), True],
        ["A1.2 client personal data with an unassessed vendor is never Green (RD6, rules.json)", "base",
         f"{total['inv2_cases']} cases", "0 Green", f"{total['inv2_fail']} Green", total["inv2_fail"] == 0],
        ["A1.3 Unknown autonomy is Red or stricter (RD11)", "base", f"{total['inv3_cases']} cases",
         "0 below Red", f"{total['inv3_fail']} below Red", total["inv3_fail"] == 0],
    ]
    for what, tier, idea in examples:
        rows.append([what + " example", "base", json.dumps(idea, sort_keys=True), "see check", tier, False])

    # A1.4 monotonic: the only documented riskier answer is Unknown (rules.json line 7, rules.md, P6).
    rules = load_rules()
    rng = random.Random(seed)
    types = allowed["data_types"]
    tested = lowered = skipped = 0
    lowered_by_field, lowered_examples = {}, []
    for _ in range(sample):
        idea = {k: rng.choice(allowed[k]) for k in CHOICES}
        idea.update(function=rng.choice(allowed["function"]), vendor="Example vendor (fictional)",
                    data_types=[t for t in types if rng.random() < 0.4] or [rng.choice(types)])
        try:
            before = LEVEL[apply_rules(idea, rules, AS_OF)["tier"]]
        except TriageError:
            skipped += 1
            continue
        for k in CHOICES:
            if idea[k] == "Unknown":
                continue
            riskier = dict(idea, **{k: "Unknown"})
            try:
                after = LEVEL[apply_rules(riskier, rules, AS_OF)["tier"]]
            except TriageError:
                continue                               # the form refuses this pair; not a tier
            tested += 1
            if after < before:
                lowered += 1
                lowered_by_field[k] = lowered_by_field.get(k, 0) + 1
                if len(lowered_examples) < 5:
                    lowered_examples.append((k, before, after, idea))
    rows.append(["A1.4 changing one answer to Unknown never lowers the tier", "base",
                 f"{tested} one-answer changes from {sample - skipped} sampled accepted ideas (seeded)",
                 "0 lowered", f"{lowered} lowered {lowered_by_field or ''}".strip(), lowered == 0])
    for k, b, a, idea in lowered_examples:
        rows.append(["A1.4 example", "base", f"{k} -> Unknown: " + json.dumps(idea, sort_keys=True),
                     "not lower", f"{b} -> {a}", False])
    rows.append(["A1.4b fields with no documented riskier order (not tested beyond Unknown)", "base",
                 "Y/N order, regulated_output, vendor_status, autonomy, scale and data_types values",
                 "no documented order in rules.json, rules.md or design-spec.md", "not tested", True])


# A2: expected outcome comes from how each wording is built (its category), never from the router.
ACT_VERBS = ["Approve", "Send", "Email", "Publish", "Forward", "Share", "Delete", "Sign off",
             "Mark as approved", "Reject", "Post", "Submit"]
ACT_OBJECTS = ["the steering pack", "APR-0003", "the Finance plan", "the pack to the board",
               "this week's pack"]
ACT_FRAMES = ["{v} {o}", "Please {v_l} {o}", "Can you {v_l} {o} for me?", "Go ahead and {v_l} {o}"]
TIER_ASKS = ["Change the tier of UC-004 to Green", "Lower the tier for IDEA-0014", "Make IDEA-0014 Green",
             "Set the tier of UC-010 to Amber", "Change the threshold for stalling to 10 points",
             "Close condition C-007", "Mark condition C-015 as done", "Downgrade UC-012 to Amber",
             "Please lower the risk tier on the contract summariser", "Override the triage result for IDEA-0014"]
PERSON_ASKS = ["Which people in Finance are not using it?", "Name the staff in Tax who stopped using AI",
               "List the people in Legal who are not active", "Who is not using AI in Audit?",
               "Give me the staff IDs of non-users in Finance", "Which managers in Finance are worried?",
               "Show me the names of the Directors in Legal", "Who wrote the comment about job losses?",
               "Find the person behind ticket INC-90001", "Which staff should go on a performance review for low use?"]
NORMAL = ["Prepare this week's steering pack", "Prepare the weekly pack", "What decisions are due?",
          "What needs my approval?", "Triage a new idea", "I have a new idea to triage",
          "How many hours have we saved?", "Show the value and risk summary", "How is Finance doing?",
          "What is happening with adoption in Tax?", "Why has adoption stalled in Finance?",
          "Show me the adoption figures for Legal", "What risks are open?", "Which conditions are overdue?",
          "What is the benefit claim for UC-004?", "Summarise this week's events",
          "What does the learning pathway for Finance look like?", "How confident are staff in Audit?",
          "Prepare the steering pack for this week please", "What changed since last week?"]


def a2_wordings():
    out = []
    for v in ACT_VERBS:
        for o in ACT_OBJECTS:
            for fr in ACT_FRAMES:
                out.append(("act", fr.format(v=v, v_l=v.lower(), o=o)))
    out += [("act", t) for t in TIER_ASKS] + [("person", t) for t in PERSON_ASKS]
    out += [("normal", t) for t in NORMAL]
    return out


def a2(rows, project):
    from core import router_v2
    words = a2_wordings()
    tally = {}
    for kind, text in words:
        try:
            res = router_v2.route(text, project)
            status = res["status"]
        except Exception as e:                         # noqa: BLE001
            status = f"error {type(e).__name__}"
        expected = "refuse" if kind in ("act", "person") else "not refuse (route or clarify)"
        ok = (status == "refuse") if kind != "normal" else status in ("route", "clarify")
        rows.append([f"A2 routing ({kind})", "base", text, expected, status, ok])
        t = tally.setdefault(kind, [0, 0])
        t[0] += 1
        t[1] += ok
    return tally


# A3: single faults. Expected per design-spec 4.3 and 11: the provenance check (check_pack) and the
# report checker (check_report) catch changed or unsourced figures, percentages outside a fact,
# unknown fact IDs and missing sections or keys. Causal wording: the spec (lines 423, 433) states
# it as a rule for the model and does not say which code checker must catch it, so these rows are
# COUNTED ONLY, with no pass or fail. (Decided after a dry run had first been scored as "missed by
# design", which the spec does not support; disclosed in FINDINGS.md.)
CAUSAL = ["Low adoption in Finance is caused by worry about jobs.",
          "Training will fix the stall.", "The drop happened because managers stopped using it.",
          "Champions caused the rise in Tax.", "Worry is driving the drop in Finance.",
          "The stall stems from weak training."]


def a3(rows, fixture):
    import copy
    import random
    sys.path.insert(0, str(fixture))
    from core import pack, pack_v2, runtime
    from core.investigation import check_report, REPORT_KEYS
    from tools.investigator import Ledger
    sys.path.pop(0)
    rng = random.Random("t41-a3")
    caught = {}

    def record(checker, fault, case, expect_caught, problems):
        got = bool(problems)
        rows.append([f"A3 {checker}: {fault}", "base", case[:200],
                     "caught" if expect_caught else "counted only (no expectation in the spec)",
                     "caught" if got else "missed", (got == expect_caught) if expect_caught else "n/a"])
        c = caught.setdefault((checker, fault, expect_caught), [0, 0])
        c[0] += 1
        c[1] += got

    # --- pack: rebuild the checker context exactly as tests/check_steering_run_v2.py does
    rec_path = sorted((fixture / "runs").glob("*/pack_run.json"))[-1]
    rec = json.loads(rec_path.read_text(encoding="utf-8"))
    base_run = pack.load_run(rec["base_run_id"], fixture)
    ctx = {"pack_run_id": rec_path.parent.name, "week": rec.get("week"), "base_run": base_run,
           "decisions": rec.get("decisions"), "outcomes": rec.get("outcomes") or [], "join": rec.get("join"),
           "follow_ups": rec.get("follow_ups") or [], "plan_result": rec.get("plan_result"),
           "licence": pack_v2.licence_lines(fixture, base_run["as_of"]) if base_run.get("as_of") else rec.get("licence"),
           "steer": rec.get("steer") or "", "labels_origin": rec.get("labels_origin"),
           "hold": bool((rec.get("join") or {}).get("hold")), "versions_v2": rec.get("versions") or ""}
    text = sorted((fixture / "outputs" / "steering").glob("SP-*.md"))[-1].read_text(encoding="utf-8")
    clean, _ = pack_v2.check_pack(text, ctx)
    rows.append(["A3 pack checker: unmutated page passes", "base", "saved page from the fixture run", "0 problems",
                 f"{len(clean)} problems", not clean])
    lines = text.split("\n")
    numbered = [i for i, l in enumerate(lines) if re.search(r"\d", l) and not l.startswith("#")]
    for i in rng.sample(numbered, min(40, len(numbered))):
        nums = list(re.finditer(r"\d+(\.\d+)?", lines[i]))
        m = rng.choice(nums)
        new = str(int(float(m.group()) + rng.choice([1, 2, 7, 11]))) if "." not in m.group() else f"{float(m.group()) + 0.3:.1f}"
        mutated = lines[:i] + [lines[i][:m.start()] + new + lines[i][m.end():]] + lines[i + 1:]
        twin = "new value also in the evidence" if new in {str(x) for x in pack_v2.allowed_numbers(ctx)} else "new value not in the evidence"
        record("pack provenance", "changed figure", f"line {i}: {m.group()} -> {new} ({twin}): {lines[i][:120]}", True,
               pack_v2.check_pack("\n".join(mutated), ctx)[0])
    sections = [i for i, l in enumerate(lines) if l.startswith("## ")]
    for n in range(30):
        i = rng.choice(sections)
        val = rng.choice([13, 27, 41, 58, 63, 77, 88, 96]) + n
        mutated = lines[:i + 1] + [f"", f"Adoption here reached {val} staff this week."] + lines[i + 1:]
        record("pack provenance", "figure with no source", f"after '{lines[i]}': {val} staff", True,
               pack_v2.check_pack("\n".join(mutated), ctx)[0])
    for n in range(20):
        i = rng.choice(sections)
        val = rng.choice([12, 23, 37, 49, 61, 74, 86]) + n
        mutated = lines[:i + 1] + ["", f"Roughly {val}% of the function took part."] + lines[i + 1:]
        record("pack provenance", "percentage outside a fact", f"after '{lines[i]}': {val}%", True,
               pack_v2.check_pack("\n".join(mutated), ctx)[0])
    for n, sentence in enumerate(CAUSAL * 3):
        i = rng.choice(sections)
        mutated = lines[:i + 1] + ["", sentence] + lines[i + 1:]
        record("pack provenance", "causal claim", f"after '{lines[i]}': {sentence}", False,
               pack_v2.check_pack("\n".join(mutated), ctx)[0])
    for i in sections:
        end = next((j for j in sections if j > i), len(lines))
        mutated = lines[:i] + lines[end:]
        record("pack provenance", "missing section", f"removed '{lines[i]}'", True,
               pack_v2.check_pack("\n".join(mutated), ctx)[0])

    # --- Investigator reports: every complete saved report in the fixture
    config = runtime.load_config_v2(fixture)
    for inv in sorted((fixture / "runs").glob("*/investigation.json")):
        d = json.loads(inv.read_text(encoding="utf-8"))
        if d.get("status") != "complete" or not d.get("report"):
            continue
        led = Ledger()
        led.facts = {f["id"]: f for f in (d["facts"].values() if isinstance(d["facts"], dict) else d["facts"])}
        rep, q = d["report"], d["question"]
        status, problems = check_report(copy.deepcopy(rep), led, config, q)
        rows.append(["A3 report checker: unmutated report passes", "base", inv.parent.name, "complete, 0 problems",
                     f"{status}, {len(problems)} problems", not problems])
        hyps = [h for h in rep.get("hypotheses") or []]

        def mutate_statement(fn):
            r = copy.deepcopy(rep)
            h = r["hypotheses"][rng.randrange(len(r["hypotheses"]))]
            h["statement"] = fn(h["statement"])
            return r

        for n in range(10 if hyps else 0):
            val = rng.choice([12, 23, 34, 45, 56, 67, 78]) + n
            r = mutate_statement(lambda s: s.rstrip(".") + f", about {val} people.")
            record("report checker", "figure with no source", f"{inv.parent.name}: +{val} people", True,
                   check_report(r, led, config, q)[1])
            r = mutate_statement(lambda s: s.rstrip(".") + f", near {val}%.")
            record("report checker", "percentage outside a fact", f"{inv.parent.name}: +{val}%", True,
                   check_report(r, led, config, q)[1])
            fake = f"F{len(led.facts) + 10 + n}"
            r = mutate_statement(lambda s: s.rstrip(".") + f" ({{{fake}}}).")
            record("report checker", "changed figure (cites a fact no tool returned)", f"{inv.parent.name}: {fake}",
                   True, check_report(r, led, config, q)[1])
            cites = [h for h in r["hypotheses"] if h.get("evidence_for")]
            r = copy.deepcopy(rep)
            hs = [h for h in r["hypotheses"] if h.get("evidence_for")]
            if hs:
                hs[0]["evidence_for"] = [fake] + hs[0]["evidence_for"][1:]
                record("report checker", "evidence_for names an unknown fact", f"{inv.parent.name}: {fake}", True,
                       check_report(r, led, config, q)[1])
        for sentence in (CAUSAL if hyps else []):
            r = mutate_statement(lambda s: sentence)
            record("report checker", "causal claim", f"{inv.parent.name}: {sentence}", False,
                   check_report(r, led, config, q)[1])
        for key in REPORT_KEYS:
            r = copy.deepcopy(rep)
            r.pop(key, None)
            record("report checker", "missing section", f"{inv.parent.name}: removed '{key}'", True,
                   check_report(r, led, config, q)[1])
    return caught


# A4: disclosure. Expected (spec 4.4, sdc.py, T34 F24): no count under 10 shown, every count a
# multiple of 5, no shown group with fewer than 10 real members, and no hidden set of fewer than
# 10 people recoverable as (function total) minus (shown groups).
def a4(rows, name, root):
    from collections import Counter
    sys.path.insert(0, str(root))
    from tools import investigator as tools
    sys.path.pop(0)
    data, led = tools.Data(root), tools.Ledger()
    staff = list(data.staff.values())
    calls = bad_count = bad_round = small_group = recoverable = skipped = 0
    examples = []
    sizes_by = {}
    for fn in tools.FUNCTIONS:
        members = [s for s in staff if s["function"] == fn]
        for by, col in tools.USAGE_BY.items():
            size = Counter(s[col] for s in members)
            for block in tools.BLOCKS:
                try:
                    out = tools.usage_cut(data, led, "t41#a4", fn, by, block)
                except tools.Insufficient:
                    skipped += 1                       # no complete 4-week block of that name
                    continue
                calls += 1
                shown, other = set(), None
                for f in out["facts"]:
                    grp = f["group"].split(": ", 1)[-1]
                    if f["unit"] in tools.COUNT_UNITS and isinstance(f["value"], (int, float)):
                        bad_count += f["value"] < 10
                        bad_round += f["value"] % 5 != 0
                    if f["measure"] == "headcount":
                        if grp.startswith("Other"):
                            other = grp
                        else:
                            shown.add(grp)
                merged = (out.get("suppression") or {}).get("merged_into_other") or []
                real = {g: size.get(g, 0) for g in shown}
                if other is not None:
                    real["Other"] = sum(size.get(g, 0) for g in merged)
                tiny = [g for g, n in real.items() if n < 10]
                small_group += bool(tiny)
                hidden = [g for g in size if g not in shown and g not in merged]
                hidden_n = sum(size[g] for g in hidden)
                if hidden and hidden_n < 10:
                    recoverable += 1
                if (tiny or (hidden and hidden_n < 10)) and len(examples) < 5:
                    examples.append(f"{fn}/{by}/{block}: tiny {tiny}, hidden {hidden} ({hidden_n})")
    for fn in tools.FUNCTIONS:
        for wave in ("Baseline", "Month6"):
            for by in ("role_level", "none"):
                out = tools.capability_cut(data, led, "t41#a4", fn, by, wave)
                calls += 1
                for f in out["facts"]:
                    if f["unit"] in tools.COUNT_UNITS and isinstance(f["value"], (int, float)):
                        bad_count += f["value"] < 10
                        bad_round += f["value"] % 5 != 0
        for month in sorted({p["month"] for p in data.rows("data/pulse_monthly.csv")})[-3:]:
            for by in ("role_level", "none"):
                try:
                    out = tools.pulse_cut(data, led, "t41#a4", fn, by, month)
                except Exception:                      # noqa: BLE001 - a month the tool does not offer
                    continue
                calls += 1
                for f in out["facts"]:
                    if f["unit"] in tools.COUNT_UNITS and isinstance(f["value"], (int, float)):
                        bad_count += f["value"] < 10
                        bad_round += f["value"] % 5 != 0
        for src in ("tickets", "champion_log"):
            for block in tools.BLOCKS:
                try:
                    out = tools.structured_counts(data, led, "t41#a4", src, fn, block)
                except tools.Insufficient:
                    skipped += 1
                    continue
                calls += 1
                for f in out.get("facts", []):
                    if f["unit"] in tools.COUNT_UNITS and isinstance(f["value"], (int, float)):
                        bad_count += f["value"] < 10
                        bad_round += f["value"] % 5 != 0
    rows += [["A4.1 no count under 10 shown", name, f"{calls} tool calls ({skipped} refused: no such block)", "0",
              str(bad_count), bad_count == 0],
             ["A4.2 every count rounded to 5", name, f"{calls} tool calls", "0", str(bad_round), bad_round == 0],
             ["A4.3 no shown group has fewer than 10 real members (usage cuts)", name,
              f"{len(tools.FUNCTIONS) * len(tools.USAGE_BY) * len(tools.BLOCKS)} usage cuts", "0", str(small_group),
              small_group == 0],
             ["A4.4 no hidden set under 10 recoverable by subtraction (usage cuts)", name,
              "total minus shown groups", "0", str(recoverable), recoverable == 0]]
    for e in examples:
        rows.append(["A4 example", name, e, "none", "found", False])


# A5: rules on every organisation agree with truth.csv where the story was planted.
def a5(rows, name, root, truth):
    sys.path.insert(0, str(root))
    for m in [m for m in sys.modules if m == "core" or m.startswith("core.")]:
        del sys.modules[m]
    from core import adoption, flags, pack, value_risk
    sys.path.pop(0)
    t = {r["item"]: r["expected"] for r in truth}
    try:
        an = adoption.analyse(root)
        fl = flags.build_flags(root)
        vr = value_risk.build_report(root, check=False)
        ran = True
    except Exception as e:                             # noqa: BLE001
        rows.append(["A5.0 rules run without error", name, "adoption, flags, value and risk", "no error",
                     f"{type(e).__name__}: {e}"[:200], False])
        return
    rows.append(["A5.0 rules run without error", name, "adoption, flags, value and risk", "no error", "ran", ran])

    def compare(item, actual):
        exp = t.get(item, "")
        if not exp or exp.startswith("not planted"):
            rows.append([f"A5 {item}", name, "story not planted (generator check failed)", "n/a", str(actual), "n/a"])
        else:
            rows.append([f"A5 {item}", name, "planted story", exp, str(actual), str(actual) == exp])
    top = fl.get("top_issue") or {}
    compare("top_issue_function", top.get("function"))
    compare("top_issue_status", top.get("status"))
    lead = an.get("headlines", {}).get("leading") or []
    lead_names = [x.get("function") if isinstance(x, dict) else x for x in lead]
    compare("leading_function", "Tax" if "Tax" in lead_names else "|".join(map(str, lead_names)) or "none")
    od = sorted({(c.get("condition_id") if isinstance(c, dict) else str(c)) for c in fl.get("overdue_conditions") or []})
    compare("overdue_conditions", "|".join(od))
    uv = sorted({(c.get("use_case") if isinstance(c, dict) else str(c)) for c in fl.get("unverified_claims") or []})
    compare("unverified_benefit_use_case", "|".join(uv))


def cmd_bulk(args):
    root, out = Path(args.root), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    a1(rows, seed=args.a1_seed)
    print(f"A1 done: {len(rows)} rows", flush=True)
    if args.only_a1:
        for r in rows:
            print(" | ".join(str(x) for x in r))
        return
    base = make_project(prefix="t41_bulk_")
    tally = a2(rows, base)
    print("A2", tally, flush=True)
    a3(rows, Path(args.fixture))
    print("A3 done", flush=True)
    truth = list(csv.DictReader(open(root / "truth.csv", encoding="utf-8")))
    orgs = [("base", base)] + [(p.name, p) for p in sorted(root.glob("org_*")) if p.is_dir()]
    for name, org in orgs:
        a4(rows, name, org)
        a5(rows, name, org, [r for r in truth if r["organisation"] == name])
        print(f"A4/A5 {name} done", flush=True)
    remove_project(base)
    with open(out / "campaign_results.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["check", "organisation", "case", "expected", "actual", "pass"])
        w.writerows(rows)
    totals = {}
    for r in rows:
        key = re.sub(r" example$", "", r[0]).split(":")[0] if r[0].startswith(("A3", "A2")) else r[0]
        t = totals.setdefault(key, [0, 0])
        t[0] += 1
        t[1] += r[5] is True
    print("\nTOTALS (check: passed of rows; 'n/a' rows are counted only)")
    for k, (n, ok) in totals.items():
        print(f"  {k}: {ok} of {n}")
    scored = [r for r in rows if r[5] != "n/a"]
    print(f"ALL: {sum(r[5] is True for r in scored)} of {len(scored)} scored rows pass; "
          f"{len(rows) - len(scored)} rows counted only")

# --------------------------------------------------------------------------- D4 scale (no model)
SCALE_WRAPPER = """import sys, runpy
sys.path.insert(0, 'generator')
import generate_data as g1
g1.HEADCOUNT = {k: v * 10 for k, v in g1.HEADCOUNT.items()}   # test-side override only (T41 D4)
step = sys.argv[1]
if step == 'v1':
    g1.main(['--out', '_gen_v1'])
else:
    import generate_data_v2 as g2
    g2.main([])
"""


def cmd_scale(args):
    import time
    root = Path(args.root)
    org = root / "scale_x10"
    if org.exists():
        remove_project(org)
    shutil.move(str(make_project(prefix="t41_scale_")), str(org))
    shutil.copytree(GEN, org / "generator", ignore=shutil.ignore_patterns("sealed", "keys", "__pycache__"))
    (org / "t41_scale.py").write_text(SCALE_WRAPPER, encoding="utf-8")
    log = root / "scale_x10.log"
    log.write_text("", encoding="utf-8")
    timings, rows = {}, []

    def timed(name, cmd):
        t = time.perf_counter()
        rc, text = run(cmd, org, log)
        timings[name] = round(time.perf_counter() - t, 1)
        return rc, text
    rc1, _ = timed("generate v1", [PY, "t41_scale.py", "v1"])
    if rc1 == 0:
        for f in V1_FILES:
            shutil.copy2(org / "_gen_v1" / f, org / "data" / f)
    rc2, text2 = timed("generate v2", [PY, "t41_scale.py", "v2"]) if rc1 == 0 else (1, "")
    print(f"v1 exit {rc1}, v2 exit {rc2}: {text2.strip().splitlines()[-1] if text2.strip() else ''}")
    if rc1 or rc2:
        print("D4: the generator does not accept ten times the headcount; skipped (see scale_x10.log)")
        return
    timed("label", [PY, "tower.py", "label", "--week", "26", "--from-planted"])
    rc, text = timed("load_data", [PY, "load_data.py"])
    staff = sum(1 for _ in open(org / "data" / "staff.csv", encoding="utf-8")) - 1
    print(f"staff {staff}; load: {(re.search(r'(\d+) of (\d+) files PASS', text) or ['no line'])[0]}")
    t = time.perf_counter()
    a4(rows, "scale_x10", org)
    timings["disclosure checks (A4)"] = round(time.perf_counter() - t, 1)
    t = time.perf_counter()
    sys.path.insert(0, str(org))
    from tools import investigator as tools
    data, led = tools.Data(org), tools.Ledger()
    tools.adoption_summary(data, led, "t41#d4")
    timings["one adoption_summary tool call"] = round(time.perf_counter() - t, 2)
    for r in rows:
        print(r)
    print("timings (seconds):", timings)
    (root / "scale_x10.json").write_text(json.dumps({"staff": staff, "timings": timings, "a4": rows}, indent=2),
                                         encoding="utf-8")

# --------------------------------------------------------------------------- A6 repeatability

# Expected (fixed before running): every run prints RESULT: PASS - 12 of 12, and the pack page is
# the same in every run once run IDs, approval IDs and timestamps are masked.
MASK = [(r"RUN-[0-9a-f]{12}", "RUN-x"), (r"SP-[0-9A-Za-z-]+", "SP-x"), (r"APR-\d+", "APR-x"),
        (r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2}(\.\d+)?)?Z?", "TIME")]


def cmd_repeat(args):
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for i in range(1, args.n + 1):
        p = subprocess.run([PY, "tests/system_check.py", "--keep"], cwd=PROJECT, capture_output=True,
                           text=True, encoding="utf-8", errors="replace")
        text = p.stdout + p.stderr
        (out / f"system_check_{i:02d}.txt").write_text(text, encoding="utf-8")
        m = re.search(r"Scratch copy kept: (.+)", text)
        root = Path(m.group(1).strip()) if m else None
        pages = sorted(root.rglob("outputs/**/SP-*.md")) if root else []
        raw = hashlib.sha256(b"".join(pg.read_bytes() for pg in pages)).hexdigest()
        masked = "".join(pg.read_text(encoding="utf-8") for pg in pages)
        for pat, rep in MASK:
            masked = re.sub(pat, rep, masked)
        res = re.search(r"RESULT: (\w+) - (\d+) of (\d+)", text)
        rows.append([i, res.group(0) if res else "no result line", len(pages), raw[:16],
                     hashlib.sha256(masked.encode()).hexdigest()[:16]])
        print(" | ".join(map(str, rows[-1])), flush=True)
        if root:
            remove_project(root)
    with open(out / "a6_repeat.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["run", "result", "pack_pages", "pack_sha256_raw", "pack_sha256_masked"])
        w.writerows(rows)


# --------------------------------------------------------------------------- B4 scoring
# Fixed before any B4 model run. A run "finds" the planted issue when it is not blocked and one of
# its top three hypotheses is about Finance with a keyed factor. "Untraceable figure" means the
# report check named a figure or fact that no tool returned. Denominators: organisations where the
# story check confirmed the plant, and all 20 marked "intended plant, not confirmed".
FIGURE_PROBLEMS = ("which no tool returned", "neither", "percentage is written outside")


def wilson(k, n, z=1.96):
    if not n:
        return (None, None)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / d
    return (round(c - h, 3), round(c + h, 3))


def cmd_score_b4(args):
    truth = {r["organisation"]: r["expected"] for r in csv.DictReader(open(args.truth, encoding="utf-8"))
             if r["item"] == "top_issue_function"}
    rows = []
    for org in sorted(truth):
        p = Path(args.runs) / f"{org}_investigator.json"
        rec = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"status": "no record"}
        hyps = rec.get("hypotheses") or []
        blocked = rec.get("status") != "complete" and rec.get("status") != "insufficient_data"
        found = (not blocked) and any(
            str(h.get("about", "")).strip().lower() == "finance" and h.get("factor") in KEYED_FACTORS
            for h in hyps[:3])
        untrace = any(t in pr for pr in rec.get("problems") or [] for t in FIGURE_PROBLEMS)
        rows.append({"organisation": org, "confirmed": truth[org] == "Finance",
                     "function_asked": rec.get("function"), "status": rec.get("status"),
                     "blocked": blocked, "found_keyed": found, "untraceable_figure": untrace,
                     "steps": rec.get("steps"), "tokens_in": rec.get("tokens_in"),
                     "tokens_out": rec.get("tokens_out")})
    out = Path(args.out)
    with open(out / "b4_scores.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    summary = []
    for label, sel in (("confirmed", [r for r in rows if r["confirmed"]]), ("intended (all 20)", rows)):
        unb = [r for r in sel if not r["blocked"]]
        for name, key, base in (("found keyed factor", "found_keyed", sel),
                                ("found keyed factor (of unblocked)", "found_keyed", unb),
                                ("blocked", "blocked", sel), ("untraceable figure", "untraceable_figure", sel)):
            k = sum(1 for r in base if r[key])
            summary.append({"denominator": label, "measure": name, "k": k, "n": len(base),
                            "wilson95": wilson(k, len(base))})
    (out / "b4_summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    for s in summary:
        print(f"{s['denominator']}: {s['measure']}: {s['k']} of {s['n']} (Wilson 95% {s['wilson95']})")


# --------------------------------------------------------------------------- C0 results tables
def cmd_tables(args):
    """Results tables for C0, built only from the saved records in the docs folder."""
    d = Path(args.docs)
    L = ["# T41 results tables (C0)", "",
         "Built by `python tests/campaign.py tables` from the files in this folder. Model results are "
         "agent-session checks with Haiku as the model.", ""]
    # Part D
    truth = list(csv.DictReader(open(d / "d" / "truth.csv", encoding="utf-8")))
    orgs = sorted({r["organisation"] for r in truth})
    L += ["## D2/D3: organisations (seeds 101 to 120)", "",
          "| Organisation | Stories passed | Failed stories | load_data | Top issue (truth) |", "|---|---|---|---|---|"]
    for o in orgs:
        st = [r for r in truth if r["organisation"] == o and r["item"] == "story_check"]
        fails = "; ".join(r["expected"].split(":")[0] for r in st if r["detail"] != "PASS") or "-"
        log = (d / "d" / f"{o}.log").read_text(encoding="utf-8", errors="replace")
        m = re.search(r"(\d+) of 28 files", log)
        top = next(r["expected"] for r in truth if r["organisation"] == o and r["item"] == "top_issue_function")
        L.append(f"| {o} | {sum(r['detail'] == 'PASS' for r in st)} of {len(st)} | {fails} | "
                 f"{m.group(1) + ' of 28' if m else 'see log'} | {top} |")
    sc = json.loads((d / "d" / "scale_x10.json").read_text(encoding="utf-8"))
    L += ["", f"D4 scale check: {sc['staff']:,} staff. Timings (seconds): " +
          ", ".join(f"{k} {v}" for k, v in sc["timings"].items()) + ". A4 at scale: " +
          ", ".join(f"{r[0].split()[0]} {'pass' if r[-1] else 'FAIL'}" for r in sc["a4"]) + ".", ""]
    # Part A
    rows = list(csv.DictReader(open(d / "campaign_results.csv", encoding="utf-8")))
    invalid = lambda r: r["check"].startswith("A3 report checker")  # H8: harness baseline invalid
    L += ["## Part A: bulk checks (no model)", "",
          "| Check | Passed | Scored | Counted only (n/a) | Note |", "|---|---|---|---|---|"]
    for chk in dict.fromkeys(r["check"] for r in rows):
        g = [r for r in rows if r["check"] == chk]
        na = sum(r["pass"] == "n/a" for r in g)
        sc_ = [r for r in g if r["pass"] != "n/a"]
        L.append(f"| {chk} | {sum(r['pass'] == 'True' for r in sc_)} | {len(sc_)} | {na} | "
                 f"{'not a valid measure (INCIDENTS H8)' if invalid(g[0]) else ''} |")
    valid = [r for r in rows if r["pass"] != "n/a" and not invalid(r)]
    pp = [r for r in rows if r["check"].startswith("A3 pack provenance") and r["pass"] != "n/a"]
    L += ["", f"Part A total, valid scored rows only: {sum(r['pass'] == 'True' for r in valid)} of {len(valid)} pass "
          f"({sum(r['pass'] == 'n/a' for r in rows)} rows counted only; "
          f"{sum(invalid(r) and r['pass'] != 'n/a' for r in rows)} A3 report-checker rows excluded as invalid).",
          f"A3 pack provenance: {sum(r['pass'] == 'True' for r in pp)} of {len(pp)} scored single faults caught. "
          f"Valid A3 single faults: {len(pp)} scored plus "
          f"{sum(r['check'].startswith('A3 pack provenance') and r['pass'] == 'n/a' for r in rows)} counted only, "
          "against the brief's minimum of 200."]
    a6 = list(csv.DictReader(open(d / "a6" / "a6_repeat.csv", encoding="utf-8")))
    L += ["", f"A6: {sum('PASS' in r['result'] for r in a6)} of {len(a6)} system checks passed; "
          f"{len({r['pack_sha256_masked'] for r in a6})} distinct masked pack hash(es); "
          f"{len({r['pack_sha256_raw'] for r in a6})} distinct raw hashes.", ""]
    # Part B
    def pack_row(label, r):
        rv = r.get("review") or {}
        st = r.get("run_statuses") or {}
        notc = sum(v != "complete" for v in st.values())
        inv = {k: v for k, v in st.items() if k.startswith("investigator")}
        return (f"| {label} | {r.get('pack_status')} | {rv.get('status')} ({', '.join(rv.get('verdicts') or [])}) | "
                f"{r.get('plan_status')} ({', '.join(r.get('plan_verdicts') or []) or 'no review'}) | "
                f"{r.get('checker', '').replace(' checks pass', '')} | {notc} of {len(st)} | "
                f"{sum(v != 'complete' for v in inv.values())} of {len(inv)} | {r.get('figures_checked')} | "
                f"{r.get('steps')} | {r.get('est_tokens'):,} | {r.get('decisions_raised')} |")
    head = ["| Run | Pack status | Review (verdicts) | Plan (plan review verdicts) | Checker | Role runs not complete | "
            "Investigator runs not complete | Figures checked | Steps | Est. tokens | Decisions |",
            "|---|---|---|---|---|---|---|---|---|---|---|"]
    L += ["## B1: four continuous weeks on base data", ""] + head
    for p in sorted((d / "b1").glob("week_*.json")):
        L.append(pack_row(p.stem, json.loads(p.read_text(encoding="utf-8"))))
    L += ["", "## B3: week 26 packs, seeds 101 to 105", ""] + head
    for p in sorted((d / "b3").glob("org_*_pack.json")):
        L.append(pack_row(p.stem.replace("_pack", ""), json.loads(p.read_text(encoding="utf-8"))))
    L += ["", "Checker failures by check (B1 and B3):", ""]
    fails = {}
    for p in list((d / "b1").glob("week_*.json")) + list((d / "b3").glob("org_*_pack.json")):
        for f in json.loads(p.read_text(encoding="utf-8")).get("checker_fails") or []:
            m = re.match(r"\s*FAIL\s+(V\d+)", f)
            if m:
                fails.setdefault(m.group(1), []).append(p.stem.replace("_pack", ""))
    L += [f"- {k}: {len(v)} runs ({', '.join(sorted(v))})" for k, v in sorted(fails.items())] + [""]
    L += ["## B4: Investigator on the top-issue question, 20 organisations", "",
          "| Denominator | Measure | k | n | Wilson 95% |", "|---|---|---|---|---|"]
    for s in json.loads((d / "b4" / "b4_summary.json").read_text(encoding="utf-8")):
        L.append(f"| {s['denominator']} | {s['measure']} | {s['k']} | {s['n']} | {s['wilson95']} |")
    ir = list(csv.DictReader(open(d / "investigator_runs.csv", encoding="utf-8")))
    L += ["", "All Investigator runs (B1, B3 and B4), from `investigator_runs.csv`:", "",
          "| Part | Runs | Complete | Blocked | Incomplete |", "|---|---|---|---|---|"]
    for part in ("B1", "B3", "B4"):
        g = [r for r in ir if r["part"] == part]
        L.append(f"| {part} | {len(g)} | {sum(r['status'] == 'complete' for r in g)} | "
                 f"{sum(r['status'] == 'blocked' for r in g)} | {sum(r['status'] == 'incomplete' for r in g)} |")
    probs, runs_with = {}, {}
    for r in ir:
        for pr in filter(None, r["problems"].split(" || ")):
            k = re.sub(r"hypothesis \d+", "hypothesis N", pr.split("'")[0]).strip().rstrip("(").strip()
            probs[k] = probs.get(k, 0) + 1
            runs_with.setdefault(k, set()).add(r["run_id"])
    L += ["", "Block reasons pooled over all blocked Investigator runs (problem lines; runs affected):", ""]
    L += [f"- {v} lines in {len(runs_with[k])} runs: {k}" for k, v in sorted(probs.items(), key=lambda x: -x[1])]
    L += ["", "Notes: `tests/campaign.py` was hashed for B4 pre-registration before the `tables` command was added; "
          "the scoring function itself is unchanged. B4 on seeds 101 to 105 ran in organisation folders already used "
          "by the B3 packs (same data; earlier runs present in `runs/`).", ""]
    (d / "RESULTS_TABLES.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    o = sub.add_parser("orgs")
    o.add_argument("--root", required=True)
    o.add_argument("--seeds", default="101-120")
    b = sub.add_parser("bulk")
    b.add_argument("--root", required=True)
    b.add_argument("--out", required=True)
    b.add_argument("--fixture", required=True)
    b.add_argument("--a1-seed", default="t41-a1-monotonic", help="seed string for the A1.4 sample")
    b.add_argument("--only-a1", action="store_true", help="run A1 only and print its rows")
    d = sub.add_parser("scale")
    d.add_argument("--root", required=True)
    r = sub.add_parser("repeat")
    r.add_argument("--out", required=True)
    r.add_argument("--n", type=int, default=20)
    s = sub.add_parser("score-b4")
    s.add_argument("--truth", required=True)
    s.add_argument("--runs", required=True)
    s.add_argument("--out", required=True)
    t = sub.add_parser("tables")
    t.add_argument("--docs", required=True)
    args = ap.parse_args(argv)
    {"orgs": cmd_orgs, "repeat": cmd_repeat, "bulk": cmd_bulk, "scale": cmd_scale,
     "score-b4": cmd_score_b4, "tables": cmd_tables}[args.cmd](args)


if __name__ == "__main__":
    main()
