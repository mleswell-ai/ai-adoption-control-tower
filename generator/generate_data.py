"""
Fictional Services - synthetic data generator (T06)

Creates every CSV the AI Adoption Control Tower reads, for a fictional UK
professional services firm of 1,500 staff. All people, names and figures are
invented. The same seed always produces exactly the same files.

Run from the project folder:
    python generator/generate_data.py
    python generator/generate_data.py --seed 101 --out SCRATCH/data   (T41: extra organisations)

Standard-library Python only.
"""

import csv
import json
import math
import random
from datetime import date, timedelta
from pathlib import Path

SEED = 2026
PROJECT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_DIR / "data"

# ---------------------------------------------------------------------------
# Fixed settings
# ---------------------------------------------------------------------------

WEEKS = 26
FIRST_WEEK = date(2026, 6, 1)          # Monday of week 1
AS_OF_DATE = date(2026, 11, 29)        # Sunday at the end of week 26
MONTHS = ["2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11"]

HEADCOUNT = {
    "Audit": 360,
    "Tax": 240,
    "Advisory": 260,
    "Legal": 140,
    "Finance": 120,
    "People": 90,
    "Technology": 150,
    "Business Development and Marketing": 140,
}

ROLE_LEVELS = [("Associate", 0.40), ("Senior", 0.28), ("Manager", 0.18),
               ("Director", 0.09), ("Partner", 0.05)]
LOCATIONS = [("London", 0.40), ("Manchester", 0.18), ("Birmingham", 0.14),
             ("Leeds", 0.12), ("Bristol", 0.10), ("Edinburgh", 0.06)]

# ---------------------------------------------------------------------------
# Calibration to published evidence (full table in generator/README.md)
# Assumption: every member of staff holds a licence (a firm-wide rollout,
# as in the GDS cross-government experiment), so rates are per licence holder.
# ---------------------------------------------------------------------------

# Share of each function who are AI champions.
# JUDGEMENT CALL: no published ratio exists for AI champions. 3-4% follows
# the calibration review's 2-5% range; Tax is set higher (PLANTED STORY 2),
# within the 14-19% super-user share seen on two hospital units
# (Yuan, Bradley and Nembhard, 2015, BMC Med Inform Decis Mak 15:26; weak).
CHAMPION_SHARE = {
    "Audit": 0.03, "Tax": 0.10, "Advisory": 0.03, "Legal": 0.03,
    "Finance": 0.03, "People": 0.04, "Technology": 0.04,
    "Business Development and Marketing": 0.04,
}

# Extra weekly chance of using AI for a champion: +10 percentage points.
# Anchored on the median 10.8% improvement from local opinion leaders in the
# Cochrane review (Flodgren et al., 2019, CD000125; moderate certainty, but
# health care, so applied here by analogy). Dillon et al. (2025) found little
# spillover to co-workers' work patterns, and no study measured peer effects
# on uptake, so keeping the effect to champions is a JUDGEMENT CALL.
CHAMPION_BOOST = 0.10

# Adoption curve shape: a fast early peak (weeks 2-4) that settles to a lower
# plateau by about week 12. Published rollouts show this shape:
#  - DBT Microsoft 365 Copilot pilot (2025): weekly active users averaged 64%
#    over three months, peak week 68% (government; strong, volunteer-skewed).
#  - Dillon et al. (2025), RCT in 66 firms: weekly use peaked at 55% and
#    settled just under 40% after 12 weeks (strong; Microsoft-authored, US).
#  - GDS cross-government experiment (2025): monthly "adoption" 83% in
#    October 2024, then about 80% (looser definition, so not used directly).
# Plateau = settled weekly active share. The firm-wide average is about 50%,
# the middle of the 40-55% range these sources support.
# JUDGEMENT CALL: function differences. Technology and Business Development
# and Marketing are set high and Legal and Audit low, following occupation
# differences in Humlum and Vestergaard (2025) and DSIT's AI adoption survey
# 2026, which found cautious adoption in regulated sectors including finance
# and legal (a sector-level finding, applied here by analogy). Tax is highest
# for PLANTED STORY 2.
PLATEAU = {
    "Audit": 0.46,
    "Tax": 0.60,
    "Advisory": 0.50,
    "Legal": 0.44,
    "Finance": 0.46,      # then declines from week 14 (story 1)
    "People": 0.50,
    "Technology": 0.57,
    "Business Development and Marketing": 0.55,
}
PEAK_RATIO = 1.30         # early peak is about 30% above the plateau (DBT 68% peak vs Dillon ~40% plateau range)
PEAK_WEEK = 3
SETTLE_WEEKS = 4          # how quickly the early peak fades to the plateau
FINANCE_STALL_WEEK = 14
FINANCE_END_RATE = 0.30   # PLANTED STORY 1: Finance drifts down to about 30%

# Pulse survey response rate, falling across waves.
# Baruch and Holtom (2008), Human Relations: individual-level surveys average
# 52.7% (strong). Real trial benchmarks were lower: GDS about 36%, DBT diary
# 32% (government; strong); GDS about 36% (our estimate from 7,115 responses
# to 20,000 licences). So the first wave is 55%, falling to 38%.
RESPONSE_RATE = [0.55, 0.50, 0.46, 0.43, 0.40, 0.38]

# Active days for someone who used AI that week. With about 50% weekly use,
# an average of about 2.6 days gives roughly 25% daily use on working days,
# matching DBT (21% average, 30% on working days) and the Australian DTA
# trial ("1 in 3 used Copilot daily"; moderate).
EXTRA_DAY_CHANCE = 0.40

# Fictional people who own decisions (see config.json). Not real people.
APPROVERS = {
    "Audit lead": "Helen Marsh",
    "Tax lead": "Daniel Osei",
    "Advisory lead": "Ruth Calloway",
    "Legal lead": "Imran Haddad",
    "Finance lead": "Priya Shah",
    "People lead": "Gareth Lloyd",
    "Technology lead": "Mei Lin Chow",
    "Business Development and Marketing lead": "Tom Ashworth",
    "Data Protection Officer": "Alexis Brennan",
    "Programme sponsor": "Catherine Ashby",
    "Programme lead": "Programme Lead",
}


def lead_of(function):
    return f"{function} lead"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def weighted_choice(rng, options):
    """Pick one value from a list of (value, weight) pairs."""
    r = rng.random()
    total = 0.0
    for value, weight in options:
        total += weight
        if r < total:
            return value
    return options[-1][0]


def logistic(x):
    return 1.0 / (1.0 + math.exp(-x))


def logit(p):
    p = min(max(p, 0.001), 0.999)
    return math.log(p / (1.0 - p))


def settled_curve(plateau, week):
    """Early peak in weeks 2-4, fading to the plateau by about week 12."""
    peak = plateau * PEAK_RATIO
    if week < PEAK_WEEK:
        return peak * (0.75 + 0.125 * (week - 1))      # 75% of peak in week 1
    return plateau + (peak - plateau) * math.exp(-(week - PEAK_WEEK) / SETTLE_WEEKS)


def function_rate(function, week):
    """Expected share of a function using AI in a given week."""
    plateau = PLATEAU[function]
    rate = settled_curve(plateau, week)
    if function == "Finance" and week >= FINANCE_STALL_WEEK:
        # PLANTED STORY 1: Finance stops settling and drifts down from week 14.
        start = settled_curve(plateau, FINANCE_STALL_WEEK - 1)
        progress = (week - FINANCE_STALL_WEEK + 1) / (WEEKS - FINANCE_STALL_WEEK + 1)
        rate = start + (FINANCE_END_RATE - start) * progress
    return rate


def clamp_score(value):
    return max(1, min(5, int(round(value))))


def write_csv(name, header, rows):
    path = DATA_DIR / name
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)
    print(f"  wrote {name:<28} {len(rows):>6} rows")


# ---------------------------------------------------------------------------
# 1. Staff
# ---------------------------------------------------------------------------

def make_staff(rng):
    staff = []
    n = 1
    for function, count in HEADCOUNT.items():
        n_champions = round(count * CHAMPION_SHARE[function])
        champion_slots = set(rng.sample(range(count), n_champions))
        for i in range(count):
            staff.append({
                "staff_id": f"S{n:04d}",
                "function": function,
                "role_level": weighted_choice(rng, ROLE_LEVELS),
                "location": weighted_choice(rng, LOCATIONS),
                "is_champion": "Y" if i in champion_slots else "N",
                # Hidden trait used only by the generator, never written out.
                "_engagement": rng.gauss(0.0, 0.9),
            })
            n += 1
    return staff


# ---------------------------------------------------------------------------
# 2. Weekly usage
# ---------------------------------------------------------------------------

def make_usage(rng, staff):
    rows = []
    for person in staff:
        # In plain English: each person's chance of using AI in a week starts
        # from their function's curve for that week and is nudged up or down
        # by how keen they are personally. (The logit/logistic pair just keeps
        # the chance between 0% and 100% while nudging.) Blending back towards
        # the function's curve stops keen individuals pulling the average off
        # it. Champions then get a flat 10 percentage points on top.
        for week in range(1, WEEKS + 1):
            base = function_rate(person["function"], week)
            p = logistic(logit(base) + person["_engagement"])
            p = 0.55 * p + 0.45 * base
            if person["is_champion"] == "Y":
                p = min(0.97, p + CHAMPION_BOOST)
            used = rng.random() < p
            if used:
                days = 1 + sum(rng.random() < EXTRA_DAY_CHANCE for _ in range(4))
            else:
                days = 0
            rows.append([
                person["staff_id"], week,
                (FIRST_WEEK + timedelta(weeks=week - 1)).isoformat(),
                "Y" if used else "N", days,
            ])
    return rows


# ---------------------------------------------------------------------------
# 3. Monthly pulse survey (anonymous: function and role level only)
# ---------------------------------------------------------------------------

def pulse_means(function, month_index):
    """Average scores (1 to 5) for one function in one month (month_index 0 to 5).

    Scores are drawn around these means with a spread of 0.85 and rounded.
    A mean of about 3.2 puts roughly 35% at 4 or 5 ("agree"), so the means are
    set to hit published agreement rates:
     - worry: about 30-35% worried about AI and their job, within Acas 2025
       (26% name job losses as their biggest AI worry), TUC 2025 (51% of
       adults concerned) and ONS OPN June 2026 (47-49% of under-50s). The
       surveys ask different questions, so the range is indicative.
     - confidence: about 21% confident at the start (DCMS/DSIT and Ipsos 2026,
       fieldwork 2024, n = 591 in work; AI skills
       survey), rising to about 50% after six months of use and training
       (DTA 2024 reports higher confidence after training; moderate).
     - see_value: about 50% at the start rising to about 70%, below the 77%
       optimistic (DTA 2024) and 82% who would not go back (GDS 2025) seen
       after trials.
     - feel_safe and pressure: JUDGEMENT CALL, no published calibration found.
    """
    progress = month_index / 5
    means = {
        "confidence": 2.80 + 0.70 * progress,
        "feel_safe": 3.30 + 0.20 * progress,
        "worry": 3.20 - 0.10 * progress,
        "pressure": 2.70 + 0.20 * progress,
        "see_value": 3.50 + 0.45 * progress,
    }
    if function == "Tax":
        means["confidence"] += 0.30
        means["see_value"] += 0.20
        means["worry"] -= 0.30
    if function == "Finance" and month_index >= 3:
        # PLANTED STORY 1: from September (week 14 onwards) worry rises
        # and confidence, feeling safe to speak up and perceived value fall.
        # The link between a stall and rising worry is an ASSUMPTION for the
        # demo: no study found shows worry rising when adoption stalls. It is
        # consistent with Kim and Kim (2024), where AI-related job insecurity
        # lowered psychological safety (moderate; South Korea, n = 402).
        months_since = month_index - 2
        means["worry"] = 3.30 + 0.25 * months_since
        means["confidence"] = 3.20 - 0.15 * months_since
        means["see_value"] = 3.70 - 0.15 * months_since
        means["pressure"] += 0.30
        means["feel_safe"] = 3.30 - 0.15 * months_since
    return means


def make_pulse(rng, staff):
    rows = []
    n = 1
    for month_index, month in enumerate(MONTHS):
        for person in staff:
            if rng.random() > RESPONSE_RATE[month_index]:
                continue
            means = pulse_means(person["function"], month_index)
            scores = [clamp_score(rng.gauss(means[k], 0.85))
                      for k in ("confidence", "feel_safe", "worry", "pressure", "see_value")]
            rows.append([f"P{n:05d}", month, person["function"], person["role_level"], *scores])
            n += 1
    # Shuffle, sort by month and renumber, so a response ID reveals nothing
    # about who answered (rows would otherwise follow staff order).
    rng.shuffle(rows)
    rows.sort(key=lambda r: r[1])
    for i, row in enumerate(rows, start=1):
        row[0] = f"P{i:05d}"
    return rows


# ---------------------------------------------------------------------------
# 4. Capability diagnostic (baseline and month 6)
# ---------------------------------------------------------------------------

CAPABILITY_GAIN = {
    "Audit": 9, "Tax": 15, "Advisory": 10, "Legal": 8,
    "Finance": 3, "People": 9, "Technology": 11,
    "Business Development and Marketing": 9,
}
PASS_MARK = 70


def make_capability(rng, staff):
    rows = []
    for person in staff:
        base = rng.gauss(60, 11) + 3 * person["_engagement"]
        if person["is_champion"] == "Y":
            base += 8
        baseline = max(0, min(100, round(base)))
        rows.append([person["staff_id"], person["function"], "Baseline", baseline,
                     "Y" if baseline >= PASS_MARK else "N"])
        if rng.random() < 0.85:           # 85% retake at month 6
            gain = CAPABILITY_GAIN[person["function"]] + rng.gauss(0, 5)
            month6 = max(0, min(100, round(baseline + gain)))
            rows.append([person["staff_id"], person["function"], "Month6", month6,
                         "Y" if month6 >= PASS_MARK else "N"])
    return rows


# ---------------------------------------------------------------------------
# 5. Use-case backlog, register, conditions
# ---------------------------------------------------------------------------

# Each idea: function, title, description, data_types, client_data,
# personal_data, special_category, automated_decision, external_publication,
# vendor, human_review, proposer_role, register (True = approved earlier).
IDEAS = [
    ("Audit", "Audit working paper summariser", "Summarise long working papers into a one-page reviewer note.", "internal; client confidential", "Y", "N", "N", "N", "N", "Microsoft 365 Copilot", "Y", "Senior", True),
    ("Tax", "Tax technical research assistant", "Draft first-pass answers to tax technical questions from published guidance.", "public", "N", "N", "N", "N", "N", "Microsoft 365 Copilot", "Y", "Manager", True),
    ("Advisory", "Proposal first-draft generator", "Draft proposal sections from the firm's approved credentials library.", "internal", "N", "N", "N", "N", "N", "Microsoft 365 Copilot", "Y", "Manager", True),
    ("Legal", "Contract summariser", "Summarise client contracts into key terms and obligations for lawyers to check.", "client confidential; personal data", "Y", "Y", "N", "N", "N", "Microsoft 365 Copilot", "Y", "Senior", True),
    ("Finance", "Month-end commentary drafter", "Draft variance commentary for internal management accounts.", "internal", "N", "N", "N", "N", "N", "Microsoft 365 Copilot", "Y", "Manager", True),
    ("People", "Job advert drafter", "Draft job adverts from approved role profiles.", "internal", "N", "N", "N", "N", "Y", "Microsoft 365 Copilot", "Y", "Senior", True),
    ("Technology", "IT service desk knowledge search", "Answer staff IT questions from the internal knowledge base.", "internal", "N", "N", "N", "N", "N", "Microsoft 365 Copilot", "Y", "Associate", True),
    ("Business Development and Marketing", "Thought leadership editor", "Edit and shorten draft articles before partner review.", "internal; public", "N", "N", "N", "N", "Y", "Microsoft 365 Copilot", "Y", "Manager", True),
    ("Audit", "Sample selection explainer", "Explain the sampling approach in plain English for audit files.", "internal", "N", "N", "N", "N", "N", "Microsoft 365 Copilot", "Y", "Associate", True),
    ("Tax", "Client email first drafts", "Draft routine client emails for tax staff to edit before sending.", "client confidential; personal data", "Y", "Y", "N", "N", "N", "Microsoft 365 Copilot", "Y", "Senior", True),
    ("Advisory", "Meeting notes and actions", "Turn internal meeting transcripts into notes and actions.", "internal; personal data", "N", "Y", "N", "N", "N", "Microsoft 365 Copilot", "Y", "Associate", True),
    ("Technology", "Code review helper", "Suggest improvements to internal scripts for developer review.", "internal", "N", "N", "N", "N", "N", "GitHub Copilot", "Y", "Senior", True),
    # Ideas not yet triaged
    ("Audit", "Journal entry anomaly spotter", "Flag unusual journal entries in client ledgers for auditor review.", "client confidential", "Y", "N", "N", "N", "N", "New vendor - not assessed", "Y", "Manager", False),
    ("Tax", "Client tax query auto-responder", "Read client personal tax records and draft answers to client queries for a new client portal, using a new vendor tool.", "client confidential; personal data", "Y", "Y", "N", "N", "Y", "New vendor - not assessed", "Y", "Director", False),
    ("Advisory", "Market scan summaries", "Summarise public market reports for sector teams.", "public", "N", "N", "N", "N", "N", "Microsoft 365 Copilot", "Y", "Associate", False),
    ("Legal", "Clause comparison tool", "Compare client contract clauses against the firm's standard positions.", "client confidential", "Y", "N", "N", "N", "N", "Microsoft 365 Copilot", "Y", "Manager", False),
    ("Finance", "Supplier invoice coding", "Suggest ledger codes for supplier invoices for finance staff to confirm.", "internal", "N", "N", "N", "N", "N", "Microsoft 365 Copilot", "Y", "Associate", False),
    ("Finance", "Expense claim checker", "Flag expense claims that may break policy for a person to review.", "internal; personal data", "N", "Y", "N", "N", "N", "Microsoft 365 Copilot", "Y", "Manager", False),
    ("People", "CV shortlisting assistant", "Score candidate CVs against the role profile to produce a shortlist.", "personal data", "N", "Y", "Unknown", "Y", "N", "New vendor - not assessed", "N", "Senior", False),
    ("People", "Policy question chatbot", "Answer staff questions about published HR policies.", "internal", "N", "N", "N", "N", "N", "Microsoft 365 Copilot", "Y", "Associate", False),
    ("Technology", "Ticket triage", "Suggest a category and priority for new IT tickets.", "internal; personal data", "N", "Y", "N", "N", "N", "Microsoft 365 Copilot", "Y", "Associate", False),
    ("Technology", "Security alert summaries", "Summarise security alerts for the on-call engineer.", "internal", "N", "N", "N", "N", "N", "Microsoft 365 Copilot", "Y", "Senior", False),
    ("Business Development and Marketing", "Social post drafts", "Draft LinkedIn posts from published articles for the marketing team to approve.", "public", "N", "N", "N", "N", "Y", "Microsoft 365 Copilot", "Y", "Associate", False),
    ("Business Development and Marketing", "Client sentiment from feedback", "Analyse anonymised client feedback survey comments by theme.", "client confidential", "Y", "N", "N", "N", "N", "Unknown", "Y", "Manager", False),
    ("Audit", "Audit planning checklist builder", "Build a planning checklist from the audit methodology.", "internal", "N", "N", "N", "N", "N", "Microsoft 365 Copilot", "Y", "Senior", False),
    ("Tax", "Legislation change alerts", "Summarise new tax legislation and guidance each week.", "public", "N", "N", "N", "N", "N", "Microsoft 365 Copilot", "Y", "Manager", False),
    ("Advisory", "Staff interview transcript analysis", "Theme internal staff engagement interview transcripts.", "internal; personal data", "N", "Y", "N", "N", "N", "Microsoft 365 Copilot", "Y", "Senior", False),
    ("Legal", "Matter time narrative tidy-up", "Tidy time-recording narratives before client bills are issued.", "client confidential", "Y", "N", "N", "N", "Y", "Microsoft 365 Copilot", "Y", "Associate", False),
    ("People", "Sickness absence pattern alerts", "Flag staff with absence patterns for manager follow-up.", "personal data; special category", "N", "Y", "Y", "Y", "N", "Unknown", "N", "Manager", False),
    ("Finance", "Cash flow forecast narrative", "Draft narrative for the monthly cash flow forecast.", "internal", "N", "N", "N", "N", "N", "Microsoft 365 Copilot", "Y", "Director", False),
]

PLANTED_DPO_IDEA = "IDEA-0014"         # PLANTED STORY 3
CONTRACT_SUMMARISER_UC = "UC-004"      # PLANTED STORY 4

# Tier and route recorded when the 12 earlier use cases were approved
# (before the rules engine existed, so rules_fired is LEGACY).
REGISTER_TIERS = ["Amber", "Green", "Green", "Amber", "Green", "Green",
                  "Green", "Green", "Green", "Amber", "Amber", "Green"]
ROUTE_FOR_TIER = {"Green": "Owner sign-off",
                  "Amber": "Owner sign-off with conditions"}

# Every condition attached to the 12 approved use cases, written out in full.
# (use case, condition, status, due date or None for "30 days after approval")
# PLANTED STORY 5: C-007 and C-015 are the only conditions still Open with a
# due date before the as-of date (29 November 2026).
CONDITIONS = [
    ("UC-001", "Client data stays within the firm's Microsoft 365 tenant", "Done", None),
    ("UC-001", "Quarterly sample check of outputs by the owner", "Open", date(2027, 1, 19)),
    ("UC-001", "Usage guidance published on the intranet", "Open", date(2027, 1, 9)),
    ("UC-002", "Quarterly sample check of outputs by the owner", "Done", None),
    ("UC-003", "Usage guidance published on the intranet", "Done", None),
    ("UC-004", "Staff complete the AI basics module before use", "Done", None),
    ("UC-004", "Data protection impact assessment completed", "Open", date(2026, 10, 31)),
    ("UC-004", "Outputs checked by a qualified reviewer before use", "Done", None),
    ("UC-005", "Staff complete the AI basics module before use", "Done", None),
    ("UC-006", "Outputs checked by a qualified reviewer before use", "Done", None),
    ("UC-007", "Client data stays within the firm's Microsoft 365 tenant", "Done", None),
    ("UC-008", "Quarterly sample check of outputs by the owner", "Done", None),
    ("UC-009", "Usage guidance published on the intranet", "Done", None),
    ("UC-010", "Data protection impact assessment completed", "Done", None),
    ("UC-010", "Quarterly sample check of outputs by the owner", "Open", date(2026, 11, 14)),
    ("UC-010", "Outputs checked by a qualified reviewer before use", "Done", None),
    ("UC-011", "Staff complete the AI basics module before use", "Done", None),
    ("UC-011", "Outputs checked by a qualified reviewer before use", "Open", date(2027, 1, 6)),
    ("UC-011", "Client data stays within the firm's Microsoft 365 tenant", "Open", date(2027, 1, 14)),
    ("UC-012", "Outputs checked by a qualified reviewer before use", "Done", None),
]


def make_backlog_register_conditions(rng):
    backlog, register, conditions = [], [], []
    cond_n = 1
    uc_n = 1
    for i, idea in enumerate(IDEAS, start=1):
        (function, title, desc, data_types, client, personal, special,
         automated, external, vendor, human_review, proposer_role, approved) = idea
        idea_id = f"IDEA-{i:04d}"
        submitted = (date(2026, 5, 4) + timedelta(days=rng.randint(0, 20))) if approved \
            else (date(2026, 10, 1) + timedelta(days=rng.randint(0, 55)))
        if idea_id == PLANTED_DPO_IDEA:
            submitted = date(2026, 11, 24)
        proposer_name = f"{function} {proposer_role.lower()} (fictional)"
        backlog.append([idea_id, submitted.isoformat(), function, proposer_name, proposer_role,
                        title, desc, data_types, client, personal, special, automated,
                        external, vendor, human_review])
        if not approved:
            continue

        uc_id = f"UC-{uc_n:03d}"
        tier = REGISTER_TIERS[uc_n - 1]
        approved_date = submitted + timedelta(days=rng.randint(7, 20))
        owner_role = lead_of(function)
        register.append([uc_id, idea_id, title, function, owner_role, tier,
                         ROUTE_FOR_TIER[tier], "LEGACY", "Approved",
                         APPROVERS[owner_role], approved_date.isoformat(),
                         (approved_date + timedelta(days=365)).isoformat()])

        for cond_uc, text, status, due in CONDITIONS:
            if cond_uc != uc_id:
                continue
            if status == "Done":
                due = approved_date + timedelta(days=30)
                closed_by = APPROVERS[owner_role]
                closed_date = (due - timedelta(days=rng.randint(1, 10))).isoformat()
            else:
                closed_by, closed_date = "", ""
            conditions.append([f"C-{cond_n:03d}", uc_id, text, owner_role,
                               due.isoformat(), status, closed_by, closed_date])
            cond_n += 1
        uc_n += 1
    return backlog, register, conditions


# ---------------------------------------------------------------------------
# 6. Benefits log
# ---------------------------------------------------------------------------

def make_benefits(rng, register):
    rows = []
    n = 1
    for uc in register:
        uc_id, function, owner_role = uc[0], uc[3], uc[4]
        approved = date.fromisoformat(uc[10])
        for month in MONTHS[1:]:
            if date.fromisoformat(month + "-01") < approved.replace(day=1):
                continue
            # Claimed hours = staff using this use case x weeks x active days
            # x minutes saved. 25 minutes a day follows GDS (26 minutes a day,
            # self-reported; strong) and Humlum and Vestergaard (25 minutes
            # per day of use). Users of one use case: 5-15% of the function
            # (JUDGEMENT CALL). Checking (12-22%) and rework (3-9%) take some
            # of it back: DBT found quality assurance took longer for some
            # tasks, and 17% of users in Humlum and Vestergaard reported new
            # work such as reviewing AI output. The exact shares are a
            # JUDGEMENT CALL informed by those sources.
            users = HEADCOUNT[function] * rng.uniform(0.05, 0.15)
            claimed = round(users * 4.33 * 2.6 * 25 / 60)
            checking = round(claimed * rng.uniform(0.12, 0.22))
            rework = round(claimed * rng.uniform(0.03, 0.09))
            if uc_id == CONTRACT_SUMMARISER_UC:
                # PLANTED STORY 4: no baseline was ever measured.
                baseline_id, verified, by_owner, by_lead = "", "N", "", ""
            else:
                baseline_id = f"BL-{uc_id[3:]}"
                verified = "Y"
                by_owner = APPROVERS[owner_role]
                by_lead = APPROVERS["Programme lead"]
            rows.append([f"B-{n:03d}", uc_id, owner_role, month, claimed, checking,
                         rework, baseline_id, verified, by_owner, by_lead])
            n += 1
    return rows


# ---------------------------------------------------------------------------
# 7. Risks
# ---------------------------------------------------------------------------

RISKS = [
    ("UC-004", "Summaries miss a non-standard clause and a lawyer relies on them", 3, 5),
    ("UC-010", "A client email draft includes another client's details", 2, 5),
    ("UC-001", "Reviewers stop reading full working papers", 3, 4),
    ("UC-002", "Answers cite out-of-date guidance", 3, 3),
    ("UC-003", "Proposals overstate the firm's credentials", 2, 4),
    ("UC-006", "Job adverts use biased wording", 2, 3),
    ("UC-007", "Staff paste confidential data into the wrong tool", 2, 4),
    ("UC-011", "Transcripts kept longer than the retention policy allows", 3, 3),
    ("UC-012", "Suggested code introduces a security weakness", 2, 3),
    ("UC-005", "Commentary repeats last month's explanation unchanged", 3, 2),
]


def make_risks(register):
    owner = {uc[0]: uc[4] for uc in register}
    rows = []
    for i, (uc_id, desc, likelihood, impact) in enumerate(RISKS, start=1):
        review = date(2026, 12, 1) + timedelta(days=14 * (i % 4))
        rows.append([f"R-{i:03d}", uc_id, desc, likelihood, impact, owner[uc_id],
                     "Open", review.isoformat()])
    return rows


# ---------------------------------------------------------------------------
# 8. Starter config (thresholds are set in later tasks)
# ---------------------------------------------------------------------------

def make_config():
    return {
        "version": "0.1",
        "organisation": "Fictional Services (fictional)",
        "as_of_date": AS_OF_DATE.isoformat(),
        "adoption_target": None,
        "stall_rule": None,
        "sentiment_threshold": None,
        "min_group_size": None,
        "pathway_bands": None,
        "cautious_factor": None,
        "downside_factor": None,
        "risk_threshold": None,
        "capability_pass_mark": PASS_MARK,
        "approvers": APPROVERS,
        "_approvers_note": "All approver names are fictional. 'Programme Lead' is a placeholder for the demo user's own name, set in T08.",
        "_note": "Values set to null are chosen in T10 to T12 and changed only through approval A8.",
    }


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main(argv=None):
    import argparse
    global SEED, DATA_DIR
    parser = argparse.ArgumentParser(description="Fictional Services synthetic data generator")
    parser.add_argument("--seed", type=int, default=None, help="random seed (default 2026)")
    parser.add_argument("--out", default=None, help="write the files into this folder instead of data/")
    args = parser.parse_args(argv)
    if args.seed is not None:
        SEED = args.seed
    if args.out:
        DATA_DIR = Path(args.out)
    rng = random.Random(SEED)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    print(f"Generating Fictional Services data (seed {SEED}) into {DATA_DIR}")

    staff = make_staff(rng)
    write_csv("staff.csv", ["staff_id", "function", "role_level", "location", "is_champion"],
              [[s["staff_id"], s["function"], s["role_level"], s["location"], s["is_champion"]]
               for s in staff])
    write_csv("usage_weekly.csv", ["staff_id", "week_no", "week_start", "used_ai", "active_days"],
              make_usage(rng, staff))
    write_csv("pulse_monthly.csv", ["response_id", "month", "function", "role_level", "confidence",
                                    "feel_safe", "worry", "pressure", "see_value"],
              make_pulse(rng, staff))
    write_csv("capability_results.csv", ["staff_id", "function", "wave", "score", "passed"],
              make_capability(rng, staff))

    backlog, register, conditions = make_backlog_register_conditions(rng)
    write_csv("use_case_backlog.csv",
              ["idea_id", "submitted_date", "function", "proposer_name", "proposer_role", "title",
               "description", "data_types", "client_data", "personal_data", "special_category",
               "automated_decision", "external_publication", "vendor", "human_review"], backlog)
    write_csv("use_case_register.csv",
              ["use_case_id", "idea_id", "title", "function", "owner_role", "tier", "route",
               "rules_fired", "status", "approved_by", "approved_date", "review_date"], register)
    write_csv("conditions.csv", ["condition_id", "use_case_id", "condition", "owner_role",
                                 "due_date", "status", "closed_by", "closed_date"], conditions)
    write_csv("benefits_log.csv",
              ["benefit_id", "use_case_id", "owner_role", "period", "claimed_hours",
               "checking_hours", "rework_hours", "baseline_id", "baseline_verified",
               "verified_by_owner", "verified_by_lead"], make_benefits(rng, register))
    write_csv("risks.csv", ["risk_id", "use_case_id", "description", "likelihood", "impact",
                            "owner_role", "status", "review_date"], make_risks(register))

    with open(DATA_DIR / "config.json", "w", encoding="utf-8", newline="\n") as f:
        json.dump(make_config(), f, indent=2)
        f.write("\n")
    print("  wrote config.json")
    print("Done. Run 'python generator/check_stories.py' to confirm the planted stories.")


if __name__ == "__main__":
    main()
