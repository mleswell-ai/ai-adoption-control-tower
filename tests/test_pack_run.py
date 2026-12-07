"""
Tests for core/pack_run.py, core/incident.py and the v2 commands (T37, builder B5).

    python -m unittest tests.test_pack_run -v

Scripted model clients play every role (planning, Investigators, the plan stage, the steer sentence
and the Reviewer), one client per role. Every run happens in a throwaway copy of named folders only
(core, tools, agents, knowledge, rules, data, data_v2, derived, load_data.py, tower.py and the root
file data-dictionary.md), with approvals and the Decision Log reset to header-only and routing_v2
approved in that copy only. incident.record() and approvals.decide() are called only inside a copy.
No test uses a key or the network.

Standard-library Python only.
"""

import copy
import json
import os
import re
import shutil
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))

import load_data  # noqa: E402
from core import (approvals, change, decision_log, incident, pack, pack_run, pack_v2, plan, router_v2,  # noqa: E402
                  runtime, schema, wave)
from core.model_client import ModelError  # noqa: E402
from core.store import read_rows  # noqa: E402
from tests.test_change_v2 import CALLS, good_plan  # noqa: E402
from tests.test_review_submit import FAIL, PASS  # noqa: E402
from tests.test_runtime import ScriptedClient, text_reply  # noqa: E402
from tests.test_wave import fact, good_replies, hyp, report  # noqa: E402

COPY_DIRS = ("core", "tools", "agents", "knowledge", "rules", "data", "data_v2", "derived")
COPY_FILES = ("load_data.py", "tower.py", "data-dictionary.md")
GOOD_STEER = "The steering group should focus on Finance, where use is stalling and worry about jobs is rising."
PACK_FAIL_SENTENCE = "Not shared with anyone."
PACK_FAIL = json.dumps({
    "unsupported_claims": [PACK_FAIL_SENTENCE], "omitted_counter_evidence": [],
    "findings": [{"severity": "critical", "type": "unsupported claim", "sentence": PACK_FAIL_SENTENCE,
                  "evidence": "Test finding: the evidence says nothing about sharing."}],
    "verdict": "fail"})
CHOICES = json.dumps({"choices": [{"menu_id": "M6", "slots": {"function": "Tax"},
                                   "reason": "Tax is Leading, so its pattern is worth a look."}]})
TEMPLATE = {}


def _clear_readonly(func, path, _exc):
    os.chmod(path, stat.S_IWRITE)
    func(path)


def remove_tree(path):
    try:
        shutil.rmtree(path, onexc=_clear_readonly)
    except TypeError:                                   # Python before 3.12
        shutil.rmtree(path, onerror=_clear_readonly)


def setUpModule():
    tmp = Path(tempfile.mkdtemp(prefix="ct_pack_run_tpl_"))
    proj = tmp / "ct"
    proj.mkdir()
    for name in COPY_DIRS:
        shutil.copytree(PROJECT / name, proj / name, ignore=shutil.ignore_patterns("__pycache__"))
    for name in COPY_FILES:
        shutil.copy2(PROJECT / name, proj / name)
    for name, header in (("approvals.csv", load_data.column_names("approvals.csv")),
                         ("decision_log.csv", decision_log.COLUMNS)):
        (proj / "data" / name).write_text(",".join(header) + "\n", encoding="utf-8")
    cfg_path = proj / "data" / "config_v2.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    cfg["routing_v2_fingerprint"] = router_v2.fingerprint(proj)     # approved in this copy only
    cfg["parallel"]["stagger_seconds"] = 0                          # no real pause between launches
    cfg_path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    TEMPLATE["tmp"], TEMPLATE["proj"] = tmp, proj


def tearDownModule():
    remove_tree(TEMPLATE["tmp"])


def make_copy():
    tmp = Path(tempfile.mkdtemp(prefix="ct_pack_run_"))
    shutil.copytree(TEMPLATE["proj"], tmp / "ct")
    return tmp, tmp / "ct"


class Script:
    """role -> scripted client. A role with no script fails every call, as a dead model would."""

    def __init__(self, **roles):
        self.roles, self.made = roles, {}

    def __call__(self, role):
        client = self.roles.get(role)
        if client is None:
            client = ScriptedClient([ModelError("no_script", f"no script for {role}")] * 30)
        self.made[role] = client
        return client

    def bodies(self, role):
        return len(self.made[role].bodies) if role in self.made else 0


def plan_text(proj):
    return good_plan(change.build_pack("Finance", None, "", proj))


def happy(proj, **over):
    roles = {"planning": ScriptedClient([text_reply(CHOICES)]),
             "investigator_1": ScriptedClient(good_replies()),
             "investigator_2": ScriptedClient(good_replies()),
             "plan_change_enablement_1": ScriptedClient(CALLS + [text_reply(plan_text(proj))]),
             "plan_reviewer_1": ScriptedClient([text_reply(PASS)]),
             "pack_chief_of_staff_steer_1": ScriptedClient([text_reply(GOOD_STEER)]),
             "pack_reviewer_1": ScriptedClient([text_reply(PASS)])}
    roles.update(over)
    return Script(**roles)


def stub_investigate(values):
    """An investigate_fn giving each run one fact whose value depends on the run's menu item."""
    def fn(menu_id, slots, *, client, project_dir, data_root, parent_run_id, **kw):
        res = runtime.RunResult("RUN-stub" + menu_id.lower() + "0000"[:4], "investigator", "complete")
        res.steps, res.seconds, res.tokens_in, res.tokens_out = 2, 1.0, 1000, 100
        res.stop_reason = "end_turn"
        return {"status": "complete", "problems": [], "markdown": "", "run": res, "insufficient": [],
                "report": report(hyp(about="Finance")),
                "facts": [fact("F1", value=values[menu_id])],
                "question": {"menu_id": menu_id, "slots": slots, "question": "q"}}
    return fn


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp, self.p = make_copy()
        self.addCleanup(remove_tree, self.tmp)

    def run_pack(self, script, **kw):
        return pack_run.run_pack(26, clients=pack_run.RoleClients(script), project_dir=self.p, **kw)

    def log(self):
        return decision_log.read_log(self.p / "data" / "decision_log.csv")

    def approvals(self):
        return read_rows(self.p / "data" / "approvals.csv")

    def pending(self, kind):
        return [a for a in self.approvals() if a["approval_type"] == kind and a["status"] == "Pending"]


# --------------------------------------------------------------------------- the happy path

class TestHappyPath(Base):
    @classmethod
    def setUpClass(cls):
        cls.tmp, cls.p = make_copy()
        cls.script = happy(cls.p)
        with mock.patch.object(plan, "choose", wraps=plan.choose) as choose:
            cls.record = pack_run.run_pack(26, clients=pack_run.RoleClients(cls.script), project_dir=cls.p)
            cls.choose_calls = choose.call_count

    @classmethod
    def tearDownClass(cls):
        remove_tree(cls.tmp)

    def setUp(self):                                    # read-only tests share one run
        self.p = type(self).p

    def test_submitted_with_a5_and_a3_pending_and_the_frozen_file(self):
        r = self.record
        self.assertEqual(r["status"], "submitted", r.get("problems"))
        self.assertEqual(r["review"]["status"], "passed")
        self.assertEqual([a["item_ref"] for a in self.pending("A5")], [r["sp_id"]])
        self.assertEqual(len(self.pending("A3")), 1)
        self.assertEqual(r["plan_result"]["status"], "passed")
        frozen = self.p / "outputs" / "steering" / f"{r['sp_id']}.md"
        self.assertTrue(frozen.exists())
        text = frozen.read_text(encoding="utf-8")
        self.assertIn(f"# Steering pack {r['sp_id']} (DRAFT)", text)
        self.assertEqual(text.replace(f"# Steering pack {r['sp_id']} (DRAFT)", "# Steering pack (DRAFT)", 1),
                         r["pack_text"])

    def test_log_row_has_the_v1_shape_and_v1_functions_find_it(self):
        r = self.record
        rows = [x for x in self.log() if x["item_ref"] == r["sp_id"] and x["entry_type"] == "Recommendation"]
        self.assertEqual(len(rows), 1)
        ev = rows[0]["evidence"]
        self.assertRegex(ev, r"^pack fingerprint: [0-9a-f]{64}; run: RUN-[0-9a-f]{12}; ")
        self.assertIn(f"pack-v2 run: {r['pack_run_id']}; review: passed; provenance check: "
                      f"{r['figures_checked']} figures, 0 unmatched;", ev)
        fp, run_id = pack._submission_row(r["sp_id"], self.p)
        self.assertEqual(run_id, r["base_run_id"])
        self.assertEqual(pack.load_run(run_id, self.p)["run_id"], run_id)
        self.assertTrue(decision_log.verify_chain(self.p / "data" / "decision_log.csv")[0])

    def test_card_works_and_a_checkable_figure_is_found(self):
        apr = self.pending("A5")[0]
        card = pack_run.card(apr["approval_id"], self.p)
        self.assertEqual(card, approvals.card(apr["approval_id"], self.p))      # a pass adds nothing
        self.assertNotIn("REVIEW FAILED", card)
        self.assertIn("CHECK ONE FIGURE FIRST", card)
        text = (self.p / apr["item_file"]).read_text(encoding="utf-8")
        self.assertIsNotNone(pack.figure_to_check(apr, text))

    def test_the_reviewer_is_called_once_and_the_planning_call_once(self):
        self.assertEqual(self.script.bodies("pack_reviewer_1"), 1)
        self.assertEqual(self.script.bodies("pack_chief_of_staff_steer_1"), 1)
        self.assertNotIn("pack_reviewer_2", self.script.made)
        self.assertEqual(self.script.bodies("planning"), 1)
        self.assertEqual(self.choose_calls, 1)

    def test_the_reviewer_and_the_steer_have_different_clients(self):
        self.assertIsNot(self.script.made["pack_reviewer_1"], self.script.made["pack_chief_of_staff_steer_1"])

    def test_the_page_has_no_banned_wording_and_says_where_labels_come_from(self):
        text = self.record["pack_text"]
        self.assertEqual(pack_v2.wording_problems(text), [])
        self.assertIn(pack_v2.LABELS_PLANTED, text)
        for h in ("## Headline", "## Decisions needed this week", "## Top finding", "## Adoption", "## Value",
                  "## Proposed intervention", "## How sure are we", "## Sources"):
            self.assertIn(h, text)
        self.assertIn(GOOD_STEER, text)
        self.assertEqual(self.record["labels_origin"], "planted")

    def test_the_record_and_the_draft_are_saved(self):
        r = self.record
        folder = self.p / "runs" / r["pack_run_id"]
        saved = json.loads((folder / "pack_run.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["pack_sha256"], pack_run._sha(saved["pack_text"]))
        self.assertEqual((folder / "draft.md").read_text(encoding="utf-8"), saved["pack_text"])
        self.assertEqual(saved["mode"], "live")
        self.assertEqual(saved["limits"]["agents"]["investigator"]["max_seconds"], 240)
        self.assertEqual(len(saved["plan"]["runs"]), 2)                     # M1 by rule, M6 by the model
        self.assertEqual([x["chosen_by"] for x in saved["plan"]["runs"]], ["rule", "model"])

    def test_cost_rows_cover_every_model_run_and_the_totals_add_up(self):
        r = self.record
        cost = pack_run.cost_summary(r["pack_run_id"], project_dir=self.p)
        run_dirs = {d.name for d in (self.p / "runs").iterdir()
                    if d.is_dir() and (d / "summary.json").exists()}
        self.assertEqual({row["run_id"] for row in cost["rows"]}, run_dirs)
        self.assertEqual(len(cost["rows"]), len(run_dirs))
        roles = [row["role"] for row in cost["rows"]]
        for expected in ("planning", "investigator_1", "investigator_2", "plan_change_enablement_1",
                         "plan_reviewer_1", "pack_chief_of_staff_steer_1", "pack_reviewer_1"):
            self.assertIn(expected, roles)
        t = cost["totals"]
        self.assertEqual(t["tokens"], sum(x["tokens_in"] + x["tokens_out"] for x in cost["rows"]))
        self.assertEqual(t["tokens_per_pack"], 800000)
        self.assertEqual(t["runs_launched"], len(cost["rows"]))
        self.assertGreaterEqual(t["max_at_once_observed"], 1)
        self.assertTrue(all(row["max_seconds"] == 240 for row in cost["rows"]))
        self.assertTrue(any("tokens" in line.lower() for line in pack_run.format_cost(cost)))

    def test_every_log_row_is_written_by_a_known_writer_in_menu_order(self):
        r = self.record
        self.assertTrue(all(x["agent"] in schema.LOG_WRITERS for x in self.log()))
        routing = [x["recommendation"] for x in self.log()
                   if x["entry_type"] == "Routing" and x["item_ref"] == r["pack_run_id"]]
        self.assertEqual([x.split(":")[0] for x in routing], ["M1 Finance", "M6 Tax"])
        recs = [x for x in self.log() if x["item_ref"] == r["pack_run_id"] and x["entry_type"] == "Recommendation"]
        self.assertEqual(len(recs), 1)
        self.assertIn("slot 1 M1 Finance (rule", recs[0]["recommendation"])

    def test_a_second_run_from_the_same_base_is_refused_before_any_model_call(self):
        # a different copy state: the A5 is Pending in this project
        script = happy(self.p)
        again = pack_run.run_pack(26, clients=pack_run.RoleClients(script), project_dir=self.p)
        self.assertEqual(again["status"], "refused")
        self.assertIn("already waiting for A5", again["reason"])
        self.assertEqual(script.made, {})


class TestApprovalPath(Base):
    def test_decide_with_the_right_check_approves_in_the_copy(self):
        r = self.run_pack(happy(self.p))
        self.assertEqual(r["status"], "submitted")
        apr = self.pending("A5")[0]
        text = (self.p / apr["item_file"]).read_text(encoding="utf-8")
        fig = pack.figure_to_check(apr, text)
        approvals.decide(apr["approval_id"], "approve", apr["approver_name"],
                         "Read the whole pack and checked the stated figure in its source",
                         project_dir=self.p, checked=fig[1])
        self.assertEqual([a["status"] for a in self.approvals() if a["approval_id"] == apr["approval_id"]],
                         ["Approved"])


# --------------------------------------------------------------------------- review paths

class TestReviewPaths(Base):
    def test_fail_then_pass_gives_two_steer_runs_and_two_reviews(self):
        script = happy(self.p, pack_chief_of_staff_steer_2=ScriptedClient([text_reply(GOOD_STEER)]),
                       pack_reviewer_1=ScriptedClient([text_reply(PACK_FAIL)]),
                       pack_reviewer_2=ScriptedClient([text_reply(PASS)]))
        r = self.run_pack(script)
        self.assertEqual(r["status"], "submitted")
        self.assertEqual([script.bodies("pack_chief_of_staff_steer_1"), script.bodies("pack_chief_of_staff_steer_2")], [1, 1])
        self.assertEqual([script.bodies("pack_reviewer_1"), script.bodies("pack_reviewer_2")], [1, 1])
        self.assertEqual(r["review"]["verdicts"], ["fail", "pass"])
        self.assertNotIn("pack_reviewer_3", script.made)

    def test_fail_twice_is_submitted_review_failed_and_never_a_third_review(self):
        script = happy(self.p, pack_chief_of_staff_steer_2=ScriptedClient([text_reply(GOOD_STEER)]),
                       pack_reviewer_1=ScriptedClient([text_reply(PACK_FAIL)]),
                       pack_reviewer_2=ScriptedClient([text_reply(PACK_FAIL)]))
        r = self.run_pack(script)
        self.assertEqual(r["status"], "submitted_review_failed")
        self.assertEqual(r["review"]["verdicts"], ["fail", "fail"])
        self.assertNotIn("pack_reviewer_3", script.made)
        self.assertNotIn("pack_chief_of_staff_steer_3", script.made)
        apr = self.pending("A5")[0]
        card = pack_run.card(apr["approval_id"], self.p)
        self.assertTrue(card.startswith("REVIEW FAILED"))
        self.assertIn(f"- [critical] unsupported claim: {PACK_FAIL_SENTENCE}", card)
        self.assertIn("The programme lead decides at A5. Nothing has been approved or sent.", card)
        self.assertNotIn("REVIEW FAILED", r["pack_text"])
        self.assertNotIn("Test finding", r["pack_text"])
        frozen = (self.p / apr["item_file"]).read_text(encoding="utf-8")
        self.assertNotIn("REVIEW FAILED", frozen)
        self.assertIn("review: review_failed", [x for x in self.log() if x["item_ref"] == r["sp_id"]][0]["evidence"])

    def test_a_steer_with_a_figure_is_dropped_and_the_pack_still_builds(self):
        bad = "Finance is down 99 points this week so the steering group should look there first."
        script = happy(self.p, pack_chief_of_staff_steer_1=ScriptedClient([text_reply(bad)]))
        r = self.run_pack(script)
        self.assertEqual(r["status"], "submitted")
        self.assertEqual(r["steer"], "")
        self.assertIn("failed its checks", r["steer_history"][0]["dropped_because"])
        self.assertIn(f"Steer: {pack_v2.NOT_AVAILABLE}", r["pack_text"])
        # (a random run id on the page can hold the characters "99", so look for the figure and the words)
        self.assertNotIn(99, [int(n) for n in pack.numbers_in(r["pack_text"]) if n == n.to_integral_value()])
        self.assertNotIn("99 points", r["pack_text"])
        self.assertNotIn("Finance is down", r["pack_text"])

    def test_a_steer_call_that_fails_is_dropped_and_reported(self):
        script = happy(self.p, pack_chief_of_staff_steer_1=ScriptedClient([ModelError("rate_limit", "429")]))
        r = self.run_pack(script)
        self.assertEqual(r["status"], "submitted")
        self.assertEqual(r["steer_history"][0]["status"], "failed")
        self.assertIn("the steer call ended failed", r["steer_history"][0]["dropped_because"])

    def test_plan_stage_check_failed_shows_no_plan_this_week_and_the_pack_is_still_submitted(self):
        bare = plan_text(self.p).replace("[What has and has not been decided about Finance roles - sponsor "
                                         "to confirm in writing before this is sent]", "what AI is for")
        self.assertNotEqual(bare, plan_text(self.p))
        script = happy(self.p, plan_change_enablement_1=ScriptedClient(CALLS + [text_reply(bare)]),
                       plan_change_enablement_2=ScriptedClient(CALLS + [text_reply(bare)]))
        r = self.run_pack(script)
        self.assertEqual(r["plan_result"]["status"], "check_failed")
        self.assertEqual(r["status"], "submitted")
        self.assertIn("No plan this week", r["pack_text"])
        self.assertEqual(self.pending("A3"), [])
        self.assertTrue(r["plan_stage"]["record_path"].startswith("outputs/reviews/unsubmitted-"))

    def test_every_investigator_failing_shows_not_available_lines_and_the_pack_is_still_submitted(self):
        dead = lambda: ScriptedClient([ModelError("rate_limit", "429")] * 5)
        script = happy(self.p, investigator_1=dead(), investigator_2=dead(), investigator_1_retry=dead(),
                       investigator_2_retry=dead())
        r = self.run_pack(script)
        self.assertEqual(r["status"], "submitted")
        self.assertEqual([o["status"] for o in r["outcomes"]], ["failed", "failed"])
        self.assertEqual([len(o["attempts"]) for o in r["outcomes"]], [2, 2])      # one retry each
        self.assertIn("- M1 Finance: Not available this week (failed)", r["pack_text"])
        self.assertIn("- M6 Tax: Not available this week (failed)", r["pack_text"])
        self.assertTrue(decision_log.verify_chain(self.p / "data" / "decision_log.csv")[0])

    def test_a_blocked_pack_has_no_a5_and_submit_refuses(self):
        with mock.patch.object(pack_v2, "check_pack", return_value=(["forced problem"], 0)):
            r = self.run_pack(happy(self.p))
        self.assertEqual(r["status"], "blocked")
        self.assertEqual(r["problems"], ["forced problem"])
        self.assertEqual(self.pending("A5"), [])
        self.assertTrue((self.p / "runs" / r["pack_run_id"] / "draft.md").exists())
        with self.assertRaises(pack.PackError) as cm:
            pack_run.submit(r["pack_run_id"], project_dir=self.p)
        self.assertIn("blocked", str(cm.exception))
        self.assertEqual(self.pending("A5"), [])


# --------------------------------------------------------------------------- gates

class TestGates(Base):
    def test_unapproved_routing_v2_is_refused_with_zero_model_calls(self):
        cfg = self.p / "data" / "config_v2.json"
        data = json.loads(cfg.read_text(encoding="utf-8"))
        data["routing_v2_fingerprint"] = "not approved"
        cfg.write_text(json.dumps(data), encoding="utf-8")
        script = happy(self.p)
        r = self.run_pack(script)
        self.assertEqual(r["status"], "refused")
        self.assertIn("not the approved version", r["reason"])
        self.assertIn(router_v2.fingerprint(self.p), r["reason"])        # the owner can read it from here
        self.assertEqual(script.made, {})
        self.assertEqual(self.log(), [])

    def test_the_wrong_week_is_refused_with_zero_model_calls(self):
        script = happy(self.p)
        r = pack_run.run_pack(27, clients=pack_run.RoleClients(script), project_dir=self.p)
        self.assertEqual(r["status"], "refused")
        self.assertIn("26", r["reason"])
        self.assertEqual(script.made, {})
        self.assertEqual(self.log(), [])

    def test_a_week_that_is_not_the_as_of_week_is_refused_with_zero_model_calls(self):   # T41 F2
        cfg = self.p / "data" / "config.json"
        cfg.write_text(cfg.read_text(encoding="utf-8").replace('"as_of_date": "2026-11-29"',
                                                               '"as_of_date": "2026-12-06"'), encoding="utf-8")
        script = happy(self.p)
        r = self.run_pack(script)
        self.assertEqual(r["status"], "refused")
        self.assertIn("as_of_date (2026-12-06, week 27)", r["reason"])
        self.assertEqual(script.made, {})
        self.assertEqual(self.log(), [])

    def test_a_later_week_passes_both_gates(self):   # T41 F2 + F8: week 29 is not refused
        from tests import t41_weeks
        t41_weeks.overlay(self.p, 29)
        r = pack_run.run_pack(29, clients=pack_run.RoleClients(happy(self.p)), project_dir=self.p)
        self.assertNotEqual(r["status"], "refused", r.get("reason"))

    def test_data_that_fails_the_data_check_stops_the_pack_before_any_model_step(self):   # T41 F8
        path = self.p / "data_v2" / "pulse_comments.csv"
        rows = read_rows(path)
        text = path.read_text(encoding="utf-8")
        self.assertEqual(text.count("," + rows[0]["comment"] + "\n"), 1)
        path.write_text(text.replace("," + rows[0]["comment"] + "\n", ",\n"), encoding="utf-8")   # one blank comment
        script = happy(self.p)
        r = self.run_pack(script)
        self.assertEqual(r["status"], "refused")
        self.assertTrue(r["reason"].startswith("data check failed: "), r["reason"])
        self.assertIn("data_v2/pulse_comments.csv", r["reason"])
        self.assertEqual(script.made, {})                                  # no model client was even built
        self.assertEqual(self.log(), [])
        self.assertEqual(self.approvals(), [])
        self.assertEqual(list((self.p / "runs").glob("*/pack_run.json")) if (self.p / "runs").exists() else [], [])

    def test_a_broken_log_chain_is_refused_with_zero_model_calls(self):
        decision_log.append_entry("Test row", "Chief of Staff", "Routing", "n/a", recommendation="test",
                                  path=self.p / "data" / "decision_log.csv", project_dir=self.p)
        path = self.p / "data" / "decision_log.csv"
        path.write_text(path.read_text(encoding="utf-8").replace("Test row", "Test rot"), encoding="utf-8")
        script = happy(self.p)
        r = self.run_pack(script)
        self.assertEqual(r["status"], "refused")
        self.assertIn("fails verification", r["reason"])
        self.assertEqual(script.made, {})

    def test_a_missing_agent_entry_is_refused_before_any_call(self):
        cfg = self.p / "data" / "config_v2.json"
        data = json.loads(cfg.read_text(encoding="utf-8"))
        del data["agents"]["chief_of_staff_steer"]
        cfg.write_text(json.dumps(data), encoding="utf-8")
        script = happy(self.p)
        self.assertEqual(self.run_pack(script)["status"], "refused")
        self.assertEqual(script.made, {})


# --------------------------------------------------------------------------- the figure hold

class TestFigureHold(Base):
    def held(self):
        script = happy(self.p)
        r = self.run_pack(script, investigate_fn=stub_investigate({"M1": 34.0, "M6": 35.5}))
        return r, script

    def test_conflicting_figures_hold_a5_and_submit_refuses_until_the_cause_is_recorded(self):
        r, script = self.held()
        self.assertEqual(r["status"], "held_figures_disagree")
        self.assertTrue(r["join"]["hold"])
        self.assertEqual(self.pending("A5"), [])
        self.assertIn(pack_v2.FIGURES_DISAGREE, r["pack_text"])
        self.assertIn("34.0", r["pack_text"])
        self.assertIn("35.5", r["pack_text"])
        hold = incident.find_hold(r["pack_run_id"], self.p)
        self.assertTrue(hold["recommendation"].startswith("A5 held: figures disagree"))
        self.assertFalse(incident.hold_released(r["pack_run_id"], self.p))
        self.assertEqual(script.bodies("pack_reviewer_1"), 1)               # the draft was still reviewed
        before = self.approvals()
        with self.assertRaises(pack.PackError) as cm:
            pack_run.submit(r["pack_run_id"], project_dir=self.p)
        self.assertIn("A5 is held", str(cm.exception))
        self.assertEqual(self.approvals(), before)

    def test_after_incident_record_in_the_copy_submit_raises_a5(self):
        r, _ = self.held()
        row = incident.record(r["pack_run_id"], "Two runs read the same measure on different days",
                              project_dir=self.p)
        self.assertEqual(row["entry_type"], "Correction")
        self.assertEqual(row["item_ref"], incident.find_hold(r["pack_run_id"], self.p)["log_id"])
        self.assertTrue(row["agent"] in schema.LOG_WRITERS)
        self.assertTrue(incident.hold_released(r["pack_run_id"], self.p))
        sub = pack_run.submit(r["pack_run_id"], project_dir=self.p)
        self.assertEqual([a["item_ref"] for a in self.pending("A5")], [sub["sp_id"]])
        saved = pack_run.load_record(r["pack_run_id"], self.p)
        self.assertEqual(saved["status"], "submitted")
        self.assertTrue(decision_log.verify_chain(self.p / "data" / "decision_log.csv")[0])
        with self.assertRaises(pack.PackError):                              # not twice
            pack_run.submit(r["pack_run_id"], project_dir=self.p)

    def test_a_held_pack_is_not_submitted_after_the_v2_settings_change(self):
        r, _ = self.held()
        incident.record(r["pack_run_id"], "Two runs read the same measure on different days", project_dir=self.p)
        cfg = self.p / "data" / "config_v2.json"
        data = json.loads(cfg.read_text(encoding="utf-8"))
        data["version"] = "2.0-changed-after-the-run"
        cfg.write_text(json.dumps(data), encoding="utf-8")
        before, rows_before = self.approvals(), len(self.log())
        with self.assertRaises(pack.PackError) as cm:
            pack_run.submit(r["pack_run_id"], project_dir=self.p)
        self.assertIn("v2 settings, routing or instructions have changed", str(cm.exception))
        self.assertIn(r["versions"], str(cm.exception))
        self.assertEqual(self.approvals(), before)
        self.assertEqual(len(self.log()), rows_before)
        self.assertFalse((self.p / "outputs" / "steering" / "SP-0001.md").exists())

    def test_the_submit_row_and_the_page_header_carry_the_versions_the_pack_was_built_with(self):
        r, _ = self.held()
        incident.record(r["pack_run_id"], "Two runs read the same measure on different days", project_dir=self.p)
        sub = pack_run.submit(r["pack_run_id"], project_dir=self.p)
        row = next(x for x in self.log() if x["item_ref"] == sub["sp_id"])
        self.assertTrue(row["evidence"].endswith(r["versions"]), row["evidence"])
        self.assertIn(" | v2: " + r["versions"], r["pack_text"].split("\n")[2])
        self.assertIn("config_v2 2.0-t37; routing_v2 ", r["versions"])

    def test_incident_record_refusals(self):
        r, _ = self.held()
        rows_before = len(self.log())
        with self.assertRaises(incident.IncidentError):                      # no hold row for this id
            incident.record("RUN-000000000000", "A long enough cause here", project_dir=self.p)
        with self.assertRaises(incident.IncidentError):                      # cause too short
            incident.record(r["pack_run_id"], "too short", project_dir=self.p)
        self.assertEqual(len(self.log()), rows_before)
        incident.record(r["pack_run_id"], "A long enough cause for the record", project_dir=self.p)
        with self.assertRaises(incident.IncidentError):                      # already released
            incident.record(r["pack_run_id"], "A second long enough cause", project_dir=self.p)
        self.assertEqual(len(self.log()), rows_before + 1)


# --------------------------------------------------------------------------- budget, size, writes

class TestBudgetAndSize(Base):
    def test_a_low_pack_budget_stops_later_stages_and_the_pack_says_what_is_missing(self):
        cfg = self.p / "data" / "config_v2.json"
        data = json.loads(cfg.read_text(encoding="utf-8"))
        data["budget"]["tokens_per_pack"] = 30000
        cfg.write_text(json.dumps(data), encoding="utf-8")
        script = happy(self.p)
        r = self.run_pack(script)
        self.assertEqual([o["status"] for o in r["outcomes"]], ["failed", "failed"])
        self.assertEqual([o["attempts"][0]["error_type"] for o in r["outcomes"]], ["pack_budget"] * 2)
        self.assertEqual([script.bodies("investigator_1"), script.bodies("investigator_2")], [0, 0])   # never launched
        self.assertEqual([x["role"] for x in r["cost"]["rows"]],              # no Investigator or plan-stage row
                         ["planning", "pack_chief_of_staff_steer_1", "pack_reviewer_1",
                          "pack_chief_of_staff_steer_2", "pack_reviewer_2"])
        self.assertEqual(r["plan_result"]["status"], "not_run")
        self.assertIn("token budget", r["plan_result"]["reason"])
        self.assertEqual(script.bodies("plan_change_enablement_1"), 0)
        self.assertIn("No plan this week - the pack token budget cannot cover the plan stage", r["pack_text"])
        self.assertIn("Not available this week", r["pack_text"])
        self.assertEqual(script.bodies("pack_reviewer_1"), 0)                 # 60,000 cannot be reserved
        self.assertEqual(r["review"]["status"], "review_failed")
        summary = json.loads((self.p / "runs" / r["review"]["reviewer_runs"][0]["run_id"] / "summary.json")
                             .read_text(encoding="utf-8"))
        self.assertEqual((summary["status"], summary["error_type"]), ("failed", "pack_budget"))
        self.assertEqual(r["status"], "submitted_review_failed")
        used = sum(x["tokens_in"] + x["tokens_out"] for x in r["cost"]["rows"])
        self.assertLessEqual(used, 30000)

    def test_evidence_over_the_cap_means_no_reviewer_call_and_an_invalid_verdict(self):
        script = happy(self.p)
        with mock.patch.object(pack_run, "EVIDENCE_TOKEN_CAP", 10):
            r = self.run_pack(script)
        self.assertEqual(script.bodies("pack_reviewer_1"), 0)
        self.assertEqual(r["review"]["verdicts"], ["invalid"])
        self.assertEqual(r["review"]["status"], "review_failed")
        self.assertEqual(r["review"]["error"], pack_run.TOO_LARGE)
        self.assertTrue(r["evidence_too_large"])
        self.assertEqual(r["status"], "submitted_review_failed")
        self.assertIn("The Reviewer's answer could not be used", pack_run.card(r["approval_id"], self.p))

    def test_fit_evidence_drops_hypotheses_the_page_does_not_show_first(self):
        def inv(slot, hyps, facts):
            return {"slot": slot, "usable": True, "hypotheses": hyps, "facts_cited": facts}
        shown = {"factor": "capability", "about": "Finance", "support": "supported", "statement": "A {F1}.",
                 "evidence_for": ["F1"], "evidence_against": [], "would_settle": "B."}
        hidden = dict(shown, factor="workload or time", statement="X " * 4000, evidence_for=["F2"])
        facts = [{"id": "F1", "value": 1}, {"id": "F2", "value": 2}]
        ev = {"investigations": [inv(1, [shown, hidden], facts)], "notes": ["n"]}
        joined = {"top_finding": {"slot": 1, "statement": "A", "factor": "capability", "about": "Finance"},
                  "interpretation_conflicts": []}
        full = pack_run._estimate(ev)
        out, est, trimmed, too_big = pack_run.fit_evidence(ev, joined, cap=full - 100)
        self.assertTrue(trimmed)
        self.assertFalse(too_big)
        self.assertEqual([h["factor"] for h in out["investigations"][0]["hypotheses"]], ["capability"])
        self.assertEqual([f["id"] for f in out["investigations"][0]["facts_cited"]], ["F1"])
        self.assertIn("left out", out["notes"][-1])
        self.assertEqual(len(ev["investigations"][0]["hypotheses"]), 2)       # the original is untouched
        _, _, _, too_big = pack_run.fit_evidence(ev, joined, cap=10)
        self.assertTrue(too_big)
        same, _, trimmed, _ = pack_run.fit_evidence(ev, joined, cap=full + 1)
        self.assertFalse(trimmed)
        self.assertIs(same, ev)

    def test_write_false_writes_nothing(self):
        paths = [self.p / "data" / "decision_log.csv", self.p / "data" / "approvals.csv"]
        before = [p.read_bytes() for p in paths]
        r = self.run_pack(happy(self.p), write=False)
        self.assertEqual([p.read_bytes() for p in paths], before)
        # (the v1 base build saves its evidence pack under outputs/packs; no pack, review or SP file is made)
        for sub in ("steering", "reviews"):
            self.assertFalse((self.p / "outputs" / sub).exists(), sub)
        self.assertFalse((self.p / "runs" / r["pack_run_id"] / "pack_run.json").exists())
        self.assertEqual(r["status"], "ready")
        self.assertEqual(r["plan_result"]["status"], "not_run")


# --------------------------------------------------------------------------- clients and helpers

class TestClients(unittest.TestCase):
    def budget(self, **over):
        cfg = runtime.load_config_v2(PROJECT)
        return plan.Budget(dict(cfg, budget=dict(cfg["budget"], **over))), cfg

    def test_dispatch_numbers_the_roles_per_agent_and_settles_each_run(self):
        b, cfg = self.budget()
        seen = []

        class Roles:
            def get(self, role):
                seen.append(role)
                return ScriptedClient([text_reply("a"), text_reply("b"), text_reply("c")])
        d = pack_run.DispatchClient(Roles(), b, "pack_", cfg)
        for agent, step in (("chief_of_staff_steer", 1), ("reviewer", 1), ("chief_of_staff_steer", 1),
                            ("reviewer", 1)):
            d.send(agent=agent, step=step, body={}, deadline=0)
        self.assertEqual(seen, ["pack_chief_of_staff_steer_1", "pack_reviewer_1",
                                "pack_chief_of_staff_steer_2", "pack_reviewer_2"])
        self.assertEqual(b.reserved, 60000)                  # the last run is still open
        d.close()
        self.assertEqual((b.reserved, b.used), (0, 4 * 120))

    def test_dispatch_refuses_a_run_the_budget_cannot_cover_and_stops_on_a_spend_cap(self):
        b, cfg = self.budget(tokens_per_pack=10000)
        d = pack_run.DispatchClient(pack_run.RoleClients(lambda role: ScriptedClient([])), b, "pack_", cfg)
        with self.assertRaises(ModelError) as cm:
            d.send(agent="reviewer", step=1, body={}, deadline=0)
        self.assertEqual(cm.exception.error_type, "pack_budget")
        b, cfg = self.budget()
        d = pack_run.DispatchClient(
            pack_run.RoleClients(lambda role: ScriptedClient([ModelError("rate_limit_no_wait", "cap", stop_pack=True)])),
            b, "pack_", cfg)
        with self.assertRaises(ModelError):
            d.send(agent="reviewer", step=1, body={}, deadline=0)
        self.assertTrue(b.stopped)

    def test_role_clients_make_one_client_per_role(self):
        made = []
        rc = pack_run.RoleClients(lambda role: made.append(role) or object())
        a, b = rc.get("planning"), rc.get("investigator_1")
        self.assertIs(rc.get("planning"), a)
        self.assertIsNot(a, b)
        self.assertEqual(rc.roles, ["planning", "investigator_1"])

    def test_labels_origin_versions_and_follow_ups_on_week_26_data(self):
        self.assertEqual(pack_run.labels_origin(PROJECT, 26), "planted")
        self.assertEqual(pack_run.labels_origin(PROJECT, 99), "missing")
        self.assertRegex(pack_run.versions_v2(PROJECT), r"^config_v2 2\.0-t37; routing_v2 \w+; v2 instructions [0-9a-f]{12}$")
        settings = runtime.load_config_v2(PROJECT)["follow_up"]
        tmp, proj = make_copy()
        try:
            self.assertEqual(pack_run.follow_ups_due(proj, proj, settings), [])
        finally:
            remove_tree(tmp)


# --------------------------------------------------------------------------- commands

class TestCommands(Base):
    def test_pack_v2_with_no_key_builds_a_pack_and_reports_every_model_stage_as_failed(self):
        env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
        lines = []
        with mock.patch.dict(os.environ, env, clear=True):
            rc = pack_run.main(["pack-v2", "--week", "26"], out=lines.append, project_dir=self.p)
        text = "\n".join(lines)
        self.assertEqual(rc, 0, text)
        record = pack_run.load_record(re.search(r"RUN (RUN-[0-9a-f]{12})", text).group(1), self.p)
        self.assertEqual(record["status"], "submitted_review_failed")
        self.assertEqual(record["plan"]["model_status"], "failed")              # the planning call failed
        self.assertEqual([x["chosen_by"] for x in record["plan"]["runs"]], ["rule"])   # slot 1 never depends on it
        self.assertEqual([o["status"] for o in record["outcomes"]], ["failed"])
        self.assertEqual(record["plan_result"]["status"], "check_failed")
        self.assertEqual([h["status"] for h in record["steer_history"]], ["failed", "failed"])
        self.assertEqual(record["review"]["verdicts"], ["invalid", "invalid"])
        self.assertIn("Pack built: yes", text)
        self.assertIn("provenance", text)
        self.assertTrue(record["pack_text"])

    def test_pack_v2_in_the_master_copy_is_stopped_with_the_fingerprint(self):
        cfg = self.p / "data" / "config_v2.json"
        data = json.loads(cfg.read_text(encoding="utf-8"))
        data["routing_v2_fingerprint"] = "not approved"
        cfg.write_text(json.dumps(data), encoding="utf-8")
        lines = []
        rc = pack_run.main(["pack-v2", "--week", "26"], out=lines.append, project_dir=self.p)
        self.assertEqual(rc, 1)
        self.assertTrue(lines[-1].startswith("STOPPED: "))
        self.assertIn(router_v2.fingerprint(self.p), lines[-1])

    def test_session_mode_prints_the_agent_session_banner_first(self):
        lines = []
        with mock.patch.object(pack_run, "run_pack", return_value={"status": "refused", "reason": "stop here"}) as rp:
            rc = pack_run.main(["pack-v2", "--week", "26", "--session", str(self.tmp / "sess"),
                                "--wait-seconds", "5"], out=lines.append, project_dir=self.p)
        self.assertEqual(lines[0], "AGENT-SESSION CHECK - not a live run; token counts are estimates")
        self.assertEqual(rp.call_args.kwargs["mode"], "agent-session")
        client = rp.call_args.kwargs["clients"].get("investigator_1")
        self.assertEqual((client.wait_seconds, client.folder.name), (5.0, "investigator_1"))
        self.assertEqual(rc, 1)

    def test_route_v2_and_incident_commands_report_stopped_cleanly(self):
        lines = []
        rc = pack_run.main(["route-v2", "What needs my decision?"], out=lines.append, project_dir=self.p)
        self.assertEqual(rc, 0)
        self.assertIn("R2", "".join(lines))
        lines = []
        rc = pack_run.main(["incident", "record", "RUN-000000000000", "--cause", "A long enough cause"],
                           out=lines.append, project_dir=self.p)
        self.assertEqual((rc, lines[0][:9]), (1, "STOPPED: "))

    def test_replay_and_cost_for_a_non_pack_run_still_go_to_runtime_cli(self):
        import tower
        for command in ("replay", "cost"):
            with mock.patch("core.runtime_cli.main", return_value=7) as m:
                self.assertEqual(tower.main([command, "RUN-aaaaaaaaaaaa"]), 7)
            self.assertEqual(m.call_args.args[0], [command, "RUN-aaaaaaaaaaaa"])
        self.assertFalse(pack_run.is_pack_run("RUN-aaaaaaaaaaaa"))
        with mock.patch.object(pack_run, "is_pack_run", return_value=True), \
                mock.patch.object(pack_run, "main", return_value=5) as m:
            self.assertEqual(tower.main(["cost", "RUN-aaaaaaaaaaaa"]), 5)
        self.assertEqual(m.call_args.args[0], ["cost", "RUN-aaaaaaaaaaaa"])

    def test_show_for_a_v1_approval_is_unchanged(self):
        import tower
        with mock.patch.object(pack_run, "stored_review", return_value=None), \
                mock.patch("core.approvals.card", return_value="V1 CARD") as card, \
                mock.patch("builtins.print") as pr:
            self.assertEqual(tower.main(["show", "APR-0001"]), 0)
        card.assert_called_once_with("APR-0001")
        pr.assert_called_once_with("V1 CARD")


# --------------------------------------------------------------------------- replay

class TestReplay(Base):
    def test_a_pack_run_replays_equal_with_no_network_and_the_plan_stage_from_the_record(self):
        r = self.run_pack(happy(self.p))
        self.assertEqual(r["status"], "submitted")
        before = [self.log(), self.approvals()]
        sha_files = sorted(p.name for p in (self.p / "outputs" / "steering").glob("SP-*.md"))

        def boom(*a, **k):
            raise AssertionError("network used")
        import socket
        import urllib.request
        with mock.patch.object(urllib.request, "urlopen", boom), mock.patch.object(socket, "create_connection", boom):
            equal, diffs, info = pack_run.replay_pack(r["pack_run_id"], project_dir=self.p)
        self.assertTrue(equal, diffs)
        self.assertIn("Plan stage (Change and Enablement and its Reviewer): taken from the saved record, not re-run.",
                      info["notes"])
        self.assertEqual(info["text_sha256"], r["pack_sha256"])
        self.assertEqual([self.log(), self.approvals()], before)               # nothing written
        self.assertEqual(sorted(p.name for p in (self.p / "outputs" / "steering").glob("SP-*.md")), sha_files)
        self.assertTrue((self.p / info["replay_dir"]).exists())
        lines = []
        rc = pack_run.main(["replay", r["pack_run_id"]], out=lines.append, project_dir=self.p)
        self.assertEqual(rc, 0, lines)
        self.assertTrue(any("EQUAL" in x for x in lines))

    def test_a_changed_instruction_file_gives_different_not_a_silent_pass(self):
        r = self.run_pack(happy(self.p))
        steer = self.p / "agents" / "chief-of-staff" / "steer-instructions.md"
        steer.write_text(steer.read_text(encoding="utf-8") + "\nOne more line.\n", encoding="utf-8")
        equal, diffs, _ = pack_run.replay_pack(r["pack_run_id"], project_dir=self.p)
        self.assertFalse(equal)
        self.assertTrue(set(diffs) & {"steer", "pack_text_sha256", "review"}, diffs)


if __name__ == "__main__":
    unittest.main()
