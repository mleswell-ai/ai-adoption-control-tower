"""
Tests for the Investigator wave and the join (T37, core/wave.py).

The model is scripted (no key, no network) or the whole Investigator run is
replaced by a stand-in. These tests prove the code around the model: parallel
runs kept apart, one failure not stopping the others, one later retry, the
pack budget, who writes the Decision Log and in what order, and the join
rules. They do not prove how a live model behaves.

Run:  python -m unittest tests.test_wave -v
"""

import csv
import json
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from core import decision_log, plan, runtime, schema, wave
from core.model_client import ModelError
from tests.test_plan import make_copy, remove_copy
from tests.test_runtime import FakeClock, ScriptedClient, text_reply, tool_reply
from tools import investigator as tools

PROJECT = Path(__file__).resolve().parent.parent
VERSIONS = "config_v2 2.0-t37; routing_v2 test"
REQUEST = "Prepare this week's steering pack"
PACK_RUN = "RUN-0123456789ab"


def planned(n=3):
    runs = [{"slot": 1, "menu_id": "M1", "slots": {"function": "Finance"}, "chosen_by": "rule",
             "question": "What sits behind the adoption status of Finance?",
             "reason": "top issue by rule"},
            {"slot": 2, "menu_id": "M4", "slots": {"use_case": "UC-004"}, "chosen_by": "model",
             "question": "Is the benefit claim for UC-004 supported?", "reason": "Unverified claim."},
            {"slot": 3, "menu_id": "M6", "slots": {"function": "Tax"}, "chosen_by": "model",
             "question": "What is different in Tax?", "reason": "Leading function."},
            {"slot": 4, "menu_id": "M3", "slots": {"function": "Finance"}, "chosen_by": "model",
             "question": "Is a capability gap holding Finance back?", "reason": "Capability gap."}]
    return runs[:n]


def budget(project=PROJECT, **over):
    cfg = runtime.load_config_v2(project)
    cfg = dict(cfg, budget=dict(cfg["budget"], **over))
    return plan.Budget(cfg)


def no_sleep(_seconds):
    return None


def hyp(for_=("F1",), against=(), **kw):
    base = {"factor": "worry or job security", "about": "Finance", "support": "supported",
            "statement": "Worry about jobs may be holding adoption back.",
            "evidence_for": list(for_), "evidence_against": list(against),
            "would_settle": "A short survey of the function."}
    return dict(base, **kw)


def report(*hypotheses, **kw):
    base = {"status": "complete", "hypotheses": list(hypotheses), "no_finding_reason": "",
            "not_checked": [], "flags_for_people": []}
    return dict(base, **kw)


def good_replies(tin=1000, tout=100):
    """A scripted Investigator: one tool call, then a report that passes check_report."""
    return [tool_reply(("adoption_summary", {}), tin=tin, tout=tout),
            text_reply(json.dumps(report(hyp())), tin=tin, tout=tout)]


def fact(fid, measure="weekly active rate", group="Finance", period="weeks 23 to 26", value=34.0,
         unit="%", source="data/usage_weekly.csv"):
    return {"id": fid, "measure": measure, "group": group, "period": period, "value": value,
            "unit": unit, "source": source, "call": "adoption_summary#1"}


def outcome(slot, status="complete", facts=(), hypotheses=(), menu_id=None, slots=None, **kw):
    run = planned(4)[slot - 1]
    usable = status in ("complete", "insufficient_data")
    base = {"slot": slot, "menu_id": menu_id or run["menu_id"], "slots": slots or run["slots"],
            "question": run["question"], "chosen_by": run["chosen_by"], "reason": run["reason"],
            "status": status, "usable": usable, "run_id": f"RUN-stub{slot:08d}",
            "attempts": [{"role": f"investigator_{slot}", "run_id": f"RUN-stub{slot:08d}",
                          "status": status, "stop_reason": "end_turn" if usable else "error",
                          "error_type": "" if usable else "rate_limit", "steps": 2, "tokens_in": 10,
                          "tokens_out": 5, "seconds": 1.0, "retry": False,
                          "trace": f"run:RUN-stub{slot:08d} trace:abcdefabcdef"}],
            "retry_skipped": "", "problems": [],
            "report": report(*hypotheses) if usable else None, "facts": list(facts),
            "insufficient": [], "markdown": ""}
    return dict(base, **kw)


class Roles:
    """Stands in for the per-role clients: get(role) hands back the role name."""

    def __init__(self):
        self.asked = []
        self.lock = threading.Lock()

    def get(self, role):
        with self.lock:
            self.asked.append(role)
        return role


def stand_in(script=None, default=None):
    """An investigate_fn driven by a per-role script: status, tokens, delay, barrier, raises,
    stop_pack, facts, hypotheses."""
    script = script or {}
    finished, lock = [], threading.Lock()

    def fn(menu_id, slots, *, client, project_dir, data_root, parent_run_id, **kw):
        spec = dict(default or {}, **script.get(client, {}))
        if spec.get("barrier") is not None:
            spec["barrier"].wait(timeout=10)
        time.sleep(spec.get("delay", 0))
        if spec.get("raises") is not None:
            raise spec["raises"]
        status = spec.get("status", "complete")
        res = runtime.RunResult("RUN-" + client.replace("investigator_", "inv"), "investigator",
                                status if status in ("failed", "timed_out") else "complete")
        res.steps, res.seconds = 2, 1.5
        res.tokens_in, res.tokens_out = spec.get("tokens", (1000, 100))
        res.stop_reason = {"failed": "error", "timed_out": "max_seconds"}.get(status, "end_turn")
        res.error_type = spec.get("error_type", "rate_limit" if status == "failed" else "")
        res.stop_pack = spec.get("stop_pack", False)
        with lock:
            finished.append(client)
        usable = status in ("complete", "insufficient_data")
        return {"status": status, "problems": spec.get("problems", []), "markdown": "",
                "report": report(*spec.get("hypotheses", [hyp()])) if usable else None,
                "run": res, "facts": spec.get("facts", [fact("F1")]), "insufficient": [],
                "question": {"menu_id": menu_id, "slots": slots, "question": "q"}}

    fn.finished = finished
    return fn


def run_stub(runs, fn, b=None, roles=None, **kw):
    b = b or budget()
    roles = roles or Roles()
    out = wave.run_wave(runs, clients=roles, project_dir=PROJECT, data_root=PROJECT,
                        parent_run_id=PACK_RUN, budget=b, investigate_fn=fn,
                        sleep=kw.pop("sleep", no_sleep), **kw)
    return out, b, roles


# --------------------------------------------------------------------------- parallel, stand-in runs

class TestWaveWithStandIns(unittest.TestCase):
    def test_three_overlap_and_a_fourth_waits(self):
        barrier = threading.Barrier(3)
        script = {f"investigator_{i}": {"barrier": barrier} for i in (1, 2, 3)}
        script["investigator_4"] = {"delay": 0.05}
        out, b, _ = run_stub(planned(4), stand_in(script))
        self.assertEqual([o["status"] for o in out], ["complete"] * 4)
        self.assertEqual(b.max_at_once_observed, 3)        # all three were inside at once; never four

    def test_results_are_in_slot_order_whatever_the_finish_order(self):
        script = {"investigator_1": {"delay": 0.4}, "investigator_2": {"delay": 0.2},
                  "investigator_3": {"delay": 0.0}}
        fn = stand_in(script)
        out, b, _ = run_stub(list(reversed(planned(3))), fn)
        self.assertEqual(fn.finished, ["investigator_3", "investigator_2", "investigator_1"])
        self.assertEqual([o["slot"] for o in out], [1, 2, 3])
        self.assertEqual([o["menu_id"] for o in out], ["M1", "M4", "M6"])
        self.assertGreaterEqual(b.max_at_once_observed, 2)

    def test_outcome_is_plain_data_with_the_contract_fields(self):
        out, _, _ = run_stub(planned(2), stand_in())
        json.dumps(out)                                     # no RunResult, no Ledger
        self.assertEqual(sorted(out[0]), sorted(
            ["slot", "menu_id", "slots", "question", "chosen_by", "reason", "status", "usable",
             "run_id", "attempts", "retry_skipped", "problems", "report", "facts", "insufficient",
             "markdown"]))
        self.assertEqual(sorted(out[0]["attempts"][0]), sorted(
            ["role", "run_id", "status", "stop_reason", "error_type", "steps", "tokens_in",
             "tokens_out", "seconds", "retry", "trace"]))
        self.assertEqual((out[0]["chosen_by"], out[1]["chosen_by"]), ("rule", "model"))
        self.assertTrue(out[0]["usable"])

    def test_a_job_that_raises_does_not_stop_the_others_and_is_retried_once(self):
        script = {"investigator_2": {"raises": RuntimeError("tool crashed")},
                  "investigator_2_retry": {"raises": RuntimeError("tool crashed again")}}
        out, b, roles = run_stub(planned(3), stand_in(script))
        self.assertEqual([o["status"] for o in out], ["complete", "failed", "complete"])
        self.assertEqual([o["usable"] for o in out], [True, False, True])
        self.assertEqual([a["retry"] for a in out[1]["attempts"]], [False, True])
        self.assertEqual(out[1]["attempts"][0]["stop_reason"], "crash")
        self.assertIn("RuntimeError", out[1]["attempts"][0]["error_type"])
        self.assertEqual(sorted(roles.asked), ["investigator_1", "investigator_2",
                                               "investigator_2_retry", "investigator_3"])
        self.assertEqual(b.reserved, 0)                     # a crash still releases its reservation

    def test_only_complete_and_insufficient_data_are_usable(self):
        for status, usable in (("complete", True), ("insufficient_data", True), ("failed", False),
                               ("timed_out", False), ("blocked", False), ("incomplete", False),
                               ("budget_stopped", False)):
            script = {"investigator_1": {"status": status}, "investigator_1_retry": {"status": status}}
            out, _, _ = run_stub(planned(1), stand_in(script))
            self.assertEqual((out[0]["status"], out[0]["usable"]), (status, usable))

    def test_blocked_incomplete_and_budget_stopped_are_not_retried(self):
        for status in wave.NOT_RETRIED:
            out, _, roles = run_stub(planned(1), stand_in({"investigator_1": {"status": status}}))
            self.assertEqual(len(out[0]["attempts"]), 1, status)
            self.assertEqual(roles.asked, ["investigator_1"])

    def test_a_retry_does_not_use_a_slot(self):
        script = {"investigator_2": {"status": "failed"}}
        out, b, _ = run_stub(planned(4), stand_in(script))
        self.assertEqual([o["slot"] for o in out], [1, 2, 3, 4])
        self.assertEqual([o["status"] for o in out], ["complete"] * 4)
        self.assertEqual([len(o["attempts"]) for o in out], [1, 2, 1, 1])
        self.assertEqual([r["role"] for r in b.rows],
                         ["investigator_1", "investigator_2", "investigator_3", "investigator_4",
                          "investigator_2_retry"])
        self.assertEqual(out[1]["run_id"], "RUN-inv2_retry")
        self.assertEqual(b.used, 5 * 1100)

    def test_spend_cap_in_run_1_stops_later_launches_and_all_retries(self):
        script = {"investigator_1": {"status": "failed", "stop_pack": True,
                                     "error_type": "rate_limit_no_wait"}}
        b = budget()

        def wait_for_the_cap(_seconds):                     # the stagger pause, long enough for run 1
            for _ in range(200):
                if b.stopped:
                    break
                time.sleep(0.01)

        out, b, roles = run_stub(planned(3), stand_in(script), b=b, sleep=wait_for_the_cap)
        self.assertTrue(b.stopped)
        self.assertEqual([o["status"] for o in out], ["failed"] * 3)
        for o in out[1:]:
            self.assertEqual((o["attempts"][0]["stop_reason"], o["attempts"][0]["error_type"]),
                             ("not_launched", "spend_cap_earlier_in_wave"))
        self.assertEqual([len(o["attempts"]) for o in out], [1, 1, 1])
        self.assertEqual(roles.asked, ["investigator_1"])   # nothing else started, nothing retried
        self.assertEqual([r["role"] for r in b.rows], ["investigator_1"])

    def test_budget_too_small_for_the_fourth_run(self):
        b = budget(tokens_per_pack=450000)
        fn = stand_in(default={"tokens": (100000, 10000)})
        out, b, roles = run_stub(planned(4), fn, b=b)
        self.assertEqual([o["status"] for o in out], ["complete", "complete", "complete", "failed"])
        last = out[3]["attempts"][0]
        self.assertEqual((last["stop_reason"], last["error_type"]), ("not_launched", "pack_budget"))
        self.assertEqual(len(out[3]["attempts"]), 1)        # a run never launched is not retried
        self.assertNotIn("investigator_4", roles.asked)
        self.assertLessEqual(b.used, b.tokens_per_pack)
        self.assertEqual(wave.join(out)["not_available"][0]["why"], "failed: pack_budget")

    def test_retry_is_skipped_when_the_budget_cannot_reserve_it(self):
        b = budget(tokens_per_pack=450000)
        script = {"investigator_2": {"status": "timed_out"}}
        fn = stand_in(script, default={"tokens": (100000, 10000)})
        out, b, roles = run_stub(planned(3), fn, b=b)
        self.assertEqual(out[1]["status"], "timed_out")
        self.assertEqual(len(out[1]["attempts"]), 1)
        self.assertEqual(out[1]["retry_skipped"], "pack_budget")
        self.assertNotIn("investigator_2_retry", roles.asked)

    def test_more_runs_than_the_budget_allows_are_refused_before_any_launch(self):
        runs = planned(4) + [dict(planned(4)[3], slot=5)]
        fn = stand_in()
        with self.assertRaises(wave.WaveError):
            run_stub(runs, fn)
        self.assertEqual(fn.finished, [])
        with self.assertRaises(wave.WaveError):
            run_stub([planned(1)[0], planned(1)[0]], fn)

    def test_reserved_tokens_never_pass_the_pack_limit_during_the_wave(self):
        b = budget(tokens_per_pack=310000)                  # room for two runs of 150,000 at once
        peak, lock = [], threading.Lock()
        inner = stand_in(default={"delay": 0.05})

        def fn(*a, **kw):
            with lock:
                peak.append(b.used + b.reserved)
            return inner(*a, **kw)

        out, b, _ = run_stub(planned(4), fn, b=b)
        self.assertTrue(peak)
        self.assertLessEqual(max(peak), 310000)
        self.assertIn("pack_budget", [o["attempts"][0]["error_type"] for o in out])


# --------------------------------------------------------------------------- parallel, real Investigator runs

class TestWaveWithScriptedInvestigators(unittest.TestCase):
    def setUp(self):
        self.p = make_copy("ct_t37_wave_")
        self.budget = budget(self.p)
        self.log = self.p / "data" / "decision_log.csv"

    def tearDown(self):
        remove_copy(self.p)

    def wave(self, clients, n=3, **kw):
        return wave.run_wave(planned(n), clients=clients, project_dir=self.p, data_root=self.p,
                             parent_run_id=PACK_RUN, budget=self.budget, sleep=no_sleep, **kw)

    def clients(self, **over):
        c = {f"investigator_{i}": ScriptedClient(good_replies()) for i in (1, 2, 3)}
        c.update(over)
        return c

    def test_three_runs_each_with_its_own_run_id_trace_folder_and_ledger(self):
        clients = self.clients()
        out = self.wave(clients)
        self.assertEqual([o["status"] for o in out], ["complete"] * 3, [o["problems"] for o in out])
        ids = [o["run_id"] for o in out]
        self.assertEqual(len(set(ids)), 3)
        for o, role in zip(out, ("investigator_1", "investigator_2", "investigator_3")):
            run_dir = self.p / "runs" / o["run_id"]
            self.assertTrue((run_dir / "trace.jsonl").exists())
            self.assertTrue((run_dir / "investigation.json").exists())
            info = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
            self.assertEqual(info["parent_run_id"], PACK_RUN)
            self.assertEqual(json.loads(info["task"])["menu_id"], o["menu_id"])
            self.assertEqual(o["attempts"][0]["trace"], f"run:{o['run_id']} trace:"
                             + o["attempts"][0]["trace"].split("trace:")[1])
            self.assertEqual(len(clients[role].bodies), 2)          # its own conversation
            self.assertEqual(o["facts"][0]["id"], "F1")             # its own ledger, numbered from 1
            self.assertEqual(o["report"]["hypotheses"][0]["evidence_for"], ["F1"])
        self.assertEqual(self.budget.used, 3 * 2200)
        self.assertEqual(self.budget.reserved, 0)
        self.assertEqual([r["max_seconds"] for r in self.budget.rows], [240] * 3)

    def test_rate_limit_in_run_2_of_3_is_retried_after_the_wave_and_succeeds(self):
        clients = self.clients(
            investigator_2=ScriptedClient([ModelError("rate_limit", "429 from the scripted model")]),
            investigator_2_retry=ScriptedClient(good_replies()))
        out = self.wave(clients)
        self.assertEqual([o["status"] for o in out], ["complete"] * 3)
        self.assertEqual([len(o["attempts"]) for o in out], [1, 2, 1])
        first, second = out[1]["attempts"]
        self.assertEqual((first["status"], first["error_type"], first["retry"]),
                         ("failed", "rate_limit", False))
        self.assertEqual((second["status"], second["retry"], second["role"]),
                         ("complete", True, "investigator_2_retry"))
        self.assertNotEqual(first["run_id"], second["run_id"])       # both attempts are kept
        self.assertTrue((self.p / "runs" / first["run_id"] / "trace.jsonl").exists())
        self.assertEqual(out[1]["run_id"], second["run_id"])
        self.assertEqual(wave.join(out)["not_available"], [])

    def test_rate_limit_in_run_2_of_3_that_fails_again_is_not_available(self):
        clients = self.clients(
            investigator_2=ScriptedClient([ModelError("rate_limit", "429")]),
            investigator_2_retry=ScriptedClient([ModelError("rate_limit", "429 again")]))
        out = self.wave(clients)
        self.assertEqual([o["status"] for o in out], ["complete", "failed", "complete"])
        self.assertEqual([o["usable"] for o in out], [True, False, True])
        self.assertEqual(len(out[1]["attempts"]), 2)                 # one retry, never a second
        self.assertIsNone(out[1]["report"])
        joined = wave.join(out)
        self.assertEqual([(n["slot"], n["menu_id"], n["status"]) for n in joined["not_available"]],
                         [(2, "M4", "failed")])
        self.assertEqual(joined["usable"], [1, 3])

    def test_time_out_in_run_2_of_3_with_a_fake_clock(self):
        clock = FakeClock()
        clients = self.clients(
            investigator_2=ScriptedClient(good_replies(), clock_step=300, clock=clock),
            investigator_2_retry=ScriptedClient(good_replies(), clock_step=300, clock=clock))
        options = lambda role: {"clock": clock} if role.startswith("investigator_2") else {}
        out = self.wave(clients, run_options=options)
        self.assertEqual([o["status"] for o in out], ["complete", "timed_out", "complete"])
        self.assertEqual([a["stop_reason"] for a in out[1]["attempts"]], ["max_seconds"] * 2)
        self.assertGreaterEqual(out[1]["attempts"][0]["seconds"], 240)
        self.assertFalse(out[1]["usable"])
        self.assertEqual(wave.join(out)["not_available"][0]["status"], "timed_out")

    def test_spend_cap_from_the_model_client_stops_the_pack(self):
        cap = ModelError("rate_limit_no_wait", "spend cap reached", stop_pack=True)
        clients = self.clients(investigator_1=ScriptedClient([cap]))

        def wait_for_the_cap(_seconds):
            for _ in range(300):
                if self.budget.stopped:
                    break
                time.sleep(0.01)

        out = wave.run_wave(planned(3), clients=clients, project_dir=self.p, data_root=self.p,
                            parent_run_id=PACK_RUN, budget=self.budget, sleep=wait_for_the_cap)
        self.assertTrue(self.budget.stopped)
        self.assertEqual([o["status"] for o in out], ["failed"] * 3)
        self.assertEqual([o["attempts"][0]["stop_reason"] for o in out[1:]], ["not_launched"] * 2)
        self.assertEqual([len(o["attempts"]) for o in out], [1, 1, 1])
        self.assertEqual(clients["investigator_2"].bodies, [])
        self.assertEqual(clients["investigator_3"].bodies, [])

    def test_a_report_that_fails_its_check_is_blocked_not_available_and_not_retried(self):
        typed = report(hyp(statement="Worry may explain the 34 point gap."))
        bad = [tool_reply(("adoption_summary", {})), text_reply(json.dumps(typed))]
        retry = ScriptedClient(good_replies())
        clients = self.clients(investigator_2=ScriptedClient(bad), investigator_2_retry=retry)
        out = self.wave(clients)
        self.assertEqual([o["status"] for o in out], ["complete", "blocked", "complete"])
        self.assertFalse(out[1]["usable"])
        self.assertTrue(out[1]["problems"])
        self.assertIsNone(out[1]["report"])
        self.assertEqual(len(out[1]["attempts"]), 1)
        self.assertEqual(retry.bodies, [])
        na = wave.join(out)["not_available"]
        self.assertEqual([(n["slot"], n["status"]) for n in na], [(2, "blocked")])
        self.assertIn("34", na[0]["why"])

    def test_run_wave_writes_no_decision_log_row_and_only_the_main_thread_ever_does(self):
        before = self.log.read_bytes()
        approvals_before = (self.p / "data" / "approvals.csv").read_bytes()
        callers, real = [], decision_log.append_entry

        def recording(*a, **kw):
            callers.append(threading.current_thread())
            return real(*a, **kw)

        with mock.patch.object(decision_log, "append_entry", side_effect=recording):
            out = self.wave(self.clients(
                investigator_2=ScriptedClient([ModelError("rate_limit", "429")]),
                investigator_2_retry=ScriptedClient(good_replies())))
            self.assertEqual(callers, [])
            self.assertEqual(self.log.read_bytes(), before)
            self.assertEqual((self.p / "data" / "approvals.csv").read_bytes(), approvals_before)
            rows = wave.log_rows({"runs": planned(3), "dropped": [], "run_id": "RUN-plan00000001",
                                  "model_status": "complete", "problem": ""}, out,
                                 project_dir=self.p, request=REQUEST, versions=VERSIONS,
                                 pack_run_id=PACK_RUN)
        self.assertEqual(len(rows), 4)
        self.assertEqual(len(callers), 4)
        self.assertTrue(all(t is threading.main_thread() for t in callers))
        self.assertNotEqual(self.log.read_bytes(), before)

    def test_log_rows_refuses_to_write_from_a_worker_thread(self):
        before = self.log.read_bytes()
        caught = []

        def worker():
            try:
                wave.log_rows({"runs": planned(1), "dropped": []}, [outcome(1)], project_dir=self.p,
                              request=REQUEST, versions=VERSIONS, pack_run_id=PACK_RUN)
            except wave.WaveError as e:
                caught.append(e)

        t = threading.Thread(target=worker)
        t.start()
        t.join(timeout=30)
        self.assertEqual(len(caught), 1)
        self.assertEqual(self.log.read_bytes(), before)

    def test_log_rows_are_in_menu_order_when_the_finish_order_is_reversed(self):
        script = {"investigator_1": {"delay": 0.3}, "investigator_2": {"delay": 0.2},
                  "investigator_3": {"delay": 0.1}, "investigator_4": {"status": "blocked"}}
        fn = stand_in(script)
        runs = planned(4)
        out = wave.run_wave(runs, clients=Roles(), project_dir=self.p, data_root=self.p,
                            parent_run_id=PACK_RUN, budget=self.budget, investigate_fn=fn,
                            sleep=no_sleep)
        self.assertEqual(fn.finished[:1], ["investigator_3"])        # slot 1 did not finish first
        plan_result = {"runs": runs, "run_id": "RUN-plan00000001", "model_status": "complete",
                       "problem": "", "dropped": [
                           {"choice": '{"menu_id": "M9", "reason": "x", "slots": {}}',
                            "reason": "not on the menu"},
                           {"choice": '{"menu_id": "M3", "slots": {"function": "S0412"}}',
                            "reason": "slot value not in the flags"}]}
        rows = wave.log_rows(plan_result, out, project_dir=self.p, request=REQUEST,
                             versions=VERSIONS, pack_run_id=PACK_RUN)
        written = decision_log.read_log(self.log)
        self.assertEqual([r["log_id"] for r in rows], [r["log_id"] for r in written])
        self.assertEqual([r["entry_type"] for r in written], ["Recommendation"] + ["Routing"] * 4)
        self.assertEqual([r["human_decision"] for r in written], ["Pending"] + ["n/a"] * 4)
        self.assertEqual([r["recommendation"] for r in written[1:]],
                         ["M1 Finance: complete",
                          "M3 Finance: Not available this week (blocked)",
                          "M4 UC-004: complete", "M6 Tax: complete"])
        first = written[0]["recommendation"]
        for text in ("slot 1 M1 Finance (rule: top issue by rule)",
                     "slot 2 M4 UC-004 (model: Unverified claim.)", "not on the menu",
                     "slot value not in the flags", "M9"):
            self.assertIn(text, first)
        self.assertNotIn("S0412", first)                             # staff-ID shapes never reach the log
        for r in written:
            self.assertEqual(r["agent"], "Chief of Staff")
            self.assertIn(r["agent"], schema.LOG_WRITERS)
            self.assertEqual(r["item_ref"], PACK_RUN)
            self.assertEqual(r["request"], REQUEST)
            self.assertIn(VERSIONS, r["evidence"])
            self.assertEqual(r["approver"], "")
        self.assertIn("run:RUN-inv3", written[4]["evidence"])
        ok, message = decision_log.verify_chain(self.log)
        self.assertTrue(ok, message)

    def test_log_row_evidence_names_every_attempt(self):
        clients = self.clients(
            investigator_2=ScriptedClient([ModelError("rate_limit", "429")]),
            investigator_2_retry=ScriptedClient(good_replies()))
        out = self.wave(clients)
        rows = wave.log_rows({"runs": planned(3), "dropped": []}, out, project_dir=self.p,
                             request=REQUEST, versions=VERSIONS, pack_run_id=PACK_RUN)
        m4 = next(r for r in rows if r["recommendation"].startswith("M4 UC-004"))
        for a in out[1]["attempts"]:
            self.assertIn(f"run:{a['run_id']} trace:", m4["evidence"])
        self.assertIn("(retry)", m4["evidence"])
        self.assertTrue(decision_log.verify_chain(self.log)[0])


# --------------------------------------------------------------------------- the join

SAME_Q = {"menu_id": "M1", "slots": {"function": "Finance"}}     # the question slot 1 answers


class TestJoin(unittest.TestCase):
    def test_two_values_for_one_fact_key_is_a_conflict_with_both_values_and_a_hold(self):
        a = outcome(1, facts=[fact("F1", value=34.0)], hypotheses=[hyp()])
        b = outcome(2, facts=[fact("F4", value=36.5)], hypotheses=[hyp(("F4",))])
        j = wave.join([a, b])
        self.assertTrue(j["hold"])
        self.assertEqual(len(j["figure_conflicts"]), 1)
        c = j["figure_conflicts"][0]
        self.assertEqual((c["measure"], c["group"], c["period"]),
                         ("weekly active rate", "Finance", "weeks 23 to 26"))
        self.assertEqual(c["values"], [
            {"slot": 1, "run_id": "RUN-stub00000001", "value": 34.0, "unit": "%"},
            {"slot": 2, "run_id": "RUN-stub00000002", "value": 36.5, "unit": "%"}])

    def test_the_same_value_twice_is_not_a_conflict(self):
        a = outcome(1, facts=[fact("F1", value=34.0), fact("F2", value=34.0)])
        b = outcome(2, facts=[fact("F9", value=34)])
        j = wave.join([a, b])
        self.assertEqual(j["figure_conflicts"], [])
        self.assertFalse(j["hold"])

    def test_a_different_unit_for_one_key_is_a_conflict(self):
        a = outcome(1, facts=[fact("F1", value=34, unit="%")])
        b = outcome(2, facts=[fact("F1", value=34, unit="band")])
        self.assertTrue(wave.join([a, b])["hold"])

    def test_different_group_or_period_is_not_a_conflict(self):
        a = outcome(1, facts=[fact("F1", value=34.0)])
        b = outcome(2, facts=[fact("F1", value=61.5, group="Tax"),
                              fact("F2", value=38.0, period="weeks 19 to 22")])
        self.assertFalse(wave.join([a, b])["hold"])

    def test_compare_facts_are_ignored(self):
        cmp_a = fact("F3", measure="difference of F1 and F2", group="Finance vs Tax", value=-27.5,
                     unit="points", source=wave.COMPARE_SOURCE)
        cmp_b = dict(cmp_a, value=4.0)
        j = wave.join([outcome(1, facts=[fact("F1"), cmp_a]), outcome(2, facts=[fact("F1"), cmp_b])])
        self.assertEqual(j["figure_conflicts"], [])
        self.assertFalse(j["hold"])

    def test_an_unusable_outcome_takes_no_part(self):
        a = outcome(1, facts=[fact("F1", value=34.0)])
        for status in ("blocked", "failed", "timed_out"):
            b = outcome(2, status=status, facts=[fact("F1", value=99.0)])
            j = wave.join([a, b])
            self.assertFalse(j["hold"], status)
            self.assertEqual(j["interpretation_conflicts"], [])
            self.assertEqual(j["usable"], [1])
            self.assertEqual([n["slot"] for n in j["not_available"]], [2])

    def test_opposed_leading_factors_for_the_same_question_is_rule_a(self):
        a = outcome(1, facts=[fact("F1")], hypotheses=[
            hyp(support="mixed", factor="capability", about="Tax"), hyp()])
        b = outcome(2, facts=[fact("F1")], menu_id=SAME_Q["menu_id"], slots=SAME_Q["slots"],
                    hypotheses=[hyp(factor="tool or access friction", support="mixed")])
        self.assertEqual(wave.join([b, a])["interpretation_conflicts"], [])   # different subject led
        a = outcome(1, facts=[fact("F1")], hypotheses=[
            hyp(support="not_supported", factor="capability"), hyp()])
        j = wave.join([b, a])
        self.assertEqual(len(j["interpretation_conflicts"]), 1)
        c = j["interpretation_conflicts"][0]
        self.assertEqual((c["kind"], c["about"]), ("different leading factor", "Finance"))
        self.assertEqual([(s["slot"], s["factor"], s["support"]) for s in c["sides"]],
                         [(1, "worry or job security", "supported"),
                          (2, "tool or access friction", "mixed")])
        self.assertEqual(sorted(c["sides"][0]), ["about", "factor", "menu_id", "run_id", "slot",
                                                 "statement", "support"])
        self.assertFalse(j["hold"])                         # an interpretation conflict never holds A5

    def test_same_leading_factor_is_not_a_conflict(self):
        a = outcome(1, facts=[fact("F1")], hypotheses=[hyp()])
        b = outcome(2, facts=[fact("F1")], menu_id=SAME_Q["menu_id"], slots=SAME_Q["slots"],
                    hypotheses=[hyp(support="mixed")])
        self.assertEqual(wave.join([a, b])["interpretation_conflicts"], [])

    def test_different_questions_with_different_leading_factors_is_not_rule_a(self):
        """Gate 2: M1 Finance and M3 Finance answer different questions, and M3 can only lead
        with capability, so a different leading factor between them is not a disagreement."""
        a = outcome(1, facts=[fact("F1")], hypotheses=[hyp(factor="policy or permission unclear")])
        b = outcome(4, facts=[fact("F1")], hypotheses=[hyp(factor="capability", support="mixed")])
        self.assertEqual((a["menu_id"], b["menu_id"], a["slots"], b["slots"]),
                         ("M1", "M3", {"function": "Finance"}, {"function": "Finance"}))
        self.assertEqual(wave.join([a, b])["interpretation_conflicts"], [])
        # the same menu item for another function is a different question too
        c = outcome(2, facts=[fact("F1")], menu_id="M1", slots={"function": "Tax"},
                    hypotheses=[hyp(factor="capability")])
        self.assertEqual(wave.join([a, c])["interpretation_conflicts"], [])

    def test_supported_in_one_run_and_not_supported_in_another_is_rule_c(self):
        a = outcome(1, facts=[fact("F1")], hypotheses=[hyp(factor="champion coverage"), hyp()])
        b = outcome(4, facts=[fact("F1")], hypotheses=[
            hyp(factor="capability", support="mixed"), hyp(support="not_supported")])
        j = wave.join([b, a])
        self.assertEqual(len(j["interpretation_conflicts"]), 1)
        c = j["interpretation_conflicts"][0]
        self.assertEqual((c["kind"], c["factor"], c["about"]),
                         ("supported in one run, not supported in another", "worry or job security",
                          "Finance"))
        self.assertEqual([(s["slot"], s["menu_id"], s["support"]) for s in c["sides"]],
                         [(1, "M1", "supported"), (4, "M3", "not_supported")])
        self.assertNotIn("shared_facts", c)
        self.assertFalse(j["hold"])
        for pair in (("supported", "mixed"), ("mixed", "not_supported"), ("supported", "supported"),
                     ("not_supported", "not_supported")):
            a = outcome(1, facts=[fact("F1")], hypotheses=[hyp(support=pair[0])])
            b = outcome(4, facts=[fact("F1")], hypotheses=[hyp(support=pair[1])])
            self.assertEqual(wave.join([a, b])["interpretation_conflicts"], [], pair)
        other = outcome(4, facts=[fact("F1")], hypotheses=[hyp(support="not_supported", about="Tax")])
        self.assertEqual(wave.join([outcome(1, facts=[fact("F1")], hypotheses=[hyp()]), other])
                         ["interpretation_conflicts"], [])

    def test_rule_c_with_shared_evidence_is_one_conflict_that_lists_the_shared_facts(self):
        a = outcome(1, facts=[fact("F1"), fact("F2", measure="pulse score change: worry")],
                    hypotheses=[hyp(("F2",))])
        b = outcome(2, facts=[fact("F7", measure="pulse score change: worry")],
                    hypotheses=[hyp((), against=("F7",), support="not_supported")])
        cs = wave.join([a, b])["interpretation_conflicts"]
        self.assertEqual([c["kind"] for c in cs], ["supported in one run, not supported in another"])
        self.assertEqual(cs[0]["shared_facts"], [{"measure": "pulse score change: worry",
                                                  "group": "Finance", "period": "weeks 23 to 26"}])

    def test_evidence_for_one_that_is_against_another_is_rule_b(self):
        a = outcome(1, facts=[fact("F1"), fact("F2", measure="pulse score change: worry")],
                    hypotheses=[hyp(("F2",))])
        b = outcome(2, facts=[fact("F7", measure="pulse score change: worry"), fact("F8")],
                    hypotheses=[hyp(("F8",), against=("F7",), support="mixed")])
        j = wave.join([a, b])
        kinds = [c["kind"] for c in j["interpretation_conflicts"]]
        self.assertEqual(kinds, ["evidence for one is against another"])
        c = j["interpretation_conflicts"][0]
        self.assertEqual(c["shared_facts"], [{"measure": "pulse score change: worry",
                                              "group": "Finance", "period": "weeks 23 to 26"}])
        self.assertEqual([s["slot"] for s in c["sides"]], [1, 2])

    def test_different_about_is_no_conflict(self):
        a = outcome(1, facts=[fact("F1")], hypotheses=[hyp()])
        b = outcome(3, facts=[fact("F1", group="Tax", value=61.5)],
                    hypotheses=[hyp(about="Tax", factor="champion coverage", against=())])
        j = wave.join([a, b])
        self.assertEqual(j["interpretation_conflicts"], [])

    def test_insufficient_data_runs_take_no_part_in_interpretation_conflicts(self):
        a = outcome(1, facts=[fact("F1")], hypotheses=[hyp()])
        b = outcome(2, status="insufficient_data", facts=[fact("F1")],
                    menu_id=SAME_Q["menu_id"], slots=SAME_Q["slots"],
                    hypotheses=[hyp(factor="capability"), hyp(support="not_supported")])
        j = wave.join([a, b])
        self.assertEqual(j["interpretation_conflicts"], [])
        self.assertEqual(j["usable"], [1, 2])

    def test_top_finding_is_slot_1s_leading_hypothesis_with_facts_inserted(self):
        facts = [fact("F1"), fact("F2", measure="champion coverage", value=2.1),
                 fact("F3", measure="stalling since week", value=15, unit="week number")]
        h = hyp(("F1", "F3"), against=("F2",), support="mixed",
                statement="At {F1} weekly active, worry may be holding adoption back.",
                would_settle="Listening sessions; compare with {F3}.")
        a = outcome(1, facts=facts, hypotheses=[hyp(("F2",), support="not_supported",
                                                    factor="capability"), h])
        t = wave.join([outcome(2, facts=[fact("F1")], hypotheses=[hyp()]), a])["top_finding"]
        self.assertEqual((t["slot"], t["run_id"], t["status"]), (1, "RUN-stub00000001", "complete"))
        self.assertEqual((t["factor"], t["about"], t["support"]),
                         ("worry or job security", "Finance", "mixed"))
        self.assertEqual(t["statement"], "At 34.0% [F1] weekly active, worry may be holding adoption back.")
        self.assertEqual(t["evidence_for"]["id"], "F1")              # the first it listed, not ranked
        self.assertEqual(t["evidence_against"]["id"], "F2")
        self.assertEqual(t["would_settle"], "Listening sessions; compare with 15 week number [F3].")
        self.assertEqual(t["fact_ids"], ["F1", "F3", "F2"])

    def test_top_finding_with_no_evidence_against_and_with_no_live_hypothesis(self):
        t = wave.join([outcome(1, facts=[fact("F1")], hypotheses=[hyp()])])["top_finding"]
        self.assertIsNone(t["evidence_against"])
        none = outcome(1, facts=[fact("F1")], hypotheses=[hyp(support="not_supported")])
        none["report"]["no_finding_reason"] = "Nothing stood out at {F1}."
        t = wave.join([none])["top_finding"]
        self.assertNotIn("statement", t)
        self.assertEqual(t["no_finding_reason"], "Nothing stood out at 34.0% [F1].")
        ins = outcome(1, status="insufficient_data", facts=[fact("F1")], hypotheses=[hyp()])
        self.assertEqual(wave.join([ins])["top_finding"]["status"], "insufficient_data")

    def test_slot_1_failed_gives_a_status_only_and_no_slot_1_gives_none(self):
        j = wave.join([outcome(1, status="timed_out"), outcome(2, facts=[fact("F1")],
                                                               hypotheses=[hyp()])])
        self.assertEqual(j["top_finding"], {"slot": 1, "status": "timed_out"})
        self.assertEqual(j["not_available"][0]["why"], "timed_out: rate_limit")
        self.assertIsNone(wave.join([outcome(2, facts=[fact("F1")], hypotheses=[hyp()])])["top_finding"])
        self.assertEqual(wave.join([]), {"usable": [], "not_available": [], "figure_conflicts": [],
                                         "interpretation_conflicts": [], "top_finding": None,
                                         "hold": False})

    def test_join_names_no_preferred_side(self):
        a = outcome(1, facts=[fact("F1", value=34.0)], hypotheses=[hyp()])
        b = outcome(2, facts=[fact("F1", value=36.5)], hypotheses=[
            hyp(factor="capability"), hyp(support="not_supported")],
            menu_id=SAME_Q["menu_id"], slots=SAME_Q["slots"])
        j = wave.join([a, b])
        self.assertTrue(j["figure_conflicts"] and j["interpretation_conflicts"])
        self.assertEqual(len(j["interpretation_conflicts"]), 2)      # rule A and rule C
        banned = ("winner", "preferred", "chosen", "correct", "right", "best", "trusted", "selected",
                  "resolved", "rank", "primary")

        def keys(obj):
            if isinstance(obj, dict):
                for k, v in obj.items():
                    yield k
                    yield from keys(v)
            elif isinstance(obj, list):
                for x in obj:
                    yield from keys(x)

        for k in keys({"figure_conflicts": j["figure_conflicts"],
                       "interpretation_conflicts": j["interpretation_conflicts"]}):
            self.assertFalse(any(w in k.lower() for w in banned), k)
        self.assertEqual(len(j["figure_conflicts"][0]["values"]), 2)
        self.assertEqual(sorted(j), ["figure_conflicts", "hold", "interpretation_conflicts",
                                     "not_available", "top_finding", "usable"])

    def test_join_does_not_change_its_input(self):
        outs = [outcome(1, facts=[fact("F1")], hypotheses=[hyp(statement="At {F1} it may stall.")])]
        before = json.dumps(outs, sort_keys=True)
        wave.join(outs)
        wave.investigation_evidence(outs)
        self.assertEqual(json.dumps(outs, sort_keys=True), before)

    def test_reviewer_evidence_holds_cited_facts_only(self):
        facts = [fact("F1"), fact("F2", measure="champion coverage", value=2.1),
                 fact("F3", measure="headcount", value=120, unit="people (rounded to 5)")]
        ev = wave.investigation_evidence([
            outcome(1, facts=facts, hypotheses=[hyp(("F1",), against=("F2",))]),
            outcome(2, status="failed", facts=[fact("F1", value=99.0)])])
        self.assertEqual([f["id"] for f in ev[0]["facts_cited"]], ["F1", "F2"])
        self.assertEqual(ev[0]["hypotheses"][0]["evidence_against"], ["F2"])
        self.assertEqual((ev[1]["status"], ev[1]["usable"]), ("failed", False))
        self.assertNotIn("facts_cited", ev[1])
        self.assertNotIn("99.0", json.dumps(ev))


# --------------------------------------------------------------------------- the fact key, on real tools

class TestFactKeyOnWeek26Data(unittest.TestCase):
    """Every tool is deterministic on one snapshot, so a key that carried two values would
    mean the key leaves out an argument that changes the value, and A5 would be held on
    every run. Two separate ledgers (two runs) call every tool with every argument."""

    @classmethod
    def setUpClass(cls):
        cls.data = tools.Data(PROJECT)
        with (PROJECT / "data" / "pulse_monthly.csv").open(encoding="utf-8-sig", newline="") as f:
            cls.months = sorted({r["month"] for r in csv.DictReader(f)})
        cls.items = []
        for rel, col in tools.ITEM_FILES.values():
            with (PROJECT / rel).open(encoding="utf-8-sig", newline="") as f:
                cls.items += [r[col] for r in csv.DictReader(f)]

    def calls(self):
        yield "adoption_summary", {}
        yield "value_risk_summary", {}
        for fn in tools.FUNCTIONS:
            for by in tools.USAGE_BY:
                for block in tools.BLOCKS:
                    yield "usage_cut", {"function": fn, "by": by, "week_block": block}
            for by in ("none", "role_level"):
                for month in self.months:
                    yield "pulse_cut", {"function": fn, "by": by, "month": month}
                for w in ("Baseline", "Month6"):
                    yield "capability_cut", {"function": fn, "by": by, "wave": w}
            yield "item_list", {"ref": fn, "kind": "any"}
        for fn in tools.FUNCTIONS + [tools.FIRM]:
            for month in self.months:
                yield "theme_counts", {"source": "comments", "function": fn, "period": month}
            for block in tools.BLOCKS:
                yield "theme_counts", {"source": "tickets", "function": fn, "period": block}
                yield "theme_counts", {"source": "champion_log", "function": fn, "period": block}
                for source in ("tickets", "champion_log"):
                    yield "structured_counts", {"source": source, "function": fn, "week_block": block}
        for ref in self.items:
            yield "item_lookup", {"item_ref": ref}

    def ledger_after(self, calls):
        led = tools.Ledger()
        reg = tools.build_registry(PROJECT, led)
        made = {}
        for name, args in calls:
            out = reg.call(name, args, tools.TOOL_NAMES)
            if out.ok and out.result.get("facts"):
                made[name] = made.get(name, 0) + len(out.result["facts"])
        return led, made

    def test_week_26_is_the_snapshot(self):
        self.assertEqual(self.data.latest_week, 26)

    def test_no_fact_key_ever_carries_two_values(self):
        calls = list(self.calls())
        first, made = self.ledger_after(calls)
        second, _ = self.ledger_after(reversed(calls))      # a second run, tools in another order
        for name in tools.TOOL_NAMES:
            if name not in ("item_list", "compare"):         # item_list returns references, no facts
                self.assertGreater(made.get(name, 0), 0, f"{name} returned no facts at all")
        seen = {}
        for run, led in (("run 1", first), ("run 2", second)):
            for f in led.facts.values():
                seen.setdefault(wave.fact_key(f), set()).add((repr(f["value"]), f["unit"]))
        self.assertGreater(len(seen), 500)
        clashes = {k: v for k, v in seen.items() if len(v) > 1}
        self.assertEqual(clashes, {}, f"{len(clashes)} fact keys carry two values")

    def test_the_join_finds_no_conflict_between_two_real_runs(self):
        calls = [c for c in self.calls() if c[0] in ("adoption_summary", "value_risk_summary")
                 or c[1].get("function") == "Finance" or c[1].get("ref") == "Finance"]
        first, _ = self.ledger_after(calls)
        second, _ = self.ledger_after(reversed(calls))
        a = outcome(1, facts=list(first.facts.values()))
        b = outcome(2, facts=list(second.facts.values()))
        j = wave.join([a, b])
        self.assertEqual(j["figure_conflicts"], [])
        self.assertFalse(j["hold"])


if __name__ == "__main__":
    unittest.main()
