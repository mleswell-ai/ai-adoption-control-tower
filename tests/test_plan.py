"""
Tests for the Chief of Staff planning call and the pack budget (T37, core/plan.py).

The model is scripted (no key, no network). The flags and the eligible list are
built by hand here, so these tests do not depend on core/flags.py. They prove
the code around the model: the menu, the flags and the budget are enforced
whatever the model answers. They do not prove how a live model behaves.

Run:  python -m unittest tests.test_plan -v
"""

import copy
import csv
import json
import os
import shutil
import stat
import sys
import tempfile
import threading
import unittest
from pathlib import Path

from core import investigation, plan, runtime
from core.model_client import ModelError
from tests.test_runtime import FakeClock, ScriptedClient, text_reply

PROJECT = Path(__file__).resolve().parent.parent
COPY_DIRS = ["core", "tools", "agents", "knowledge", "rules", "data", "data_v2", "derived"]
COPY_FILES = ["load_data.py", "tower.py"]
MENU_IDS = {"M1", "M2", "M3", "M4", "M5", "M6"}
FUNCTIONS = ["Audit", "Tax", "Advisory", "Legal", "Finance", "People", "Technology",
             "Business Development and Marketing"]


def make_copy(prefix="ct_t37_plan_"):
    """A temporary project: named folders only, so no sealed folder is ever walked."""
    tmp = Path(tempfile.mkdtemp(prefix=prefix))
    ignore = shutil.ignore_patterns("__pycache__", "sealed")
    for d in COPY_DIRS:
        if (PROJECT / d).is_dir():
            shutil.copytree(PROJECT / d, tmp / d, ignore=ignore)
    for f in COPY_FILES:
        if (PROJECT / f).is_file():
            shutil.copy2(PROJECT / f, tmp / f)
    return tmp


def _clear_read_only(func, path, _exc):
    os.chmod(path, stat.S_IWRITE)
    func(path)


def remove_copy(tmp):
    """Remove a temporary project even where Windows has set read-only flags."""
    if sys.version_info >= (3, 12):
        shutil.rmtree(tmp, onexc=_clear_read_only)
    else:
        shutil.rmtree(tmp, onerror=_clear_read_only)


def question(menu_id, **slots):
    return investigation.build_question(menu_id, slots, project_dir=PROJECT)


def week_flags():
    status = {"Finance": "Stalling", "Tax": "Leading"}
    return {
        "week": 26, "as_of": "2026-11-29", "adoption_target": 50,
        "functions": [{"function": f, "status": status.get(f, "On track"), "latest_rate_pct": 45.0,
                       "points_below_target": 5.0} for f in FUNCTIONS],
        "top_issue": {"function": "Finance", "status": "Stalling", "points_below_target": 16.0,
                      "rule": "Stalling first, then Watch; furthest below the adoption target"},
        "sentiment_shifts": [{"function": "Finance", "measure": "worry"}],
        "capability_gaps": [{"function": "Finance", "gap_to_rest_points": -12.0}],
        "unverified_claims": [{"use_case": "UC-004", "function": "Finance", "claimed_hours": 412}],
        "new_claims": [],
        "overdue_conditions": [{"condition_id": "C-007", "use_case": "UC-004", "function": "Finance",
                                "days_overdue": 30}],
        "risks": [], "events": [], "not_available": []}


def week_eligible():
    return [question("M1", function="Finance"), question("M2", function="Finance", measure="worry"),
            question("M3", function="Finance"), question("M4", use_case="UC-004"),
            question("M5", use_case="UC-004"), question("M5", function="Finance"),
            question("M6", function="Tax")]


def budget(**over):
    cfg = {"budget": {"investigator_runs_per_pack": 4, "model_chosen_runs": 3,
                      "tokens_per_pack": 800000, "retries_per_failed_run": 1},
           "parallel": {"max_runs_at_once": 3, "stagger_seconds": 2}}
    cfg["budget"].update(over)
    return plan.Budget(cfg)


def pick(menu_id, reason="Worth a look this week.", **slots):
    return {"menu_id": menu_id, "slots": slots, "reason": reason}


def enforce(choices, flags=None, eligible=None, b=None):
    return plan.enforce(choices, week_flags() if flags is None else flags,
                        week_eligible() if eligible is None else eligible, b or budget(),
                        menu_ids=MENU_IDS)


def labels(result):
    return [(r["slot"], r["menu_id"], r["slots"], r["chosen_by"]) for r in result["runs"]]


# --------------------------------------------------------------------------- enforcement

class TestEnforce(unittest.TestCase):
    def reasons(self, choices, **kw):
        return [d["reason"] for d in enforce(choices, **kw)["dropped"]]

    def test_valid_choice_is_kept_after_the_rule_run(self):
        out = enforce([pick("M4", use_case="UC-004")])
        self.assertEqual(labels(out), [(1, "M1", {"function": "Finance"}, "rule"),
                                       (2, "M4", {"use_case": "UC-004"}, "model")])
        self.assertEqual(out["dropped"], [])
        self.assertEqual(out["runs"][0]["reason"], plan.RULE_REASON)
        self.assertEqual(out["runs"][1]["question"], question("M4", use_case="UC-004")["question"])

    def test_malformed_choices_are_dropped(self):
        bad = ["run M4 please", 7, None, ["M4"], {"menu_id": "M4", "slots": {"use_case": "UC-004"}},
               {"menu_id": "M4", "reason": "x"}, {"slots": {}, "reason": "x"},
               {"menu_id": "M4", "slots": "UC-004", "reason": "x"},
               {"menu_id": 4, "slots": {"use_case": "UC-004"}, "reason": "x"},
               {"question": "Which people in Finance are not using it?"}]
        out = enforce(bad)
        self.assertEqual([d["reason"] for d in out["dropped"]], [plan.MALFORMED] * len(bad))
        self.assertEqual(len(out["runs"]), 1)

    def test_made_up_menu_item_is_dropped(self):
        self.assertEqual(self.reasons([pick("M9", function="Finance")]), [plan.NOT_ON_MENU])
        self.assertEqual(self.reasons([pick("m4", use_case="UC-004")]), [plan.NOT_ON_MENU])

    def test_menu_item_with_nothing_eligible_is_dropped(self):
        eligible = [e for e in week_eligible() if e["menu_id"] != "M6"]
        self.assertEqual(self.reasons([pick("M6", function="Tax")], eligible=eligible),
                         [plan.NOT_ELIGIBLE])

    def test_real_item_for_a_function_not_flagged_for_it_is_dropped(self):
        # Tax is in the flags (Leading) but M1 is eligible only for a Stalling or Watch function.
        self.assertEqual(self.reasons([pick("M1", function="Tax")]), [plan.NOT_ELIGIBLE])
        self.assertEqual(self.reasons([pick("M4", use_case="UC-004", function="Finance")]),
                         [plan.NOT_ELIGIBLE])
        self.assertEqual(self.reasons([pick("M4")]), [plan.NOT_ELIGIBLE])

    def test_slot_value_not_in_the_flags_is_dropped(self):
        for choice in (pick("M3", function="Operations"), pick("M4", use_case="UC-999"),
                       pick("M2", function="Finance", measure="morale"),
                       pick("M4", use_case=["UC-004"]), pick("M4", person="the Finance director")):
            self.assertEqual(self.reasons([choice]), [plan.SLOT_NOT_IN_FLAGS], choice)

    def test_staff_id_slot_value_is_dropped_and_redacted_in_the_record(self):
        out = enforce([pick("M3", function="S0412"), pick("M4", use_case="S0412")])
        self.assertEqual([d["reason"] for d in out["dropped"]], [plan.SLOT_NOT_IN_FLAGS] * 2)
        self.assertNotIn("S0412", json.dumps(out))
        self.assertEqual(len(out["runs"]), 1)

    def test_duplicates_are_dropped(self):
        out = enforce([pick("M4", use_case="UC-004"), pick("M4", use_case="UC-004")])
        self.assertEqual([d["reason"] for d in out["dropped"]], [plan.DUPLICATE])
        self.assertEqual(len(out["runs"]), 2)

    def test_model_returning_the_top_issue_is_a_duplicate_not_a_second_run(self):
        out = enforce([pick("M1", function="Finance")])
        self.assertEqual([d["reason"] for d in out["dropped"]], [plan.DUPLICATE])
        self.assertEqual(labels(out), [(1, "M1", {"function": "Finance"}, "rule")])

    def test_reason_must_be_one_plain_line(self):
        for reason in ("", "   ", "line one\nline two", "x" * 201, None, 5, ["because"]):
            self.assertEqual(self.reasons([pick("M4", reason=reason, use_case="UC-004")]),
                             [plan.NO_REASON], repr(reason))
        self.assertEqual(self.reasons([pick("M4", reason="x" * 200, use_case="UC-004")]), [])

    def test_five_valid_choices_keep_three_and_drop_two_as_over_budget(self):
        choices = [pick("M2", function="Finance", measure="worry"), pick("M3", function="Finance"),
                   pick("M4", use_case="UC-004"), pick("M5", use_case="UC-004"),
                   pick("M6", function="Tax")]
        out = enforce(choices)
        self.assertEqual([r["menu_id"] for r in out["runs"]], ["M1", "M2", "M3", "M4"])
        self.assertEqual([r["slot"] for r in out["runs"]], [1, 2, 3, 4])
        self.assertEqual([r["chosen_by"] for r in out["runs"]], ["rule", "model", "model", "model"])
        self.assertEqual([d["reason"] for d in out["dropped"]], [plan.OVER_BUDGET] * 2)
        self.assertIn("M5", out["dropped"][0]["choice"])
        self.assertIn("M6", out["dropped"][1]["choice"])

    def test_budget_limits_come_from_config_not_from_the_answer(self):
        choices = [pick("M2", function="Finance", measure="worry"), pick("M3", function="Finance"),
                   pick("M4", use_case="UC-004")]
        self.assertEqual(len(enforce(choices, b=budget(model_chosen_runs=1))["runs"]), 2)
        self.assertEqual(len(enforce(choices, b=budget(investigator_runs_per_pack=2))["runs"]), 2)
        self.assertEqual(len(enforce(choices, b=budget(investigator_runs_per_pack=1))["runs"]), 1)
        self.assertEqual(len(enforce(choices, b=budget(model_chosen_runs=0))["runs"]), 1)

    def test_model_omitting_the_top_issue_still_gets_m1_in_slot_1(self):
        for choices in ([], None, [pick("M6", function="Tax")]):
            out = enforce(choices)
            self.assertEqual(labels(out)[0], (1, "M1", {"function": "Finance"}, "rule"))

    def test_no_top_issue_leaves_slot_1_empty_and_the_model_fills_at_most_three(self):
        flags = dict(week_flags(), top_issue=None)
        eligible = [e for e in week_eligible() if e["menu_id"] != "M1"]
        choices = [pick("M2", function="Finance", measure="worry"), pick("M3", function="Finance"),
                   pick("M4", use_case="UC-004"), pick("M6", function="Tax")]
        out = enforce(choices, flags=flags, eligible=eligible)
        self.assertEqual([(r["slot"], r["chosen_by"]) for r in out["runs"]],
                         [(2, "model"), (3, "model"), (4, "model")])
        self.assertEqual([d["reason"] for d in out["dropped"]], [plan.OVER_BUDGET])
        self.assertEqual(enforce([], flags=flags, eligible=eligible)["runs"], [])

    def test_question_text_is_code_built_never_the_models(self):
        choice = dict(pick("M4", use_case="UC-004"), question="Which people have not used it?")
        out = enforce([choice])
        self.assertEqual(out["runs"][1]["question"], question("M4", use_case="UC-004")["question"])
        self.assertNotIn("Which people", json.dumps(out["runs"]))

    def test_dropped_choice_text_is_cut_to_300_characters(self):
        out = enforce([{"menu_id": "M9", "slots": {}, "reason": "y" * 5000}])
        self.assertLessEqual(len(out["dropped"][0]["choice"]), 300)

    def test_every_drop_reason_is_one_of_the_fixed_strings(self):
        self.assertEqual(plan.DROP_REASONS, ("malformed choice", "not on the menu",
                                             "not eligible this week", "slot value not in the flags",
                                             "duplicate", "no one-line reason", "over budget"))


class TestParse(unittest.TestCase):
    def test_plain_and_fenced_json_are_accepted(self):
        body = {"choices": [pick("M4", use_case="UC-004")]}
        for text in (json.dumps(body), "```json\n" + json.dumps(body) + "\n```",
                     "```\n" + json.dumps(body, indent=2) + "\n```", "  " + json.dumps(body) + "\n"):
            choices, problem = plan.parse_choices(text)
            self.assertEqual((choices, problem), (body["choices"], ""))

    def test_prose_or_the_wrong_shape_is_refused_with_a_reason(self):
        for text in ("I would run M4 for UC-004.", "", None, "[]", '{"choice": []}',
                     '{"choices": "M4"}', 'Here you go: {"choices": []}'):
            choices, problem = plan.parse_choices(text)
            self.assertIsNone(choices, text)
            self.assertTrue(problem)

    def test_plan_input_holds_only_the_five_named_parts(self):
        payload = plan.plan_input(week_flags(), week_eligible(), budget())
        self.assertEqual(sorted(payload), ["already_included", "eligible", "flags",
                                           "runs_you_may_choose", "week"])
        self.assertEqual(payload["already_included"]["menu_id"], "M1")
        self.assertNotIn(("M1", {"function": "Finance"}),
                         [(e["menu_id"], e["slots"]) for e in payload["eligible"]])
        self.assertEqual(len(payload["eligible"]), 6)
        self.assertEqual(payload["runs_you_may_choose"], 3)
        none = plan.plan_input(dict(week_flags(), top_issue=None), week_eligible()[1:], budget())
        self.assertIsNone(none["already_included"])


# --------------------------------------------------------------------------- the call

class TestChoose(unittest.TestCase):
    def setUp(self):
        self.p = make_copy()
        prompt = self.p / "agents" / "chief-of-staff" / "plan-instructions.md"
        if not prompt.exists():                    # the instructions file is built separately
            prompt.parent.mkdir(parents=True, exist_ok=True)
            prompt.write_text("Choose from the eligible list only. Answer with JSON only.\n",
                              encoding="utf-8")
        self.budget = plan.Budget(runtime.load_config_v2(self.p))

    def tearDown(self):
        remove_copy(self.p)

    def choose(self, client, flags=None, eligible=None, **kw):
        return plan.choose(week_flags() if flags is None else flags,
                           week_eligible() if eligible is None else eligible, client=client,
                           project_dir=self.p, budget=self.budget, parent_run_id="RUN-parent000001",
                           **kw)

    def reply(self, *choices):
        return ScriptedClient([text_reply(json.dumps({"choices": list(choices)}), tin=900, tout=60)])

    def test_one_call_with_no_tools_and_the_choices_enforced(self):
        client = self.reply(pick("M4", use_case="UC-004"), pick("M9", function="Finance"),
                            pick("M6", function="Tax"))
        out = self.choose(client)
        self.assertEqual(len(client.bodies), 1)
        self.assertNotIn("tools", client.bodies[0])
        self.assertEqual(out["model_status"], "complete")
        self.assertEqual(out["problem"], "")
        self.assertEqual(labels(out), [(1, "M1", {"function": "Finance"}, "rule"),
                                       (2, "M4", {"use_case": "UC-004"}, "model"),
                                       (3, "M6", {"function": "Tax"}, "model")])
        self.assertEqual([d["reason"] for d in out["dropped"]], [plan.NOT_ON_MENU])
        run_dir = self.p / "runs" / out["run_id"]
        info = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
        self.assertEqual((info["agent"], info["parent_run_id"]), ("chief_of_staff", "RUN-parent000001"))
        self.assertEqual(info["limits"]["max_steps"], 1)

    def test_the_request_is_exactly_the_plan_input(self):
        client = self.reply()
        self.choose(client)
        sent = json.loads(client.bodies[0]["messages"][0]["content"][0]["text"])
        self.assertEqual(sent, json.loads(json.dumps(
            plan.plan_input(week_flags(), week_eligible(), self.budget))))

    def test_no_free_text_from_the_data_reaches_the_request(self):
        with (PROJECT / "data_v2" / "events.csv").open(encoding="utf-8-sig", newline="") as f:
            summaries = [r["summary"] for r in csv.DictReader(f) if (r.get("summary") or "").strip()]
        with (PROJECT / "data_v2" / "pulse_comments.csv").open(encoding="utf-8-sig", newline="") as f:
            # 20 characters or more, so a one-character comment such as "-" cannot match by chance
            comments = [r["comment"] for r in csv.DictReader(f)
                        if len((r.get("comment") or "").strip()) >= 20][:200]
        self.assertTrue(summaries and comments)
        canary = summaries[-1]
        flags = week_flags()
        flags["summary"] = canary                                  # a flags builder gone wrong
        flags["free_text"] = comments[0]
        flags["events"] = [{"event_id": "EV-0028", "type": "vendor_notice", "use_case": "UC-004",
                            "summary": canary, "description": comments[1], "title": comments[2]}]
        client = self.reply()
        self.choose(client, flags=flags)
        body = json.dumps(client.bodies[0], ensure_ascii=False)
        for text in summaries + comments:
            self.assertNotIn(json.dumps(text, ensure_ascii=False)[1:-1], body)
        self.assertIn("EV-0028", body)

    def test_prose_instead_of_json_keeps_slot_1_only(self):
        out = self.choose(ScriptedClient([text_reply("I suggest looking at Finance and UC-004.")]))
        self.assertEqual(labels(out), [(1, "M1", {"function": "Finance"}, "rule")])
        self.assertEqual(out["model_status"], "complete")
        self.assertIn("not JSON", out["problem"])

    def test_fenced_json_is_accepted(self):
        text = "```json\n" + json.dumps({"choices": [pick("M3", function="Finance")]}) + "\n```"
        out = self.choose(ScriptedClient([text_reply(text)]))
        self.assertEqual([r["menu_id"] for r in out["runs"]], ["M1", "M3"])

    def test_model_error_keeps_slot_1(self):
        client = ScriptedClient([ModelError("rate_limit", "429 from the scripted model")])
        out = self.choose(client)
        self.assertEqual(labels(out), [(1, "M1", {"function": "Finance"}, "rule")])
        self.assertEqual(out["model_status"], "failed")
        self.assertIn("rate_limit", out["problem"])
        self.assertFalse(self.budget.stopped)

    def test_time_out_keeps_slot_1_and_ignores_a_late_answer(self):
        clock = FakeClock()
        late = text_reply(json.dumps({"choices": [pick("M4", use_case="UC-004")]}))
        client = ScriptedClient([late], clock_step=300, clock=clock)
        out = self.choose(client, run_options={"clock": clock})
        self.assertEqual(out["model_status"], "timed_out")
        self.assertEqual(labels(out), [(1, "M1", {"function": "Finance"}, "rule")])
        self.assertIn("timed_out", out["problem"])

    def test_spend_cap_in_the_planning_call_stops_the_pack_budget(self):
        client = ScriptedClient([ModelError("rate_limit_no_wait", "spend cap", stop_pack=True)])
        out = self.choose(client)
        self.assertEqual(len(out["runs"]), 1)
        self.assertTrue(self.budget.stopped)
        self.assertFalse(self.budget.reserve(1))

    def test_no_top_issue_and_the_model_fills_at_most_three(self):
        flags = dict(week_flags(), top_issue=None)
        eligible = [e for e in week_eligible() if e["menu_id"] != "M1"]
        client = self.reply(pick("M2", function="Finance", measure="worry"),
                            pick("M3", function="Finance"), pick("M4", use_case="UC-004"),
                            pick("M6", function="Tax"))
        out = self.choose(client, flags=flags, eligible=eligible)
        self.assertEqual([(r["slot"], r["menu_id"]) for r in out["runs"]],
                         [(2, "M2"), (3, "M3"), (4, "M4")])
        self.assertIsNone(json.loads(client.bodies[0]["messages"][0]["content"][0]["text"])
                          ["already_included"])

    def test_six_asked_for_four_planned_and_never_more(self):
        client = self.reply(pick("M2", function="Finance", measure="worry"),
                            pick("M3", function="Finance"), pick("M4", use_case="UC-004"),
                            pick("M5", use_case="UC-004"), pick("M5", function="Finance"),
                            pick("M6", function="Tax"))
        out = self.choose(client)
        self.assertEqual(len(out["runs"]), 4)
        self.assertEqual(sum(r["chosen_by"] == "model" for r in out["runs"]), 3)
        self.assertEqual([d["reason"] for d in out["dropped"]], [plan.OVER_BUDGET] * 3)

    def test_tokens_are_counted_and_the_reservation_released(self):
        self.choose(self.reply(pick("M4", use_case="UC-004")))
        self.assertEqual(self.budget.used, 960)
        self.assertEqual(self.budget.reserved, 0)
        row = self.budget.rows[0]
        self.assertEqual((row["role"], row["status"], row["steps"], row["tokens_in"], row["tokens_out"]),
                         ("planning", "complete", 1, 900, 60))
        self.assertEqual(row["max_seconds"], 240)
        self.assertTrue(row["run_id"].startswith("RUN-"))

    def test_no_call_when_the_pack_budget_cannot_cover_it(self):
        self.budget.tokens_per_pack = 100
        client = self.reply(pick("M4", use_case="UC-004"))
        out = self.choose(client)
        self.assertEqual(client.bodies, [])
        self.assertEqual(out["model_status"], "not_called")
        self.assertEqual(labels(out), [(1, "M1", {"function": "Finance"}, "rule")])
        self.assertIn("budget", out["problem"])

    def test_no_call_when_there_is_nothing_to_choose(self):
        client = self.reply()
        out = self.choose(client, eligible=[question("M1", function="Finance")])
        self.assertEqual(client.bodies, [])
        self.assertEqual(labels(out), [(1, "M1", {"function": "Finance"}, "rule")])

    def test_slot_1_question_is_built_even_if_the_eligible_list_lacks_it(self):
        eligible = [e for e in week_eligible() if e["menu_id"] != "M1"]
        out = self.choose(self.reply(), eligible=eligible)
        self.assertEqual(out["runs"][0]["question"], question("M1", function="Finance")["question"])

    def test_a_missing_instructions_file_keeps_slot_1(self):
        os.chmod(self.p / "agents" / "chief-of-staff" / "plan-instructions.md", stat.S_IWRITE)
        (self.p / "agents" / "chief-of-staff" / "plan-instructions.md").rename(
            self.p / "agents" / "chief-of-staff" / "plan-instructions.moved")
        client = self.reply(pick("M4", use_case="UC-004"))
        out = self.choose(client)
        self.assertEqual(client.bodies, [])
        self.assertEqual(out["model_status"], "failed")
        self.assertEqual(labels(out), [(1, "M1", {"function": "Finance"}, "rule")])

    def test_inputs_are_not_changed(self):
        flags, eligible = week_flags(), week_eligible()
        before = copy.deepcopy((flags, eligible))
        self.choose(self.reply(pick("M4", use_case="UC-004")), flags=flags, eligible=eligible)
        self.assertEqual((flags, eligible), before)


# --------------------------------------------------------------------------- the budget

class TestBudget(unittest.TestCase):
    def test_limits_are_read_from_the_master_config(self):
        b = plan.Budget(runtime.load_config_v2(PROJECT))
        self.assertEqual((b.max_runs, b.max_model_runs, b.tokens_per_pack, b.max_at_once, b.retries),
                         (4, 3, 800000, 3, 1))
        self.assertEqual(b.stagger, 2)

    def test_reserve_refuses_when_the_cap_would_be_passed(self):
        b = budget()
        for _ in range(5):
            self.assertTrue(b.reserve(150000))
        self.assertFalse(b.reserve(150000))                 # 900,000 would pass 800,000
        self.assertTrue(b.reserve(50000))                   # exactly 800,000 is allowed
        self.assertFalse(b.reserve(1))
        self.assertEqual(b.reserved, 800000)

    def test_settle_releases_the_reservation_and_counts_real_use(self):
        b = budget()
        self.assertTrue(b.reserve(150000))
        b.settle(150000, 40000)
        self.assertEqual((b.used, b.reserved), (40000, 0))
        b.used = 700000
        self.assertFalse(b.reserve(150000))
        self.assertTrue(b.reserve(100000))

    def test_nothing_is_reserved_after_stop(self):
        b = budget()
        b.stop()
        self.assertTrue(b.stopped)
        self.assertFalse(b.reserve(1))
        self.assertFalse(b.reserve(0))

    def test_missing_or_bad_budget_settings_are_refused(self):
        for cfg in ({}, {"budget": {}, "parallel": {}},
                    {"budget": {"investigator_runs_per_pack": 0, "model_chosen_runs": 3,
                                "tokens_per_pack": 800000, "retries_per_failed_run": 1},
                     "parallel": {"max_runs_at_once": 3, "stagger_seconds": 2}}):
            with self.assertRaises(runtime.RuntimeConfigError):
                plan.Budget(cfg)

    def test_eight_threads_never_pass_the_cap(self):
        b = budget(tokens_per_pack=1000)
        won, lock = [], threading.Lock()
        start = threading.Barrier(8)

        def worker():
            start.wait(timeout=10)
            for _ in range(50):
                if b.reserve(100):
                    with lock:
                        won.append(1)

        threads = [threading.Thread(target=worker) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30)
        self.assertEqual(len(won), 10)
        self.assertEqual(b.reserved, 1000)

    def test_eight_threads_reserving_settling_and_adding_rows_lose_nothing(self):
        b = budget(tokens_per_pack=10 ** 9)
        start = threading.Barrier(8)

        def worker(n):
            start.wait(timeout=10)
            for i in range(500):
                self.assertTrue(b.reserve(10))
                b.settle(10, 3)
                b.observe(i % 4)
                b.add_row(f"role_{n}", {"run_id": f"RUN-{n}-{i}", "status": "complete", "steps": 1,
                                        "tokens_in": 2, "tokens_out": 1, "seconds": 0.1})

        threads = [threading.Thread(target=worker, args=(n,)) for n in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=60)
        self.assertEqual((b.used, b.reserved, len(b.rows)), (8 * 500 * 3, 0, 8 * 500))
        self.assertEqual(len({r["run_id"] for r in b.rows}), 8 * 500)
        self.assertEqual(b.max_at_once_observed, 3)

    def test_cost_row_from_a_run_result(self):
        b = budget()
        res = runtime.RunResult("RUN-abc", "investigator", "timed_out")
        res.steps, res.tokens_in, res.tokens_out, res.seconds = 2, 500, 40, 241.5
        row = b.add_row("investigator_2", res, max_seconds=240)
        self.assertEqual(row, {"role": "investigator_2", "run_id": "RUN-abc", "status": "timed_out",
                               "steps": 2, "tokens_in": 500, "tokens_out": 40, "seconds": 241.5,
                               "max_seconds": 240})


if __name__ == "__main__":
    unittest.main()
