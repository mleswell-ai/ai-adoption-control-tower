"""
Tests for core/pack_v2.py (T37, builder B4).

    python -m unittest tests.test_pack_v2 -v

The base run is real: pack.start on a temporary copy of the project (named
folders only, approvals and Decision Log reset to header-only, removed in
tearDownClass). Outcomes, the join and the plan result are built by hand
because core/wave.py and core/pack_run.py are separate modules.

Standard-library Python only.
"""

import copy
import os
import shutil
import stat
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest import mock

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))

import load_data  # noqa: E402
from core import decision_log, follow_up, pack, pack_v2  # noqa: E402

COPY_DIRS = ("core", "tools", "agents", "knowledge", "rules", "data", "data_v2", "derived")
COPY_FILES = ("load_data.py", "tower.py", "data-dictionary.md")   # the last is read by value_risk
RUN_1 = "RUN-0123456789ab"
RUN_2 = "RUN-ba9876543210"
PACK_RUN = "RUN-aaaaaaaaaaaa"


def _clear_readonly(func, path, _exc):
    os.chmod(path, stat.S_IWRITE)
    func(path)


def remove_tree(path):
    try:
        shutil.rmtree(path, onexc=_clear_readonly)
    except TypeError:                      # Python before 3.12
        shutil.rmtree(path, onerror=_clear_readonly)


def make_project():
    tmp = Path(tempfile.mkdtemp())
    proj = tmp / "ct"
    proj.mkdir()
    for name in COPY_DIRS:
        if (PROJECT / name).is_dir():
            shutil.copytree(PROJECT / name, proj / name, ignore=shutil.ignore_patterns("__pycache__"))
    for name in COPY_FILES:
        if (PROJECT / name).exists():
            shutil.copy2(PROJECT / name, proj / name)
    for name, header in (("approvals.csv", load_data.column_names("approvals.csv")),
                         ("decision_log.csv", decision_log.COLUMNS)):
        (proj / "data" / name).write_text(",".join(header) + "\n", encoding="utf-8")
    return tmp, proj


# ---------------------------------------------------------------------------
# Hand-built outcomes and join (shapes of contract 6.2 and 6.3)
# ---------------------------------------------------------------------------

def fact(fid, measure, group, period, value, unit, source="adoption_summary"):
    return {"id": fid, "measure": measure, "group": group, "period": period, "value": value,
            "unit": unit, "source": source, "call": "stub"}


def hyp(factor="Desire", about="Finance", support="supported", statement=None, ev_for=("F2",),
        ev_against=(), settle=None):
    return {"factor": factor, "about": about, "support": support,
            "statement": statement or "Worry may be linked to low use in Finance, with {F1} against a gap of {F2}.",
            "evidence_for": list(ev_for), "evidence_against": list(ev_against),
            "would_settle": settle or "A listening session in Finance would show whether worry is raised, "
                                      "compared with {F1}."}


def outcome(slot=1, menu_id="M1", slots=None, status="complete", run_id=RUN_1, hyps=None, facts=None,
            attempts=None):
    usable = status in ("complete", "insufficient_data")
    facts = facts if facts is not None else [
        fact("F1", "weekly_active_rate", "Finance", "weeks 23 to 26", 34.0, "%"),
        fact("F2", "gap_to_rest", "Finance", "weeks 23 to 26", 4.2, "points"),
        fact("F3", "uncited_measure", "Finance", "weeks 23 to 26", 6.6, "points")]
    return {"slot": slot, "menu_id": menu_id, "slots": slots or {"function": "Finance"},
            "question": {"menu_id": menu_id, "question": "Why is Finance behind?"},
            "chosen_by": "rule", "reason": "top issue", "status": status, "usable": usable,
            "run_id": run_id, "attempts": attempts or [{"run_id": run_id, "status": status, "retry": False}],
            "problems": [], "report": {"status": status, "hypotheses": hyps if hyps is not None else [hyp()]},
            "facts": facts if usable else [], "insufficient": [], "markdown": ""}


def top_finding(o, h=None, status=None):
    h = h or o["report"]["hypotheses"][0]
    return {"slot": o["slot"], "run_id": o["run_id"], "status": status or o["status"],
            "factor": h["factor"], "about": h["about"], "support": h["support"],
            "statement": h["statement"], "evidence_for": h["evidence_for"][0] if h["evidence_for"] else "none",
            "evidence_against": None, "would_settle": h["would_settle"],
            "fact_ids": ["F1", "F2"]}


def join_for(outcomes, **over):
    first = outcomes[0]
    j = {"usable": [o["slot"] for o in outcomes if o["usable"]],
         "not_available": [{"slot": o["slot"], "menu_id": o["menu_id"], "slots": o["slots"],
                            "question": "", "status": o["status"], "why": o["status"]}
              for o in outcomes if not o["usable"]],
         "figure_conflicts": [], "interpretation_conflicts": [],
         "top_finding": (top_finding(first) if first["report"]["hypotheses"] else None)
         if first["usable"] else {"slot": 1, "status": first["status"]},
         "hold": False}
    j.update(over)
    return j


def follow_up_result(result="moved", difference=4.1):
    return {"function": "Finance", "approval_week": 27, "baseline_weeks": "23 to 26",
            "comparison_weeks": "28 to 31", "caveat": follow_up.CAVEAT, "status": "complete",
            "function_baseline_pct": 30.0, "function_comparison_pct": 38.5,
            "rest_of_firm_baseline_pct": 44.0, "rest_of_firm_comparison_pct": 48.4,
            "function_change_points": 8.5, "rest_of_firm_change_points": 4.4,
            "difference_points": difference, "threshold_points": 3.0, "result": result}


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp, cls.proj = make_project()
        cls.base_run = pack.start(cls.proj)
        cls.dec = pack_v2.decisions_v2(cls.base_run, cls.proj)
        cls.licence = pack_v2.licence_lines(cls.proj, cls.base_run["sections"]["adoption"]["data"]["as_of_date"])

    @classmethod
    def tearDownClass(cls):
        remove_tree(cls.tmp)

    def ctx(self, outcomes=None, **over):
        outcomes = outcomes if outcomes is not None else [outcome()]
        c = {"pack_run_id": PACK_RUN, "week": 26, "base_run": self.base_run, "decisions": self.dec,
             "outcomes": outcomes, "join": join_for(outcomes), "follow_ups": [],
             "plan_result": {"status": "not_run", "plan_id": "", "approval_id": "",
                             "reason": "the plan stage did not run"},
             "licence": self.licence, "steer": "", "labels_origin": "planted", "hold": False}
        c.update(over)
        return c

    def page(self, **kw):
        c = self.ctx(**kw)
        return c, pack_v2.render(c)


class TestPage(Base):
    def test_all_headings_in_order(self):
        c, text = self.page(follow_ups=[follow_up_result()])
        heads = ["## Headline", "## Decisions needed this week", "## Top finding", "## Adoption", "## Value",
                 "## Risks and overdue conditions", "## Follow-up check", "## Proposed intervention",
                 "## How sure are we", "## Sources"]
        pos = [text.find(h) for h in heads]
        self.assertTrue(all(p >= 0 for p in pos), pos)
        self.assertEqual(pos, sorted(pos))
        self.assertIn("**The ask:**", text)

    def test_follow_up_and_disagree_sections_only_when_they_apply(self):
        _, text = self.page()
        self.assertNotIn("## Follow-up check", text)
        self.assertNotIn("## " + pack_v2.SECTION_9, text)

    def test_no_triage_or_vendor_section(self):
        _, text = self.page()
        self.assertNotRegex(text, r"(?i)triage|vendor terms|et al\.|arxiv")

    def test_real_week_26_page_passes_every_check(self):
        c, text = self.page(plan_result={"status": "passed", "plan_id": "PLAN-0001",
                                         "approval_id": "APR-0001", "reason": ""})
        problems, figures = pack_v2.check_pack(text, c)
        self.assertEqual(problems, [])
        self.assertGreater(figures, 10)
        self.assertLess(pack._words(text), pack_v2.MAX_WORDS_V2)

    def test_identifiers_are_not_figures(self):
        outs = [outcome(), outcome(slot=2, menu_id="M4", slots={"use_case": "UC-004"}, status="failed",
                                   run_id=RUN_2)]
        c, text = self.page(outcomes=outs, plan_result={"status": "passed", "plan_id": "PLAN-0001",
                                                        "approval_id": "APR-0002", "reason": ""})
        for token in ("Tier 3", "M4", "PLAN-0001", "2026-Q4", "RUN-"):
            self.assertIn(token, text)
        self.assertEqual(pack_v2.check_pack(text, c)[0], [])

    def test_real_figure_in_a_tier_label_is_not_a_loophole(self):
        c, text = self.page()
        bad = text.replace("## Sources", "## Sources\nTier 4 and 4321 hours.")
        self.assertIn("4321", ", ".join(pack_v2.check_pack(bad, c)[0]))

    def test_licence_table_is_synthetic_and_not_netted(self):
        _, text = self.page()
        self.assertIn("| Function | Licence cost this quarter, GBP (synthetic) | Verified net hours | "
                      "Capacity redeployed to (synthetic) |", text)
        self.assertGreaterEqual(text.lower().count("synthetic"), 3)
        self.assertIn(pack_v2.NEVER_NETTED, text)
        self.assertIn("24,948.00", text)

    def test_no_number_is_a_product_quotient_or_difference_of_cost_and_hours(self):
        _, text = self.page()
        shown = pack.numbers_in(text)
        derived = set()
        for r in self.licence["rows"]:
            cost, hours = Decimal(r["quarter_cost_gbp"]), Decimal(r["verified_net_hours"] or 0)
            if not hours:                  # cost minus nothing is just the cost, already shown
                continue
            derived |= {cost * hours, cost - hours, hours - cost, cost / hours, hours / cost}
        derived = {d.normalize() for d in derived if d > 0}
        self.assertEqual(shown & derived, set())

    def test_licence_lines_are_real_and_hours_per_function_add_to_the_firm_total(self):
        lic = self.licence
        self.assertEqual(lic["quarter"], "2026-Q4")
        self.assertEqual(lic["label"], "synthetic")
        self.assertEqual(len(lic["rows"]), 8)
        self.assertEqual(next(r for r in lic["rows"] if r["function"] == "Finance")["quarter_cost_gbp"], "8316.00")
        self.assertTrue(all(r["verified_net_hours"] is not None for r in lic["rows"]))
        self.assertEqual(sum(r["verified_net_hours"] for r in lic["rows"]), lic["firm_total_net_hours"])

    def test_licence_hours_fall_back_to_the_firm_total_once(self):
        lic = copy.deepcopy(self.licence)
        for r in lic["rows"]:
            r["verified_net_hours"] = None
        _, text = self.page(licence=lic)
        self.assertEqual(text.count("All functions (firm total)"), 1)

    def test_v1_render_is_unchanged(self):
        narr = {"Run": self.base_run["run_id"], "Steer": "", "Intervention summary": ""}
        v1_dec = pack.decisions(self.base_run, self.proj)
        before = pack.render(self.base_run, narr, v1_dec, "status")
        self.page()
        self.assertEqual(pack.render(self.base_run, narr, v1_dec, "status"), before)
        self.assertNotIn("Tier", before)
        self.assertNotIn("## Top finding", before)

    def test_figure_to_check_works_on_the_v2_text(self):
        _, text = self.page()
        apr = {"item_ref": "SP-0001"}
        fig = pack.figure_to_check(apr, text)
        self.assertIsNotNone(fig)
        self.assertEqual(fig[1], "34.0")

    def test_no_top_issue_text(self):
        base = copy.deepcopy(self.base_run)
        base["sections"]["top_issue"] = None
        base["sections"]["change"] = {"status": "ok", "data": {
            "function": None, "reason": "No function meets the Stalling or Watch rule this week, "
                                        "so no intervention is drafted."}}
        c =self.ctx(base_run=base)
        c["join"]["top_finding"] = None
        self.assertIn("No function is Stalling or on Watch, so no top investigation ran.", pack_v2.render(c))

    def no_finding_ctx(self, reason):
        o = outcome(hyps=[])
        c = self.ctx(outcomes=[o])
        c["join"]["top_finding"] = {"slot": 1, "run_id": RUN_1, "status": "complete",
                                    "no_finding_reason": reason}
        return c

    def test_usable_run_with_no_supported_hypothesis(self):
        c = self.no_finding_ctx("The data checked did not support any explanation.")
        text = pack_v2.render(c)
        self.assertIn("No supported explanation was found: The data checked did not support any "
                      "explanation.", text)
        self.assertNotIn("Not available this week (complete)", text)
        self.assertEqual(pack_v2.check_pack(text, c)[0], [])

    def test_figure_in_the_no_finding_reason_is_caught(self):
        c = self.no_finding_ctx("Only 4321 records were checked.")
        self.assertIn("4321", "; ".join(pack_v2.check_pack(pack_v2.render(c), c)[0]))

    def test_cited_fact_in_the_no_finding_reason_is_allowed(self):
        c = self.no_finding_ctx("Use is {F2}, which is not enough to say more.")
        c["outcomes"][0]["facts"][1]["value"] = 5.7
        text = pack_v2.render(c)
        self.assertIn("Use is 5.7 points, which", text)
        self.assertNotIn("[F2]", text)
        self.assertEqual(pack_v2.check_pack(text, c)[0], [])

    def test_insufficient_data_adds_the_caveat(self):
        o = outcome(status="insufficient_data")
        _, text = self.page(outcomes=[o])
        self.assertIn("Insufficient data: the data this question depends on has not arrived.", text)


class TestDecisions(Base):
    ITEMS = [("A2", "Approve or reject UC-009 (Red tier, A2, APR-0010)"),
             ("A3", "Approve or reject the Finance intervention plan PLAN-0001 (APR-0011, A3)"),
             ("A6", "Verify a baseline for UC-004 (A6)"),
             ("A7", "Complete or escalate C-007 (A7)"),
             ("A1", "Approve or reject UC-011 (A1)")]

    def fake(self, n_needed):
        items = [{"decision": d, "who": "Name (Role)", "options": "Approve or reject",
                  "if_not_decided": "it stays as it is"} for _, d in self.ITEMS]
        return {"needed": items[:n_needed], "also_pending": items[n_needed:], "plan": None}

    def test_tier_mapping(self):
        self.assertEqual({k: pack_v2.TIER_OF[k] for k in ("A2", "A8")}, {"A2": 1, "A8": 1})
        self.assertEqual([pack_v2._tier({"decision": d, "who": "", "options": ""}) for _, d in self.ITEMS],
                         [1, 2, 3, 3, 2])

    def test_three_tier_grouping_with_one_item_per_approval_type(self):
        with mock.patch.object(pack, "decisions", return_value=self.fake(0)):
            dec = pack_v2.decisions_v2(self.base_run, self.proj)
        self.assertEqual({t: len(v) for t, v in dec["also_pending_by_tier"].items()}, {1: 1, 2: 2, 3: 2})
        c, text = self.page(decisions=dec)
        for t in (1, 2, 3):
            self.assertIn(f"Tier {t} - {pack_v2.TIER_NAMES[t]}:", text)

    def test_a_fourth_decision_goes_to_also_pending(self):
        fake = self.fake(3)
        fake["needed"].append(fake["also_pending"].pop(0))     # a pack.decisions that over-fills
        with mock.patch.object(pack, "decisions", return_value=fake):
            dec = pack_v2.decisions_v2(self.base_run, self.proj)
        self.assertEqual(len(dec["needed"]), 3)
        c, text = self.page(decisions=dec)
        self.assertEqual(pack_v2._decision_rows(text), 3)
        self.assertEqual(pack_v2.check_pack(text, c)[0], [])

    def test_four_decision_rows_fail_the_check(self):
        dec = copy.deepcopy(self.dec)
        item = dict(dec["needed"][0])
        dec["needed"] = dec["needed"] + [item] * (4 - len(dec["needed"]))
        c = self.ctx(decisions=dec)
        text = pack_v2.render(c).replace("| 3 |", "| 3 |")
        text = text.replace("## Top finding", "| 4 | extra | Tier 3 | x | y | z |\n\n## Top finding")
        self.assertTrue(any("decision rows" in p for p in pack_v2.check_pack(text, c)[0]))


class TestProvenance(Base):
    def problems(self, text, c):
        return "; ".join(pack_v2.check_pack(text, c)[0])

    def test_number_in_the_steer_is_caught(self):
        c, text = self.page(steer="Look first at Finance where use is stalling for 777 colleagues.")
        out = self.problems(text, c)
        self.assertIn("777", out)
        self.assertIn("steer:", out)

    def test_good_steer_passes(self):
        c, text = self.page(steer="The steering group should look first at Finance, where use is stalling.")
        self.assertEqual(pack_v2.check_pack(text, c)[0], [])

    def test_number_typed_into_the_top_finding_is_caught(self):
        c, text = self.page()
        bad = text.replace("Worry may be linked", "Worry among 888 staff may be linked")
        self.assertIn("888", self.problems(bad, c))

    def test_number_typed_into_a_decision_is_caught(self):
        c, text = self.page()
        bad = text.replace("days overdue", "days overdue and 4321 more", 1)
        self.assertIn("4321", self.problems(bad, c))

    def test_displayed_fact_value_passes_but_a_changed_value_is_caught(self):
        c, text = self.page()
        self.assertIn("against a gap of 4.2 points.", text)
        self.assertEqual(pack_v2.check_pack(text, c)[0], [])
        self.assertIn("8.8", self.problems(text.replace("a gap of 4.2 points", "a gap of 8.8 points"), c))

    def test_a_fact_in_the_ledger_but_not_cited_is_not_allowed(self):
        c, text = self.page()
        self.assertIn("6.6", self.problems(text.replace("## Sources", "## Sources\nSee 6.6 points."), c))

    def test_number_in_a_licence_row_is_caught(self):
        c, text = self.page()
        self.assertIn("24948.5", self.problems(text.replace("24,948.00", "24,948.50", 1).replace(
            "24,948.50", "24948.5", 1), c))


class TestWording(Base):
    def test_worked_anywhere_fails(self):
        c, text = self.page()
        self.assertTrue(any("worked" in p for p in pack_v2.check_pack(text + "\nThe plan worked.\n", c)[0]))
        c2, text2 = self.page(steer="Look first at Finance, where the last plan worked and use is stalling.")
        self.assertTrue(any("worked" in p for p in pack_v2.check_pack(text2, c2)[0]))

    def test_each_badge_phrase_fails(self):
        c, text = self.page()
        for phrase in ("review passed", "Passed review", "reviewed and passed", "Reviewer: pass",
                       "verdict: PASS", "quality assured", "checked by the reviewer"):
            with self.subTest(phrase=phrase):
                self.assertTrue(any("badge" in p for p in pack_v2.check_pack(text + "\n" + phrase + "\n", c)[0]))

    def test_citation_triage_and_vendor_phrases_fail(self):
        c, text = self.page()
        for phrase in ("Smith et al. found it", "Triage mismatch flags", "vendor terms check", "arXiv"):
            with self.subTest(phrase=phrase):
                self.assertNotEqual(pack_v2.check_pack(text + "\n" + phrase + "\n", c)[0], [])

    def test_dash_characters_fail(self):
        c, text = self.page()
        for ch in (chr(0x2014), chr(0x2013)):
            self.assertTrue(any("dash" in p for p in pack_v2.check_pack(text + f"\na {ch} b\n", c)[0]))

    def test_word_limit(self):
        c, text = self.page()
        long = text + "\n" + " ".join(["word"] * pack_v2.MAX_WORDS_V2) + "\n"
        self.assertTrue(any("words" in p for p in pack_v2.check_pack(long, c)[0]))

    def test_missing_section_and_order(self):
        c, text = self.page()
        self.assertTrue(any("missing section '## Value'" in p
                            for p in pack_v2.check_pack(text.replace("## Value", "## Worth"), c)[0]))
        swapped = text.replace("## Adoption", "## TMP").replace("## Value", "## Adoption").replace("## TMP", "## Value")
        self.assertTrue(any("out of order" in p for p in pack_v2.check_pack(swapped, c)[0]))

    def test_check_steer(self):
        self.assertEqual(pack_v2.check_steer(
            "The steering group should look first at Finance, where use is stalling.", self.base_run), [])
        self.assertTrue(pack_v2.check_steer("Finance has 5 problems and the plan worked, so look there first.",
                                            self.base_run))

    def test_since_time_sense_allowed_reason_sense_blocked(self):
        # CAUSAL matches 'since' only as a reason, not as a time marker.
        for ok in ("Finance is stalling since week 15.", "Finance is stalling since March.",
                   "Finance is stalling since {F01}."):
            with self.subTest(ok=ok):
                self.assertIsNone(pack.CAUSAL.search(ok))
        for bad in ("Look at Finance first, since it is stalling.",
                    "Look at Finance first because it is stalling.",
                    "Finance is stalling as a result of the change."):
            with self.subTest(bad=bad):
                self.assertIsNotNone(pack.CAUSAL.search(bad))
                self.assertTrue(pack_v2.check_steer(bad, self.base_run))


class TestOutcomes(Base):
    def test_moved_and_did_not_move_render_exactly(self):
        for result in ("moved", "did not move"):
            with self.subTest(result=result):
                c, text = self.page(follow_ups=[follow_up_result(result)])
                self.assertIn(f"Result: {result}.", text)
                self.assertIn(follow_up.CAVEAT, text)
                self.assertIn("30.0% then 38.5%", text)
                self.assertIn("44.0% then 48.4%", text)
                self.assertEqual(pack_v2.check_pack(text, c)[0], [])

    def test_check_failed_plan_shows_no_plan_and_the_pack_passes(self):
        c, text = self.page(plan_result={"status": "check_failed", "plan_id": "", "approval_id": "", "reason": ""})
        self.assertIn(pack_v2.NO_PLAN + " - the draft plan failed its checks and was not submitted.", text)
        self.assertEqual(pack_v2.check_pack(text, c)[0], [])

    def test_submit_failed_and_not_run_show_the_reason(self):
        c, text = self.page(plan_result={"status": "submit_failed", "reason": "the approvals file was locked"})
        self.assertIn("No plan this week - the approvals file was locked", text)
        self.assertEqual(pack_v2.check_pack(text, c)[0], [])

    def test_passed_plan_line(self):
        _, text = self.page(plan_result={"status": "passed", "plan_id": "PLAN-0001", "approval_id": "APR-0002",
                                         "reason": ""})
        self.assertIn("Plan: PLAN-0001 submitted for A3 (APR-0002); status Pending. Messages stay Draft until A4.",
                      text)

    def test_failed_run_shows_not_available_and_the_pack_passes(self):
        outs = [outcome(), outcome(slot=2, menu_id="M4", slots={"use_case": "UC-004"}, status="timed_out",
                                   run_id=RUN_2)]
        c, text = self.page(outcomes=outs)
        self.assertIn("## " + pack_v2.SECTION_9, text)
        self.assertIn("- M4 UC-004: Not available this week (timed_out)", text)
        self.assertEqual(pack_v2.check_pack(text, c)[0], [])
        self.assertIn(RUN_2, text)

    def test_slot_one_unusable(self):
        c, text = self.page(outcomes=[outcome(status="failed")])
        self.assertIn("Not available this week (failed)", text)
        self.assertEqual(pack_v2.check_pack(text, c)[0], [])

    def test_figure_conflict_shows_both_values_and_the_fixed_string(self):
        o1 = outcome()
        o2 = outcome(slot=2, menu_id="M3", slots={"function": "Finance"}, run_id=RUN_2, hyps=[], facts=[
            fact("F1", "weekly_active_rate", "Finance", "weeks 23 to 26", 36.5, "%")])
        conflict = {"measure": "weekly_active_rate", "group": "Finance", "period": "weeks 23 to 26",
                    "values": [{"slot": 1, "run_id": RUN_1, "value": 34.0, "unit": "%"},
                               {"slot": 2, "run_id": RUN_2, "value": 36.5, "unit": "%"}]}
        c = self.ctx(outcomes=[o1, o2], hold=True)
        c["join"]["figure_conflicts"] = [conflict]
        c["join"]["hold"] = True
        text = pack_v2.render(c)
        self.assertIn(pack_v2.FIGURES_DISAGREE, text)
        self.assertIn("34.0%", text)
        self.assertIn("36.5%", text)
        self.assertIn(RUN_2, text)
        self.assertEqual(pack_v2.check_pack(text, c)[0], [])
        stripped = text.replace(pack_v2.FIGURES_DISAGREE, "Note")
        self.assertTrue(any("does not say" in p for p in pack_v2.check_pack(stripped, c)[0]))

    def test_interpretation_conflict_shows_both_sides(self):
        h2 = hyp(factor="Knowledge", about="Finance", statement="Training gaps may explain low use, with {F1}.",
                 ev_for=("F1",))
        o1 = outcome()
        o2 = outcome(slot=2, menu_id="M3", slots={"function": "Finance"}, run_id=RUN_2, hyps=[h2])
        sides = [{"slot": 1, "run_id": RUN_1, "menu_id": "M1", "factor": "Desire", "about": "Finance",
                  "support": "supported", "statement": hyp()["statement"]},
                 {"slot": 2, "run_id": RUN_2, "menu_id": "M3", "factor": "Knowledge", "about": "Finance",
                  "support": "supported", "statement": h2["statement"]}]
        c = self.ctx(outcomes=[o1, o2])
        c["join"]["interpretation_conflicts"] = [{"kind": "different leading factor", "about": "Finance",
                                                  "sides": sides}]
        text = pack_v2.render(c)
        self.assertIn("**" + pack_v2.DISAGREE + "**", text)
        self.assertIn("Desire", text)
        self.assertIn("Knowledge", text)
        self.assertIn("Training gaps may explain low use, with 34.0%. |", text)
        section = text.split("**" + pack_v2.DISAGREE + "**")[1].split("## How sure")[0]
        self.assertIn(f"| M1 {RUN_1} | Desire | Finance | supported | {pack_v2.SEE_TOP} |", section)
        self.assertEqual(text.count("Worry may be linked to low use in Finance"), 1)   # once, under Top finding
        self.assertLess(text.find("Worry may be linked"), text.find("## Adoption"))
        self.assertEqual(pack_v2.check_pack(text, c)[0], [])
        self.assertNotRegex(text.split("**" + pack_v2.DISAGREE + "**")[1].split("## How sure")[0],
                            r"(?i)\b(stronger|weaker|better|winner|preferred)\b")


# ---------------------------------------------------------------------------
# Gate 2: readable facts, bounded model text, v2 versions, the run 1 record
# ---------------------------------------------------------------------------

LONG = " ".join(["Worry may be part of it"] * 500)          # 3,000 words, no figure


class TestFactsAsShown(Base):
    FACTS = [fact("F1", "weekly active rate", "Finance", "weeks 23 to 26", 34.0, "%"),
             fact("F2", "theme rank: policy_unclear", "Finance / comments", "2026-11", 1, "rank"),
             fact("F3", "capability pass rate change", "Finance", "Baseline to Month6", 7, "points"),
             fact("F4", "stalling since week", "Finance", "weeks 23 to 26", 15, "week number"),
             fact("F5", "unverified claimed hours (not counted)", "UC-004", "as of 2026-11-29", 412, "hours"),
             fact("F6", "closed_date", "C-009", "as recorded", "2026-06-23", "date or text"),
             fact("F7", "pulse score change: Worry about AI and my job", "Finance", "2026-08 to 2026-11",
                  0.77, "points on a 1 to 5 scale"),
             fact("F8", "claimed_hours", "B-016", "as recorded", 43, "number")]

    def one(self, statement, ev_for=("F2",), ev_against=("F6",), settle="Ask the Finance lead."):
        h = hyp(statement=statement, ev_for=ev_for, ev_against=ev_against, settle=settle)
        o = outcome(hyps=[h], facts=copy.deepcopy(self.FACTS))
        c = self.ctx(outcomes=[o])
        ids = list(ev_for) + list(ev_against) + pack_v2.FACT_RX.findall(statement)
        c["join"]["top_finding"].update(evidence_for=ev_for[0] if ev_for else None,
                                        evidence_against=ev_against[0] if ev_against else None,
                                        fact_ids=ids)
        return c, pack_v2.render(c)

    def test_no_fact_id_and_no_doubled_unit(self):
        c, text = self.one("The theme may lead (rank {F2}), a rise of {F3} points since week {F4}, with "
                           "claimed hours of {F5} and {F8} sampled, at {F1}, a move of {F7} and a gap ({F3}).")
        self.assertIn("The theme may lead (rank 1), a rise of 7 points since week 15, with claimed hours "
                      "of 412 and 43 sampled, at 34.0%, a move of 0.77 points on a 1 to 5 scale and a gap "
                      "(7 points).", text)
        self.assertNotRegex(text, r"\[F\d+\]|\{F\d+\}")
        self.assertNotRegex(text, r"rank 1 rank|points points|week number|412 hours|43 number")
        self.assertEqual(pack_v2.check_pack(text, c)[0], [])

    def test_the_joins_inserted_form_gives_the_same_text(self):
        raw = "The theme may lead (rank {F2}), a rise of {F3} points since week {F4}."
        _, text = self.one(raw)
        c, _ = self.one(raw)
        c["join"]["top_finding"]["statement"] = ("The theme may lead (rank 1 rank [F2]), a rise of "
                                                 "7 points [F3] points since week 15 week number [F4].")
        self.assertEqual(pack_v2.render(c), text)
        self.assertIn("(rank 1), a rise of 7 points since week 15.", text)

    def test_a_week_number_alone_reads_as_a_week(self):
        _, text = self.one("The stall may date from {F4}.")
        self.assertIn("The stall may date from week 15.", text)

    def test_evidence_lines_name_the_measure_group_and_period(self):
        c, text = self.one("The theme may lead (rank {F2}).")
        self.assertIn("Strongest evidence for: theme rank: policy_unclear, Finance / comments, 2026-11 = 1 rank\n",
                      text)
        self.assertIn("Strongest evidence against: closed_date, C-009, as recorded = 2026-06-23\n", text)
        self.assertEqual(pack_v2.check_pack(text, c)[0], [])

    def test_a_changed_value_or_period_in_an_evidence_line_is_caught(self):
        c, text = self.one("Use may be low at {F1}.", ev_for=("F1",), ev_against=())
        line = "Strongest evidence for: weekly active rate, Finance, weeks 23 to 26 = 34.0%"
        self.assertIn(line, text)
        self.assertIn("Strongest evidence against: none found", text)
        self.assertEqual(pack_v2.check_pack(text, c)[0], [])
        for old, new, figure in (("= 34.0%", "= 43.7%", "43.7"), ("weeks 23 to 26 =", "weeks 23 to 77 =", "77")):
            bad = text.replace(line, line.replace(old, new))
            self.assertNotEqual(bad, text)
            self.assertIn(figure, "; ".join(pack_v2.check_pack(bad, c)[0]))

    def test_a_label_digit_is_allowed_only_for_the_evidence_facts_shown(self):
        c, text = self.one("Use may be low at {F1}.", ev_for=("F1",), ev_against=())
        allowed = pack_v2.allowed_numbers(c)
        self.assertNotIn(Decimal("0.77"), allowed)                 # F7 is in the ledger but not cited
        c2, _ = self.one("Worry may have moved by {F7}.", ev_for=("F7",), ev_against=())
        self.assertTrue({Decimal("0.77"), Decimal(1), Decimal(5)} <= pack_v2.allowed_numbers(c2))

    def test_a_unit_that_holds_digits_does_not_block_the_page(self):
        o = outcome(hyps=[hyp(statement="Worry may have moved by {F1}.", ev_for=("F1",))],
                    facts=[fact("F1", "pulse score change: worry", "Finance", "month to month", 0.77,
                                "points on a 1 to 5 scale"),
                           fact("F2", "gap_to_rest", "Finance", "weeks 23 to 26", 4.2, "points")])
        c = self.ctx(outcomes=[o])
        c["join"]["top_finding"]["fact_ids"] = ["F1"]
        text = pack_v2.render(c)
        self.assertIn("moved by 0.77 points on a 1 to 5 scale.", text)
        self.assertEqual(pack_v2.check_pack(text, c)[0], [])


class TestBoundedText(Base):
    def test_a_long_statement_is_cut_with_a_visible_marker(self):
        o = outcome(hyps=[hyp(statement=LONG, settle=LONG)])
        c = self.ctx(outcomes=[o])
        text = pack_v2.render(c)
        lines = {l.split(":")[0]: l for l in text.split("\n") if l.startswith(("Possible", "What would"))}
        lim = pack_v2.LEVELS[0]
        for key, limit in (("Possible explanation (not a cause)", lim["statement"]),
                           ("What would settle it", lim["settle"])):
            body = lines[key].split(": ", 1)[1]
            self.assertTrue(body.endswith(pack_v2.CUT_MARK), body[-60:])
            self.assertEqual(pack._words(body[:-len(pack_v2.CUT_MARK)]), limit)
        self.assertEqual(pack_v2.check_pack(text, c)[0], [])

    def test_a_short_statement_is_not_cut(self):
        _, text = self.page()
        self.assertNotIn("[cut", text)

    def test_cut_counts_words_as_the_page_limit_does(self):
        tricky = "a/b/c/d/e/f/g/h/i/j may,be;one:two(three)four"
        cut = pack_v2._cut(tricky, 4)
        self.assertEqual(pack._words(cut[:-len(pack_v2.CUT_MARK)]), 4)
        self.assertEqual(pack_v2._cut(tricky, pack._words(tricky)), tricky)

    def test_a_long_no_finding_reason_is_cut(self):
        o = outcome(hyps=[])
        c = self.ctx(outcomes=[o])
        c["join"]["top_finding"] = {"slot": 1, "run_id": RUN_1, "status": "complete", "no_finding_reason": LONG}
        text = pack_v2.render(c)
        self.assertIn(pack_v2.CUT_MARK, text)
        self.assertEqual(pack_v2.check_pack(text, c)[0], [])

    def conflict_ctx(self, n_conflicts, statement=LONG):
        outs = [outcome(hyps=[hyp(statement=statement, settle=statement)])]
        for slot, (menu, run) in enumerate((("M3", RUN_2), ("M4", "RUN-cccccccccccc"), ("M5", "RUN-dddddddddddd")),
                                           start=2):
            outs.append(outcome(slot=slot, menu_id=menu, run_id=run, hyps=[hyp(statement=statement)]))
        side = lambda o, support: {"slot": o["slot"], "run_id": o["run_id"], "menu_id": o["menu_id"],
                                   "factor": "policy or permission unclear",
                                   "about": "Business Development and Marketing", "support": support,
                                   "statement": statement}
        pairs = [(a, b) for a in range(4) for b in range(a + 1, 4)][:n_conflicts]
        c = self.ctx(outcomes=outs, steer="Look first at Finance, where use is stalling, and then at the "
                                           "open conditions that are overdue.")
        c["join"]["interpretation_conflicts"] = [
            {"kind": "supported in one run, not supported in another",
             "about": "Business Development and Marketing", "factor": "policy or permission unclear",
             "sides": [side(outs[a], "supported"), side(outs[b], "not_supported")]} for a, b in pairs]
        return c

    def test_wordy_investigators_cannot_push_the_page_over_the_limit(self):
        """Every statement 3,000 words, six disagreements, a full steer: the page still passes."""
        c = self.conflict_ctx(6)
        text = pack_v2.render(c)
        self.assertLessEqual(pack._words(text), pack_v2.MAX_WORDS_V2)
        self.assertEqual(pack_v2.check_pack(text, c)[0], [])
        self.assertIn(pack_v2.MORE_DISAGREEMENTS, text)
        self.assertIn("**" + pack_v2.DISAGREE + "**", text)
        loosest = pack_v2._render(c, pack_v2.LEVELS[0])
        self.assertGreater(pack._words(loosest), pack_v2.MAX_WORDS_V2)      # so a tighter level was needed
        self.assertEqual(text, next(t for t in (pack_v2._render(c, lim) for lim in pack_v2.LEVELS)
                                    if pack._words(t) <= pack_v2.MAX_WORDS_V2))

    def test_every_side_gets_the_same_cut_and_no_side_is_dropped_from_a_shown_disagreement(self):
        c = self.conflict_ctx(1)
        for lim in pack_v2.LEVELS:
            text = pack_v2._render(c, lim)
            section = text.split("**" + pack_v2.DISAGREE + "**")[1].split("## How sure")[0]
            rows = [l for l in section.split("\n") if l.startswith("| M")]
            self.assertEqual(len(rows), 2, lim)
            cells = [r.strip("|").split("|") for r in rows]
            self.assertEqual({len(x) for x in cells}, {5 if lim["side"] else 4})
            if lim["side"]:
                self.assertEqual(cells[0][4], cells[1][4])            # the same text, cut at the same word
                self.assertEqual(pack._words(cells[0][4].replace(pack_v2.CUT_MARK, "")), lim["side"])
            else:
                self.assertIn(pack_v2.SIDES_LEFT_OUT, section)
            self.assertNotIn(pack_v2.MORE_DISAGREEMENTS, section)

    def test_wording_the_page_never_carries_is_withheld_and_does_not_block_the_pack(self):
        for bad in ("The last plan may not have worked in Finance.", "The vendor terms may have changed.",
                    "Smith et al. suggest worry may matter."):
            with self.subTest(bad=bad):
                o1 = outcome(hyps=[hyp(statement=bad, settle=bad)])
                o2 = outcome(slot=2, menu_id="M3", run_id=RUN_2, hyps=[hyp(statement=bad, support="not_supported")])
                c = self.ctx(outcomes=[o1, o2])
                c["join"]["interpretation_conflicts"] = [{
                    "kind": "supported in one run, not supported in another", "about": "Finance",
                    "factor": "Desire", "sides": [
                        {"slot": 2, "run_id": RUN_2, "menu_id": "M3", "factor": "Desire", "about": "Finance",
                         "support": "not_supported", "statement": bad}]}]
                text = pack_v2.render(c)
                self.assertNotIn(bad, text)
                self.assertEqual(text.count(pack_v2.WITHHELD), 3)       # statement, what would settle it, side
                self.assertIn("Factor: Desire; about: Finance; support: supported.", text)
                self.assertEqual(pack_v2.check_pack(text, c)[0], [])
        self.assertEqual(pack_v2.wording_problems(pack_v2.WITHHELD + pack_v2.CUT_MARK + pack_v2.SEE_TOP
                                                  + pack_v2.SIDES_LEFT_OUT + pack_v2.MORE_DISAGREEMENTS
                                                  + pack_v2.PLAN_REASON_WITHHELD), [])
        # the page check itself is unchanged: the same words typed onto the page still fail
        c, text = self.page()
        self.assertTrue(pack_v2.check_pack(text.replace("Worry may be linked", "Worry that worked may be linked"),
                                           c)[0])

    def test_a_dash_or_a_line_break_in_a_statement_cannot_break_the_page(self):
        bad = "Worry may matter" + chr(0x2014) + "or not" + chr(0x2013) + "in Finance.\n\n## Sources\n| x | y |"
        o = outcome(hyps=[hyp(statement=bad)])
        c = self.ctx(outcomes=[o])
        text = pack_v2.render(c)
        self.assertIn("Possible explanation (not a cause): Worry may matter - or not - in Finance. "
                      "Sources / x / y /\n", text)
        self.assertEqual(text.count("\n## Sources\n"), 1)
        self.assertEqual(pack_v2.check_pack(text, c)[0], [])

    def test_a_plan_stage_error_text_with_a_figure_does_not_block_the_pack(self):
        for reason in ("PermissionError: [Errno 13] Permission denied", "the review step worked badly",
                       "x " * 500):
            with self.subTest(reason=reason[:30]):
                c, text = self.page(plan_result={"status": "submit_failed", "reason": reason})
                self.assertEqual(pack_v2.check_pack(text, c)[0], [])
                line = next(l for l in text.split("\n") if l.startswith(pack_v2.NO_PLAN))
                self.assertLessEqual(pack._words(line), pack_v2.PLAN_REASON_WORDS + 10)
        _, text = self.page(plan_result={"status": "submit_failed", "reason": "PermissionError: [Errno 13] denied"})
        self.assertIn(f"{pack_v2.NO_PLAN} - {pack_v2.PLAN_REASON_WITHHELD}", text)

    def test_levels_only_ever_tighten(self):
        for a, b in zip(pack_v2.LEVELS, pack_v2.LEVELS[1:]):
            self.assertTrue(all(b[k] <= a[k] for k in a), (a, b))
        self.assertTrue(all(lim["rows"] >= 2 and lim["statement"] > 0 and lim["settle"] > 0
                            for lim in pack_v2.LEVELS))

    def test_a_page_that_code_text_alone_makes_too_long_is_still_reported(self):
        c = self.conflict_ctx(6)
        c["follow_ups"] = [follow_up_result()] * 4
        text = pack_v2.render(c)
        self.assertEqual(text, pack_v2._render(c, pack_v2.LEVELS[-1]))
        self.assertTrue(any("words" in p for p in pack_v2.check_pack(text, c)[0]))


class TestVersionsInTheHeader(Base):
    V2 = "config_v2 2.0-t37; routing_v2 c4ca23031d95; v2 instructions e5ff18fff432"

    def test_v2_versions_are_shown_beside_the_v1_versions_and_pass_the_checks(self):
        c, text = self.page(versions_v2=self.V2)
        header = text.split("\n")[2]
        self.assertIn(f"Versions: {self.base_run['versions']} | v2: {self.V2}", header)
        self.assertEqual(pack_v2.check_pack(text, c)[0], [])

    def test_no_v2_versions_given_leaves_the_header_as_it_was(self):
        _, text = self.page()
        self.assertTrue(text.split("\n")[2].endswith(f"Versions: {self.base_run['versions']}"))

    def test_a_changed_version_on_the_page_is_caught(self):
        c, text = self.page(versions_v2=self.V2)
        self.assertIn("7.3", "; ".join(pack_v2.check_pack(text.replace("config_v2 2.0-t37", "config_v2 7.3-t37"), c)[0]))


class TestRunOneRecord(unittest.TestCase):
    """Agent-session run 1 (RUN-ccfe28086790), re-rendered from its saved record with no model:
    tests/fixtures/t37_run1 holds copies of its pack_run.json and its base run file."""

    @classmethod
    def setUpClass(cls):
        import json
        from core import wave
        d = PROJECT / "tests" / "fixtures" / "t37_run1"
        cls.rec = json.loads((d / "pack_run.json").read_text(encoding="utf-8"))
        cls.base = json.loads((d / "base_run.json").read_text(encoding="utf-8"))
        cls.new_join = wave.join(cls.rec["outcomes"])

    def ctx(self, join):
        r = self.rec
        return {"pack_run_id": r["pack_run_id"], "week": r["week"], "base_run": self.base,
                "decisions": r["decisions"], "outcomes": r["outcomes"], "join": join,
                "follow_ups": r["follow_ups"], "plan_result": r["plan_result"], "licence": r["licence"],
                "steer": r["steer"], "labels_origin": r["labels_origin"], "hold": bool(join["hold"]),
                "versions_v2": r["versions"]}

    def test_the_record_is_run_one(self):
        self.assertEqual((self.rec["pack_run_id"], self.rec["base_run_id"], self.base["run_id"]),
                         ("RUN-ccfe28086790", "RUN-9ef0ba4a509f", "RUN-9ef0ba4a509f"))
        self.assertEqual(self.rec["words"], 1089)                  # the page as first built

    def test_both_joins_render_with_no_problem_no_unmatched_figure_and_under_the_limit(self):
        for name, join in (("saved join", self.rec["join"]), ("join by the amended rules", self.new_join)):
            with self.subTest(join=name):
                c = self.ctx(join)
                text = pack_v2.render(c)
                problems, figures = pack_v2.check_pack(text, c)
                self.assertEqual(problems, [])
                self.assertGreater(figures, 60)
                self.assertEqual(sorted(pack.numbers_in(pack_v2.TIER_LABEL_RX.sub(" ", text))
                                        - pack_v2.allowed_numbers(c)), [])
                self.assertLessEqual(pack._words(text), pack_v2.MAX_WORDS_V2)
                self.assertNotRegex(text, r"\[F\d+\]|\{F\d+\}")
                self.assertNotRegex(text, r"rank 1 rank|points points|week number|1 rank \[")
                self.assertIn("config_v2 2.0-t37; routing_v2 398d19730ae6; v2 instructions e5ff18fff432",
                              text.split("\n")[2])

    def test_the_top_finding_reads_plainly(self):
        text = pack_v2.render(self.ctx(self.new_join))
        self.assertIn("Possible explanation (not a cause): Unclear policy or permission may be the most common "
                      "theme in Finance comments (rank 1), which could be holding back use while the weekly "
                      "active rate sits at 34.0% against a target of 50%.\n", text)
        self.assertIn("Strongest evidence for: theme rank: policy_unclear, Finance / comments, 2026-11 = 1 rank\n",
                      text)
        self.assertIn("Strongest evidence against: closed_date, C-009, as recorded = 2026-06-23\n", text)

    def test_m1_and_m3_for_finance_no_longer_count_as_a_disagreement(self):
        old = [(c["kind"], [s["menu_id"] for s in c["sides"]]) for c in self.rec["join"]["interpretation_conflicts"]]
        self.assertEqual(old, [("different leading factor", ["M1", "M3"])])
        new = [(c["kind"], c.get("factor"), c["about"], [(s["menu_id"], s["support"]) for s in c["sides"]])
               for c in self.new_join["interpretation_conflicts"]]
        self.assertEqual(new, [("supported in one run, not supported in another", "benefit evidence", "UC-004",
                                [("M4", "not_supported"), ("M5", "supported")])])

    def test_the_saved_join_does_not_repeat_the_top_finding_statement(self):
        text = pack_v2.render(self.ctx(self.rec["join"]))
        self.assertEqual(text.count("Unclear policy or permission may be the most common theme"), 1)
        self.assertIn(f"| M1 RUN-6f2ce02c9ef6 | policy or permission unclear | Finance | supported | "
                      f"{pack_v2.SEE_TOP} |", text)
        self.assertIn("a rise of 7 points, so skills may be improving while usage still falls (-5.4 points)", text)
        self.assertIn("a stall that began in week 15.", text)

    def test_wordy_investigators_on_the_run_one_base_stay_within_the_limit(self):
        import copy as _copy
        from core import wave
        outs = _copy.deepcopy(self.rec["outcomes"])
        long_fact = {"id": "F900", "measure": "pulse score change: Feel safe to say AI is not working",
                     "group": "Business Development and Marketing / role_level: Senior Manager",
                     "period": "2026-08 to 2026-11", "value": -0.58, "unit": "points on a 1 to 5 scale",
                     "source": "stub", "call": "stub"}
        for o in outs:
            o["facts"].append(dict(long_fact))
            for h in o["report"]["hypotheses"]:
                h["statement"] = h["would_settle"] = LONG
            first = o["report"]["hypotheses"][0]
            first.update(support="supported", evidence_for=["F900"], evidence_against=["F900"])
        join = wave.join(outs)
        side = lambda o, support: {"slot": o["slot"], "run_id": o["run_id"], "menu_id": o["menu_id"],
                                   "factor": "policy or permission unclear",
                                   "about": "Business Development and Marketing", "support": support,
                                   "statement": LONG}
        join["interpretation_conflicts"] = [
            {"kind": wave.KIND_C, "about": "Business Development and Marketing",
             "factor": "policy or permission unclear", "sides": [side(outs[a], "supported"),
                                                                 side(outs[b], "not_supported")]}
            for a in range(4) for b in range(a + 1, 4)]
        c = dict(self.ctx(join), outcomes=outs, steer=" ".join(["look"] * pack.STEER_WORDS[1]))
        text = pack_v2.render(c)
        self.assertLessEqual(pack._words(text), pack_v2.MAX_WORDS_V2)
        self.assertEqual(text, pack_v2._render(c, pack_v2.LEVELS[-1]))       # the tightest level was needed
        self.assertEqual([p for p in pack_v2.check_pack(text, c)[0] if not p.startswith("steer:")], [])


if __name__ == "__main__":
    unittest.main()
