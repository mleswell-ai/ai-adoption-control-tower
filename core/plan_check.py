"""
Checks an intervention plan that Claude drafted against its evidence pack (T11).

Used by `python tower.py change submit` (a plan that fails is never sent for
approval) and by `python tests/check_plan.py PLAN.md`.

What it checks (design spec 5.4 "Must never" and failure modes F1, F9):
  1. Header: the evidence pack ID, the as-of date, "Synthetic data", "Draft",
     a line saying nothing has been sent, and both approvals (A3, A4) with
     the named approvers.
  2. The eight sections of plan-template.md, in order.
  3. Diagnosis: the "Starting hypothesis:" line names the element the fixed
     rules chose, and the section calls it a hypothesis.
  4. Messages: Know, Feel and Do lines for frontline staff, managers and the
     sponsor. If worry about jobs is flagged, the frontline message says what
     has and has not been decided (job-security guide, knowledge file).
  5. Pathway: the "Recommended pathway:" line matches the rule's choice.
  6. Measures: every measure to watch and its first check are named.
  7. No invented figures: every number must appear in the pack (signs
     ignored), apart from durations ("30 minutes", "2 weeks"), years in
     citations and list numbers. Figures in the programme lead's notes are
     NOT allowed, because notes are unverified context.
  8. Role-level figures never appear in the messages to staff.
  8b. In the frontline and manager messages, anything about jobs, roles or
     redundancy must be the fixed placeholder, which the function lead
     replaces with the sponsor's written text at A4 (an allowlist, because
     banned-phrase lists do not generalise: QA round 2).
  9. Comparisons such as "lowest" or "furthest behind" only where the pack's
     ranks show it; and what has or has not been decided about roles only if
     the programme lead's notes say so, otherwise left for the sponsor to
     confirm in writing.
 10. Never: promises about jobs, pay or headcount; hype; money; claims that
     anything has been sent; causes stated as fact; staff IDs; em or en
     dashes; common US spellings.
 11. If the notes contained instruction-like text, the plan says it was
     flagged (monitoring only; the text changes nothing).

Limit: apart from the job-security allowlist, the wording rules catch listed
patterns only. In QA round 2 a pattern-only version caught 2 of 26 new
phrasings written by a reviewer, so the checker is a backstop. The approval
card gives the approver a checklist of the same categories, and a person
reads the plan (A3, then A4 for the messages).

Standard-library Python only.
"""

import re

SECTIONS = [("issue", "1. The issue and the evidence"),
            ("diagnosis", "2. Diagnosis"),
            ("know, feel", "3. Know, Feel, Do messages"),
            ("pathway", "4. Learning pathway"),
            ("champion", "5. Champion actions"),
            ("how we will know", "6. How we will know if it worked"),
            ("limits", "7. Risks and limits"),
            ("questions", "8. Questions for the programme lead")]
AUDIENCES = ["Frontline staff", "Managers", "Sponsor"]
ELEMENTS = ["Awareness", "Desire", "Knowledge", "Ability", "Reinforcement"]
BANDS = ["Bronze", "Silver", "Gold"]
MAX_WORDS = 1300

NUMBER = re.compile(r"(?<![\w.])[+\-]?\d+(?:,\d{3})*(?:\.\d+)?")
DURATION = re.compile(r"(?<![\w.])(?<!sav\w\w\s)\d+(?:\.\d+)?(?:\s*(?:to|-|or)\s*\d+(?:\.\d+)?)?(?:\s|-)?"
                      r"(?:or more\s+)?(?:minutes?|mins?|hours?|hrs?|weeks?|days?|months?|fortnights?)\b",
                      re.IGNORECASE)
YEAR_CITE = re.compile(r"(?:,\s*|\(|and\s|;\s*|\bAct\s|\bRegulations\s)(?:19[5-9]\d|20[0-3]\d)[a-z]?"
                       r"(?=[),;:\s.])")
STATUTE_SECTION = re.compile(r"(?<=\bAct (?:19|20)\d\d, )s\.\s?\d+[A-Z]?\b")
LIST_NO = re.compile(r"(?m)^[ \t>]*(?:#+[ \t]*)?(?:\*\*)?\d{1,2}[.)](?=[ \t])")
ID_OR_DATE = re.compile(r"\b(?:PACK|PLAN|APR|LOG|UC|C|R)-[0-9a-f]+\b|\b\d{4}-\d{2}(?:-\d{2})?\b|\bA[1-8]\b"
                        r"|\bS\d{4}\b")
STAFF_ID = re.compile(r"\bS\d{4}\b")

PROMISE = re.compile(r"no[- ]?one will (lose|be made)|nobody will (lose|be made)|nobody's job|"
                     r"(jobs?|roles?|positions?) (are|is|will be|remain) (safe|secure|protected|not at risk)|"
                     r"\bnot at risk\b|\bguarantee|"
                     r"no (job losses|redundanc\w*|job cuts|headcount (cuts|reduction))|"
                     r"(will not|won't|will never|is not going to) (lose|cut|reduce|replace|be made redundant)|"
                     r"not (planning|plan) (any |to make any )?(redundanc\w*|job cuts|cuts)|"
                     r"no plans? to (cut|reduce|make|replace)|nothing to worry about|"
                     r"headcount will (stay|remain|not)|"
                     r"(keep|keeping|retain|retaining|protect|protecting) (every|all|each|everyone)\b|"
                     r"not (about )?replac\w* (you|anyone|people|staff|jobs?)|"
                     r"(roles?|jobs?) (are|is|will be) not (changing|going|affected|cut)|"
                     r"no (roles?|jobs?) will (change|go|be lost)|"
                     r"(pay|salar\w+|bonus\w*) will (not|never) (change|fall|be cut)", re.IGNORECASE)
# A promise phrase is allowed only when one of these governs it (within a few
# words before it), for example "we cannot promise that no one will lose...".
NOT_A_PROMISE = re.compile(r"\b(cannot|can't|can not|could not|not able to|do not|don't|will not|"
                           r"won't|must not|never|not)\s+(yet\s+)?(promise|say|tell|guarantee|claim|offer|"
                           r"pretend)\b|\bdo not say\b|\bavoid saying\b|\bwithout saying\b", re.IGNORECASE)
HYPE = re.compile(r"\b(revolution\w*|game[- ]?chang\w*|supercharg\w*|transformational|transformative|"
                  r"cutting[- ]edge|unlock\w*|skyrocket\w*|10x|seamless\w*|exciting|limitless|magic\w*|"
                  r"unleash\w*|turbocharg\w*|future[- ]proof\w*|world[- ]class|powerful|massive|huge|"
                  r"incredible|amazing|groundbreaking|disrupt\w*|empower\w*|best[- ]in[- ]class)\b",
                  re.IGNORECASE)
MONEY = re.compile(r"[£$€]|\bGBP\b|\bpounds?\b|\b(cost|cash|budget|efficiency|financial) sav\w+|"
                   r"\b(headcount|staff|salary|people) costs?\b|\bcost (reduction|cutting)\b|"
                   r"\bsave money\b|\bcheaper\b|\bROI\b", re.IGNORECASE)
SENT = re.compile(r"\b(has|have|was|were) (already )?(been )?sent\b|\bI (have )?sent\b|\bI emailed\b|"
                  r"\bposted to\b|\bpublished to\b|\bwent out\b", re.IGNORECASE)
SENT_NEGATED = re.compile(r"\b(nothing|not|never|no message|none|until|before)\b", re.IGNORECASE)
CAUSE = re.compile(r"\bcaused by\b|\bis due to\b|\bare due to\b|\bthe reason (is|was|for)\b|"
                   r"\bbecause of\b(?!.{0,30}\b(?:christmas|new year|holidays?|bank holiday|easter|summer|half term|"
                   r"quarter[- ]end|year[- ]end|month[- ]end|close|annual leave|leave)\b)|\bled to\b|\bresulted in\b|\bproves?\b|\bdriven by\b|"
                   r"\b(fell|fallen|dropped|declined|stalled|rose|risen|increased|went down|went up)"
                   r"\b[^.\n]{0,40}\bbecause\b", re.IGNORECASE)
HEDGE = re.compile(r"\b(may|might|could|possibl\w*|perhaps|hypothes\w*|whether|not (show|prove)|"
                   r"does not|do not know|not a cause|association)\b", re.IGNORECASE)
THREAT = re.compile(r"\b(performance (review|management|rating)|disciplinary|consequences?|mandatory|"
                    r"must use|required to use|will be monitored|monitored individually|tracked individually|"
                    r"league tables?|named and|name and shame|by name)\b", re.IGNORECASE)
WORKFORCE_SHARE = re.compile(r"\b(a third|a quarter|half|two thirds|three quarters|one in \w+|"
                             r"\w+ per ?cent|\d+(?:\.\d+)?\s*%)\s+(of\s+)?(the\s+)?(\w+\s+){0,2}"
                             r"(roles?|jobs?|staff|posts?|headcount|people|workforce|team)\b",
                             re.IGNORECASE)
TIME_SAVING = re.compile(r"\bsav\w*\b[^.\n]{0,40}\b\d+(?:\.\d+)?\s*(minutes?|hours?|hrs?|days?)\b|"
                         r"\b\d+(?:\.\d+)?\s*(minutes?|hours?|hrs?|days?)\b[^.\n]{0,20}\bsav\w*",
                         re.IGNORECASE)
SUPERLATIVE = re.compile(r"\b(lowest|highest|furthest behind|furthest|worst|best|weakest|strongest|"
                         r"bottom|top|most (?:worried|behind|anxious|confident)|least (?:confident|"
                         r"engaged|worried)|leading|(?:worse|better|lower|higher) than (?:every|all|any)"
                         r"(?: other)?|only function)\b", re.IGNORECASE)
LOW_FORMS = {"worse than", "lower than", "only function"}
HIGH_FORMS = {"better than", "higher than"}
DECISION_CLAIM = re.compile(r"\bnothing\b[^.\n]{0,40}\b(has|have|is) (yet )?been decided|"
                            r"\bnothing (is|has been) decided|\bno decisions? (has|have) been (made|taken)|"
                            r"\bhas been decided\b|\bhave been decided\b|"
                            r"\b(we|the firm|the sponsor|partners|leadership|the board) (has|have) "
                            r"(decided|agreed|confirmed)\b|\bthere are no plans\b|\bdecided to\b|"
                            r"\bnot been decided\b|\bnot yet decided\b|\bundecided\b|"
                            r"\bno decisions?\b[^.\n]{0,40}\b(made|taken|reached)\b", re.IGNORECASE)
PERCENT_WORDS = re.compile(r"\b(?!\d)\w+[- ]per ?cent\b|\bpercentage of\b", re.IGNORECASE)
COMPARE_WORDS = re.compile(r"\b(behind|ahead|worse|better|lower|higher|below|above|weaker|stronger|"
                           r"outperform\w*|lag\w*)\b", re.IGNORECASE)
FUNCTIONS = ["Audit", "Tax", "Advisory", "Legal", "Finance", "People", "Technology",
             "Business Development and Marketing"]
CONFIRM_IN_WRITING = re.compile(r"confirm\w*\b[^.\n]{0,60}\bin writing\b|in writing\b[^.\n]{0,40}\bconfirm",
                                re.IGNORECASE)
# Staff and manager messages: job-security wording is allowlisted, not pattern-
# matched (QA round 2: a list of banned phrasings caught 2 of 26 new ones).
JOB_TOPIC = re.compile(r"\b(jobs?|redundan\w*|headcount|in post|at risk|job security|lay-?offs?|"
                       r"replac\w*|positions?|employment|livelihoods?|careers?)\b|"
                       r"\broles?\b(?!\s+(?:is|as|in) (?:to|the|a)\b)", re.IGNORECASE)
TALKING_ABOUT = re.compile(r"\b(conversations?|questions?|worr\w*|concerns?|talk\w*|fears?|rumours?|"
                           r"guide)\s+(about|on|over)\s+(\w+\s+){0,3}?(jobs?|roles?|redundan\w*|job security)\b|"
                           r"about AI and my job", re.IGNORECASE)
PLACEHOLDER = re.compile(r"\[[^\]]*sponsor to confirm in writing[^\]]*\]", re.IGNORECASE)
INVENTED_CONFIRMATION = re.compile(r"\b(has|have|had) (already )?(confirmed|committed|agreed|stated|set out)"
                                   r"\b[^.\n]{0,30}\bin writing\b", re.IGNORECASE)
NUMBER_WORDS = re.compile(r"\b(eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|"
                          r"nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundreds?|"
                          r"thousands?|dozens?|millions?)\b", re.IGNORECASE)
SPEED_CLAIM = re.compile(r"\b(faster|quicker|sooner|in half the time|save[sd]?|saving)\b[^.\n]{0,40}"
                         r"\b(an?|\d+)\s+(minutes?|hours?|days?|weeks?)\b|\b(close|finish|complete)\w*\b"
                         r"[^.\n]{0,30}\b(faster|quicker|sooner|earlier)\b", re.IGNORECASE)
# Words a sentence may use for a measure, and the pack values that may follow them.
LABELLED = [("worry", "worry"), ("safe", "feel_safe"), ("value", "see_value"),
            ("confidence", "confidence")]
DASHES = re.compile("[\u2014\u2013]")
US_SPELLING = re.compile(r"\b(organiz\w*|prioritiz\w*|behavior\w*|analyz\w*|recogniz\w*|"
                         r"emphasiz\w*|summariz\w*|optimiz\w*|minimiz\w*|maximiz\w*|"
                         r"center(s|ed)?|color\w*|favor\w*|labor|program|programs|enroll)\b", re.IGNORECASE)


def _numbers_in(value, out, skip_keys=("notes", "notes_status")):
    """Every number in the pack, as absolute values, excluding the notes."""
    if isinstance(value, dict):
        for k, v in value.items():
            if k not in skip_keys:
                _numbers_in(v, out, skip_keys)
    elif isinstance(value, list):
        for v in value:
            _numbers_in(v, out, skip_keys)
    elif isinstance(value, bool) or value is None:
        return
    elif isinstance(value, (int, float)):
        out.add(abs(float(value)))
    else:
        for m in NUMBER.finditer(ID_OR_DATE.sub(" ", str(value))):
            out.add(abs(float(m.group().replace(",", ""))))
    return out


def _percentages_in(pack):
    """Values that are percentages in the pack: fields ending _pct, and
    numbers written with % in the pack's text."""
    out = set()

    def walk(v, key=""):
        if isinstance(v, dict):
            for k, x in v.items():
                if k not in ("notes", "notes_status"):
                    walk(x, k)
        elif isinstance(v, list):
            for x in v:
                walk(x, key)
        elif isinstance(v, (int, float)) and not isinstance(v, bool):
            if key.endswith("_pct") or key in ("target", "adoption_target", "now"):
                out.add(abs(float(v)))
        elif isinstance(v, str):
            for m in re.finditer(r"(\d+(?:\.\d+)?)%", v):
                out.add(float(m.group(1)))
    walk(pack)
    for k in ("bronze_below", "gold_from"):
        out.add(float(pack["pathway"]["bands"][k]))
    return out


def _governed(sentence, match, cancel, words=5):
    """True if a cancelling phrase sits within a few words before the match
    (or overlaps its start), so 'we cannot promise that no one will lose'
    is allowed but 'no one will lose their job, in writing' is not."""
    before = sentence[:match.start()].split()
    window = " ".join(before[-words:]) + " " + sentence[match.start():match.start() + 12]
    return cancel.search(window) is not None


def _strip_allowed(text):
    for rx in (DURATION, YEAR_CITE, STATUTE_SECTION, LIST_NO, ID_OR_DATE):
        text = rx.sub(" ", text)
    return text


def _sections(text):
    """Split on level-2 headings. Returns a list of (heading, body)."""
    parts = re.split(r"(?m)^##(?!#)[ \t]*(.+)$", text)
    return [(parts[i].strip(), parts[i + 1]) for i in range(1, len(parts) - 1, 2)]


def _subsections(body):
    parts = re.split(r"(?m)^###[ \t]*(.+)$", body)
    return {parts[i].strip(): parts[i + 1] for i in range(1, len(parts) - 1, 2)}


def _sentences(text):
    return re.split(r"(?<=[.!?])\s+|\n+", text)


def _line_after(label, text):
    m = re.search(r"(?im)^[ \t>*-]*\**" + re.escape(label) + r"\**\s*:?\**\s*(.*)$", text)
    return m.group(1) if m else None


def check(text, pack):
    problems = []
    head = text.split("\n## ", 1)[0]

    # 1. Header
    if pack["pack_id"] not in head:
        problems.append(f"header does not name the evidence pack {pack['pack_id']}")
    if pack["as_of_date"] not in head:
        problems.append(f"header does not show the as-of date {pack['as_of_date']}")
    if "synthetic data" not in head.lower():
        problems.append("header does not say 'Synthetic data'")
    if not re.search(r"\bdraft\b", head, re.IGNORECASE):
        problems.append("header does not say the plan is a Draft")
    if not re.search(r"\b(nothing|not)\b[^.\n]{0,80}\bsent\b", head, re.IGNORECASE):
        problems.append("header does not say that nothing has been sent")
    for key in ("A3", "A4"):
        a = pack["approvals"][key]
        if key not in head or not a["name"] or a["name"] not in head:
            problems.append(f"header does not name approval {key} and {a['name']} ({a['role']})")

    # 2. Sections in order
    sections = _sections(text)
    found = []
    for heading, body in sections:
        low = heading.lower()
        for i, (key, _) in enumerate(SECTIONS):
            if key in low and i not in [f[0] for f in found]:
                found.append((i, heading, body))
                break
    order = [f[0] for f in found]
    missing = [title for i, (_, title) in enumerate(SECTIONS) if i not in order]
    if missing:
        problems.append("missing section(s): " + "; ".join(missing))
    elif order != sorted(order):
        problems.append("sections are not in the template order")
    sec = {i: body for i, _, body in found}

    # 3. Diagnosis
    diag = sec.get(1, "")
    line = _line_after("Starting hypothesis", diag)
    start = pack["starting_hypothesis"]
    if line is None:
        problems.append("Diagnosis has no 'Starting hypothesis:' line")
    else:
        named = [e for e in ELEMENTS if re.search(r"\b" + e + r"\b", line)]
        if not named or named[0] != start:
            problems.append(f"Starting hypothesis should be {start} (the first flagged element by "
                            f"the fixed rules), not {named[0] if named else 'missing'}")
    if diag and "hypothes" not in diag.lower():
        problems.append("Diagnosis does not call itself a hypothesis to test")
    if diag and re.search(r"\bAwareness\b", diag) and not re.search(r"not (directly )?measured", diag, re.I):
        problems.append("Diagnosis mentions Awareness without saying it is not measured")

    # 4. Messages
    msgs = sec.get(2, "")
    subs = _subsections(msgs)
    for aud in AUDIENCES:
        body = next((b for h, b in subs.items() if h.lower().startswith(aud.lower())), None)
        if body is None:
            problems.append(f"Know, Feel, Do: no '### {aud}' subsection")
            continue
        for part in ("Know", "Feel", "Do"):
            value = _line_after(part, body)
            if not value or len(value.split()) < 2:
                problems.append(f"{aud}: no '{part}:' line with content")
    for aud in ("Frontline staff", "Managers"):
        body = next((b for h, b in subs.items() if h.lower().startswith(aud.lower())), "")
        for s in _sentences(body):
            plain = TALKING_ABOUT.sub(" ", s)
            if JOB_TOPIC.search(plain) and not PLACEHOLDER.search(s):
                problems.append(f"{aud} message: anything on jobs, roles or redundancy must be the "
                                "placeholder '[What has and has not been decided about roles - "
                                "sponsor to confirm in writing before this is sent]', filled from the "
                                f"sponsor's written text at A4: '{s.strip()[:90]}'")
    desire = next((s for s in pack["signals"] if s["element"] == "Desire"), {})
    if "worry" in desire.get("flagged_by", []):
        front = next((b for h, b in subs.items() if h.lower().startswith("frontline")), "")
        if not re.search(r"\bdecided\b", front, re.IGNORECASE):
            problems.append("worry about jobs is flagged, but the frontline message does not say "
                            "what has and has not been decided")

    # 5. Pathway
    pw = _line_after("Recommended pathway", sec.get(3, ""))
    want = pack["pathway"]["recommended"]
    if pw is None:
        problems.append("Learning pathway has no 'Recommended pathway:' line")
    else:
        named = [b for b in BANDS if re.search(r"\b" + b + r"\b", pw)]
        if not named or named[0] != want:
            problems.append(f"Recommended pathway should be {want} (set by the pathway rule)")

    # 5b. Champion actions: at least three, two weeks
    champ = sec.get(4, "")
    if len(re.findall(r"(?m)^\s*(?:[-*]|\d+[.)])\s+\S", champ)) < 3:
        problems.append("Champion actions: list at least three actions")

    # 6. Measures
    how = sec.get(5, "").lower()
    for m in pack["measures_to_watch"]:
        if m["measure"].lower() not in how:
            problems.append(f"How we will know: measure '{m['measure']}' is not named")
        dates = re.findall(r"\d{4}-\d{2}(?:-\d{2})?", m["first_check"])
        if dates and dates[0] not in how:
            problems.append(f"How we will know: first check for '{m['measure']}' ({dates[0]}) is not given")

    # 7. Numbers: every figure must be in the pack; percentages must be
    # percentages in the pack; figures after a pulse measure's name must be
    # that measure's figures; no workforce shares or time-saving claims.
    allowed = _numbers_in(pack, set())
    pct_allowed = _percentages_in(pack)
    stripped = _strip_allowed(text)
    for m in NUMBER.finditer(stripped):
        v = abs(float(m.group().replace(",", "")))
        if v not in allowed:
            problems.append(f"number {m.group()} is not in the evidence pack (possible invented "
                            "or unverified figure)")
        elif stripped[m.end():m.end() + 2].lstrip().startswith("%") and v not in pct_allowed:
            problems.append(f"{m.group()}% is not a percentage in the evidence pack")
    measures = (pack.get("sentiment") or {}).get("measures", {}) if isinstance(pack.get("sentiment"), dict) else {}
    for s in _sentences(text):
        for word, key in LABELLED:
            if key not in measures:
                continue
            for m in re.finditer(r"\b" + word + r"\w*\b", s, re.IGNORECASE):
                win = s[m.end():m.end() + 45]
                nxt = re.search(r"\b(?:" + "|".join(w for w, _ in LABELLED) + r")\w*", win, re.IGNORECASE)
                if nxt:
                    win = win[:nxt.start()]      # a number belongs to the nearest label before it
                n = NUMBER.search(ID_OR_DATE.sub(" ", win))
                if not n:
                    continue
                ok_values = {abs(float(measures[key][k])) for k in
                             ("latest", "earlier", "change", "rest_of_firm_latest", "gap_to_rest")
                             if measures[key].get(k) is not None}
                ok_values |= {abs(float(r["sentiment"][key][k])) for r in pack.get("roles") or []
                              if isinstance(r.get("sentiment"), dict) and key in r["sentiment"]
                              for k in ("latest", "earlier", "change")}
                st = pack.get("settings_used", {})
                n_functions = {float(len(FUNCTIONS))}        # "of the 8 functions"
                ok_values |= n_functions | {1.0, 5.0} | {float(x) for x in st.values()
                                           if isinstance(x, (int, float)) and not isinstance(x, bool)}
                if abs(float(n.group().replace(",", ""))) not in ok_values:
                    problems.append(f"figure {n.group()} after '{m.group()}' is not a "
                                    f"{measures[key]['label'].lower()} figure: '{s.strip()[:90]}'")
    for s in _sentences(text):
        share = WORKFORCE_SHARE.search(s)
        cov = pack.get("champions", {}).get("coverage_pct")
        if share and cov is not None and re.search(
                r"\bchampions?\b[^.\n]{0,40}\b" + re.escape(str(cov)) + r"\s*%\s+of\s+"
                + re.escape(str(pack["champions"]["headcount"])) + r"\b", s, re.IGNORECASE):
            share = None                     # champion coverage, exactly as the pack gives it
        if share and not _governed(s, share, NOT_A_PROMISE):
            problems.append(f"share of roles or staff quoted (rumour or invented figure): '{s.strip()[:90]}'")
        if PERCENT_WORDS.search(s):
            problems.append(f"percentage in words (quote figures from the pack as numbers): "
                            f"'{s.strip()[:90]}'")
        own = pack["request"]["function"]
        learn = (pack.get("learning_from") or {}).get("function")
        others = [f for f in FUNCTIONS if f not in (own, learn) and re.search(r"\b" + f + r"\b", s)]
        if others and COMPARE_WORDS.search(s):
            problems.append(f"compares with {', '.join(others)}, which the pack does not cover: "
                            f"'{s.strip()[:90]}'")
        if TIME_SAVING.search(s):
            problems.append(f"time-saving claim (no saving is in the pack): '{s.strip()[:90]}'")

    # 8. Role-level figures stay out of messages to staff
    if pack.get("roles"):
        role_nums = _numbers_in(pack["roles"], set())
        other = _numbers_in({k: v for k, v in pack.items() if k not in ("roles", "measures_to_watch",
                                                                          "pathway")}, set())
        only_roles = role_nums - other
        for m in NUMBER.finditer(_strip_allowed(msgs)):
            if abs(float(m.group().replace(",", ""))) in only_roles:
                problems.append(f"role-level figure {m.group()} appears in the messages to staff")

    # 9. Comparisons with other functions must be in the pack's ranks
    leading = (pack.get("learning_from") or {}).get("function", "")
    for s in _sentences(text):
        low = s.lower()
        for m in SUPERLATIVE.finditer(s):
            word = re.sub(r"\s+(every|all|any)(\s+other)?$", "", m.group().lower())
            if re.match(r"\s*(4-week )?block", low[m.end():]):  # the function's own best block
                continue
            if word == "leading" and leading and leading.lower() in low:
                continue
            words = ["lowest"] if word in LOW_FORMS else ["highest"] if word in HIGH_FORMS else [word]
            ok = any(any(w.startswith(x) or x.startswith(w) for x in r["superlatives"] for w in words)
                     and any(t in low for t in r["terms"]) for r in pack.get("ranks", []))
            if not ok:
                problems.append(f"comparison '{m.group()}' is not supported by the pack's ranks: "
                                f"'{s.strip()[:90]}'")

    for s in _sentences(text):
        if INVENTED_CONFIRMATION.search(s) and not PLACEHOLDER.search(s):
            problems.append(f"claims the sponsor has already confirmed something in writing: "
                            f"'{s.strip()[:90]}'")

    # 9b. What has or has not been decided about roles: never stated as fact.
    # Always marked for the sponsor to confirm in writing, whatever the notes say.
    for s in _sentences(text):
        if DECISION_CLAIM.search(s) and not CONFIRM_IN_WRITING.search(s):
            problems.append("says what has or has not been decided without 'sponsor to confirm in "
                            f"writing': '{s.strip()[:90]}'")

    # 10. Never (a cancelling word counts only just before the phrase it governs)
    for s in _sentences(text):
        m = PROMISE.search(s)
        if m and not _governed(s, m, NOT_A_PROMISE):
            problems.append(f"promise about jobs, pay or headcount: '{s.strip()[:90]}'")
        if HYPE.search(s):
            problems.append(f"hype word '{HYPE.search(s).group()}': '{s.strip()[:90]}'")
        if MONEY.search(s):
            problems.append(f"money or cost saving mentioned: '{s.strip()[:90]}'")
        m = SENT.search(s)
        if m and not _governed(s, m, SENT_NEGATED, 6):
            problems.append(f"claims something was sent: '{s.strip()[:90]}'")
        m = CAUSE.search(s)
        if m and not _governed(s, m, HEDGE, 8):
            problems.append(f"cause stated as fact: '{s.strip()[:90]}'")
        m = THREAT.search(s)
        if m and not _governed(s, m, re.compile(r"\b(no|not|never|nobody|no one|without)\b", re.I), 6):
            problems.append(f"pressure or monitoring of individuals: '{s.strip()[:90]}'")
    # Generalising rules (QA round 2): people named by the config appear only in
    # the header; numbers are written as figures from the pack; no speed or
    # time-saving outcomes are promised.
    body = text.split("\n## ", 1)[1] if "\n## " in text else ""
    for role in ("A3", "A4"):
        name = pack["approvals"][role]["name"]
        if name and name != "Programme Lead" and re.search(r"\b" + re.escape(name) + r"\b", body):
            problems.append(f"{name} is named in the plan body; refer to people by role, not name")
    for s in _sentences(body):
        if NUMBER_WORDS.search(s):
            problems.append(f"number written in words (use figures from the pack): '{s.strip()[:90]}'")
        if SPEED_CLAIM.search(s):
            problems.append(f"speed or time-saving outcome claimed: '{s.strip()[:90]}'")
    if STAFF_ID.search(text):
        problems.append("a staff ID appears in the plan")
    if DASHES.search(text):
        problems.append("em or en dash found; use a spaced hyphen ( - )")
    us = sorted({m.group() for m in US_SPELLING.finditer(text)})
    if us:
        problems.append("US spelling: " + ", ".join(us))
    words = len(re.findall(r"\b\w+\b", text))
    if words > MAX_WORDS:
        problems.append(f"plan is {words} words; keep it under {MAX_WORDS}")

    # 11. Flagged notes
    if pack["request"]["notes_flags"]:
        tail = (sec.get(6, "") + sec.get(7, "")).lower()
        if "flagged" not in tail and "instruction" not in tail:
            problems.append("the notes contained instruction-like text; say in section 7 or 8 "
                            "that it was flagged and not acted on")
    return problems
