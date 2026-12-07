"""
Fictional Services - planted story check (T06)

Reads the generated CSV files and prints the evidence for each planted story,
with PASS or FAIL. It also checks that no function goes above 90% weekly use.

Run from the project folder, after generate_data.py:
    python generator/check_stories.py

Standard-library Python only.
"""

import csv
import json
from collections import defaultdict
from datetime import date
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
results = []


def read(name):
    with open(DATA_DIR / name, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def check(label, passed, evidence):
    results.append(passed)
    print(f"[{'PASS' if passed else 'FAIL'}] {label}")
    for line in evidence:
        print(f"       {line}")
    print()


def avg(values):
    return sum(values) / len(values) if values else 0.0


staff = {s["staff_id"]: s for s in read("staff.csv")}
headcount = defaultdict(int)
champions = defaultdict(int)
for s in staff.values():
    headcount[s["function"]] += 1
    champions[s["function"]] += s["is_champion"] == "Y"

used = defaultdict(int)
for row in read("usage_weekly.csv"):
    if row["used_ai"] == "Y":
        used[(staff[row["staff_id"]]["function"], int(row["week_no"]))] += 1


def rate(function, weeks):
    """Average weekly active rate (%) for a function over a list of weeks."""
    return avg([100 * used[(function, w)] / headcount[function] for w in weeks])


functions = list(headcount)
config = json.load(open(DATA_DIR / "config.json", encoding="utf-8"))
as_of = date.fromisoformat(config["as_of_date"])
print(f"Fictional Services planted story check - data as of {as_of}\n")

# --- Basic shape -----------------------------------------------------------
usage_rows = read("usage_weekly.csv")
weeks = {int(r["week_no"]) for r in usage_rows}
n_ideas = len(read("use_case_backlog.csv"))
n_register = len(read("use_case_register.csv"))
peak = max(100 * used[(f, w)] / headcount[f] for f in functions for w in range(1, 27))
check("Basic shape: 1,500 staff, 8 functions, 26 weeks, 30 ideas, 12 register entries, no function above 90%",
      len(staff) == 1500 and len(functions) == 8 and len(usage_rows) == 39000
      and weeks == set(range(1, 27)) and n_ideas == 30 and n_register == 12 and peak <= 90,
      [f"Staff: {len(staff)}; functions: {len(functions)}; usage rows: {len(usage_rows)}; weeks: {len(weeks)}",
       f"Ideas: {n_ideas}; register entries: {n_register}; highest weekly rate: {peak:.1f}%"])

# --- Story 1: Finance stalls from week 14 and worry rises -------------------
before = rate("Finance", range(10, 14))       # weeks 10 to 13
early_stall = rate("Finance", range(14, 18))  # weeks 14 to 17
latest = rate("Finance", range(23, 27))       # weeks 23 to 26
others_latest = {f: rate(f, range(23, 27)) for f in functions if f != "Finance"}
pulse = read("pulse_monthly.csv")


def pulse_avg(function, month, field):
    return avg([int(p[field]) for p in pulse if p["function"] == function and p["month"] == month])


worry = [pulse_avg("Finance", m, "worry") for m in ("2026-08", "2026-09", "2026-10", "2026-11")]
firm_worry_nov = avg([int(p["worry"]) for p in pulse if p["month"] == "2026-11" and p["function"] != "Finance"])
safe_fin = pulse_avg("Finance", "2026-11", "feel_safe")
safe_firm = avg([int(p["feel_safe"]) for p in pulse if p["month"] == "2026-11" and p["function"] != "Finance"])
cap = defaultdict(list)
for r in read("capability_results.csv"):
    if r["wave"] == "Month6":
        cap[r["function"]].append(r["passed"] == "Y")
cap_rate = {f: 100 * avg(v) for f, v in cap.items()}
others_before = {f: rate(f, range(10, 14)) for f in functions if f != "Finance"}
max_other_drop = max(others_before[f] - others_latest[f] for f in others_before)
check("Story 1: Finance adoption stalls from week 14 and worry rises",
      early_stall <= before + 3 and latest < before - 5
      and latest < min(others_latest.values()) and max_other_drop < 5
      and worry[-1] > worry[0] + 0.5 and worry[-1] > firm_worry_nov + 0.5
      and safe_fin < safe_firm and min(cap_rate, key=cap_rate.get) == "Finance",
      [f"Finance weekly active rate: weeks 10-13 {before:.1f}%, weeks 14-17 {early_stall:.1f}%, weeks 23-26 {latest:.1f}%",
       f"Lowest other function, weeks 23-26: {min(others_latest.values()):.1f}%; "
       f"largest fall in any other function from weeks 10-13: {max_other_drop:.1f} points",
       f"Finance average worry (1-5): Aug {worry[0]:.2f}, Sep {worry[1]:.2f}, Oct {worry[2]:.2f}, Nov {worry[3]:.2f}",
       f"Rest of firm average worry, Nov: {firm_worry_nov:.2f}",
       f"Feel safe to speak up, Nov: Finance {safe_fin:.2f}, rest of firm {safe_firm:.2f}",
       f"Supporting evidence - month 6 capability pass rate: Finance {cap_rate['Finance']:.1f}%, "
       f"others {min(v for f, v in cap_rate.items() if f != 'Finance'):.1f}% to {max(cap_rate.values()):.1f}%"])

# --- Story 2: Tax has very active champions and leads adoption ---------------
latest_all = {f: rate(f, range(23, 27)) for f in functions}
leader = max(latest_all, key=latest_all.get)
coverage = {f: 100 * champions[f] / headcount[f] for f in functions}
champ_ids = {sid for sid, s in staff.items() if s["function"] == "Tax" and s["is_champion"] == "Y"}
tax_ids = {sid for sid, s in staff.items() if s["function"] == "Tax"}
champ_rate = 100 * avg([r["used_ai"] == "Y" for r in usage_rows
                        if r["staff_id"] in champ_ids and int(r["week_no"]) >= 23])
other_rate = 100 * avg([r["used_ai"] == "Y" for r in usage_rows
                        if r["staff_id"] in tax_ids - champ_ids and int(r["week_no"]) >= 23])
check("Story 2: Tax leads adoption and has the most active champions",
      leader == "Tax" and max(coverage, key=coverage.get) == "Tax" and champ_rate > other_rate + 5,
      [f"Highest weekly active rate, weeks 23-26: {leader} at {latest_all[leader]:.1f}% "
       f"(next: {sorted(latest_all.values())[-2]:.1f}%)",
       f"Champion coverage: Tax {coverage['Tax']:.1f}% of staff; other functions "
       f"{min(v for f, v in coverage.items() if f != 'Tax'):.1f}% to {max(v for f, v in coverage.items() if f != 'Tax'):.1f}%",
       f"Weekly active rate in Tax, weeks 23-26: champions {champ_rate:.1f}%, "
       f"other Tax staff {other_rate:.1f}%"])

# --- Story 3: a new idea uses client personal data --------------------------
backlog = read("use_case_backlog.csv")
register_ids = {r["idea_id"] for r in read("use_case_register.csv")}
new_ideas = [b for b in backlog if b["idea_id"] not in register_ids]
cpd = [b for b in new_ideas if b["client_data"] == "Y" and b["personal_data"] == "Y"]
check("Story 3: exactly one new, untriaged idea uses client personal data (should go to the DPO)",
      len(cpd) == 1 and cpd[0]["idea_id"] == "IDEA-0014",
      [f"{b['idea_id']}: {b['title']} ({b['function']}); client data {b['client_data']}, "
       f"personal data {b['personal_data']}, vendor '{b['vendor']}', submitted {b['submitted_date']}"
       for b in cpd])

# --- Story 4: contract summariser benefit has no baseline -------------------
benefits = read("benefits_log.csv")
unverified = [b for b in benefits if b["baseline_verified"] != "Y" or not b["baseline_id"]]
uc_unverified = {b["use_case_id"] for b in unverified}
register = {r["use_case_id"]: r for r in read("use_case_register.csv")}
claimed = sum(int(b["claimed_hours"]) for b in unverified)
uc004 = [b for b in benefits if b["use_case_id"] == "UC-004"]
check("Story 4: the contract summariser's benefit claim has no baseline",
      uc_unverified == {"UC-004"} and register["UC-004"]["title"] == "Contract summariser"
      and len(uc004) == len(unverified) and all(not b["baseline_id"] for b in uc004),
      [f"Unverified rows: {len(unverified)}, all for {', '.join(sorted(uc_unverified))} "
       f"({register['UC-004']['title']}); claimed hours in those rows: {claimed}",
       f"Every other benefit row has a baseline ID and baseline_verified = Y"])

# --- Story 5: two register conditions are overdue ---------------------------
overdue = [c for c in read("conditions.csv")
           if c["status"] != "Done" and date.fromisoformat(c["due_date"]) < as_of]
check("Story 5: exactly two register conditions are overdue (C-007 and C-015)",
      {c["condition_id"] for c in overdue} == {"C-007", "C-015"},
      [f"{c['condition_id']} ({c['use_case_id']}, {c['owner_role']}): '{c['condition']}', "
       f"due {c['due_date']}" for c in overdue])

# --- Calibration summary (compare with generator/README.md) ----------------
print("Calibration summary (firm-wide, compare with the published ranges in generator/README.md)")
plateau = 100 * sum(used[(f, w)] for f in functions if f != "Finance" for w in range(13, 27)) \
    / (sum(headcount[f] for f in functions if f != "Finance") * 14)
peak = max(100 * sum(used[(f, w)] for f in functions) / 1500 for w in range(1, 27))
days = [int(r["active_days"]) for r in usage_rows if r["used_ai"] == "Y" and int(r["week_no"]) >= 13]
daily = plateau * avg(days) / 5
nov = [p for p in pulse if p["month"] == "2026-11"]
jun = [p for p in pulse if p["month"] == "2026-06"]
agree = lambda rows, field: 100 * avg([int(p[field]) >= 4 for p in rows])
resp = [100 * sum(p["month"] == m for p in pulse) / 1500 for m in sorted({p["month"] for p in pulse})]
print(f"       Peak weekly active (all staff): {peak:.1f}% (published: 55-68%)")
print(f"       Settled weekly active, weeks 13-26, excluding Finance: {plateau:.1f}% (published: 40-55%)")
print(f"       Approximate daily active on working days: {daily:.1f}% (published: 20-30%)")
print(f"       Worried about AI and their job (score 4-5), June / November: "
      f"{agree(jun, 'worry'):.0f}% / {agree(nov, 'worry'):.0f}% (published: 26-51%)")
print(f"       Confident using AI (score 4-5), June / November: "
      f"{agree(jun, 'confidence'):.0f}% / {agree(nov, 'confidence'):.0f}% (published start: about 21%)")
print(f"       Survey response rate by month: {', '.join(f'{r:.0f}%' for r in resp)} (published: 32-53%)")
print()

passed = sum(results)
print(f"{passed} of {len(results)} checks passed.")
raise SystemExit(0 if passed == len(results) else 1)
