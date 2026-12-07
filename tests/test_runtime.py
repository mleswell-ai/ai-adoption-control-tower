"""
Tests for the version 2 runtime (T33): model client, registry, trace, loop,
limits, replay and parallel runs.

Every item in the T33 Done-when test has at least one test here:
  - a two-tool demo agent runs end to end and leaves a complete trace
  - the run replays with no key and no network and gives the same result
  - the step, time and token limits each stop a run cleanly
  - a tool not on the agent's allowed list cannot be called
  - no key appears in any file, trace or log (searched)
The live proof itself (a real model) is run by hand on the laptop:
python tower.py run demo. These tests use a scripted model or a fake HTTP
layer, so they need no key and no network.

Run:  python -m unittest tests.test_runtime -v
"""

import copy
import json
import os
import shutil
import socket
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from core import labelling, runtime, runtime_cli, trace as trace_mod
from core.model_client import (LiveClient, ModelClient, ModelError, ModelResponse, ReplayClient,
                               build_request, classify, fingerprint, outbound_check)
from core.registry import Registry, RegistryError, Tool
from tools import demo

PROJECT = Path(__file__).resolve().parent.parent
FAKE_KEY = "sk-ant-api03-TESTONLY-not-a-real-key-0123456789abcdef"


# --------------------------------------------------------------------------- helpers

def text_reply(text, tin=100, tout=20, model="scripted-model"):
    return {"id": "msg_x", "type": "message", "role": "assistant", "model": model,
            "content": [{"type": "text", "text": text}], "stop_reason": "end_turn",
            "stop_sequence": None, "usage": {"input_tokens": tin, "output_tokens": tout}}


def tool_reply(*calls, tin=100, tout=20, thinking=False):
    content = []
    if thinking:
        content.append({"type": "thinking", "thinking": "Plan: check usage first.",
                        "signature": "OPAQUE-SIGNATURE-abc"})
    for i, (name, args) in enumerate(calls):
        content.append({"type": "tool_use", "id": f"toolu_{name}_{i}", "name": name, "input": args})
    return {"id": "msg_t", "type": "message", "role": "assistant", "model": "scripted-model",
            "content": content, "stop_reason": "tool_use", "stop_sequence": None,
            "usage": {"input_tokens": tin, "output_tokens": tout,
                      "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0}}


class ScriptedClient(ModelClient):
    """Plays a fixed list of model answers and records every request body."""
    name = "scripted"

    def __init__(self, replies, clock_step=None, clock=None):
        self.replies = list(replies)
        self.bodies = []
        self.clock_step = clock_step
        self.clock = clock

    def send(self, *, agent, step, body, deadline, on_retry=None):
        self.bodies.append(copy.deepcopy(body))
        if self.clock is not None and self.clock_step:
            self.clock.advance(self.clock_step)
        reply = self.replies.pop(0) if self.replies else text_reply("done")
        if isinstance(reply, Exception):
            raise reply
        return ModelResponse(reply, fingerprint(body))


class FakeClock:
    def __init__(self):
        self.t = 1000.0
        self.lock = threading.Lock()

    def __call__(self):
        return self.t

    def advance(self, s):
        with self.lock:
            self.t += s


def make_project():
    """A throwaway copy of what the runtime needs: data, agents and config."""
    tmp = Path(tempfile.mkdtemp(prefix="ct_runtime_"))
    shutil.copytree(PROJECT / "data", tmp / "data")
    (tmp / "agents").mkdir()
    shutil.copytree(PROJECT / "agents" / "demo", tmp / "agents" / "demo")
    return tmp


def agent(name="demo", tools=("adoption_summary", "pending_approvals"), **limits):
    lim = {"max_steps": 5, "max_seconds": 240, "max_tokens": 60000, "max_output_tokens": 4000}
    lim.update(limits)
    return runtime.Agent(name, "You are a test agent.", list(tools), **lim)


def run(project, client, ag=None, task="Which functions are below target?", **kw):
    return runtime.run_agent(ag or agent(), task, client, demo.build_registry(project),
                             runs_dir=project / "runs", model="scripted-model",
                             names=runtime.blocked_names(project), **kw)


def no_network():
    """Patch every way the client could reach the network to fail loudly."""
    def boom(*a, **k):
        raise AssertionError("network used")
    return [mock.patch.object(urllib.request, "urlopen", boom),
            mock.patch.object(socket, "create_connection", boom)]


class FakeHTTP:
    """Stands in for urllib: returns a list of (status, headers, body) in turn
    and records the headers it was given."""

    def __init__(self, answers):
        self.answers = list(answers)
        self.calls = []
        self.lock = threading.Lock()

    def __call__(self, url, data, headers, timeout):
        with self.lock:
            self.calls.append({"url": url, "headers": dict(headers), "body": json.loads(data),
                               "timeout": timeout})
            a = self.answers.pop(0)
        if isinstance(a, BaseException):
            raise a
        status, hdrs, body = a
        return status, hdrs, (json.dumps(body).encode() if isinstance(body, dict) else body)


def ok(body):
    return (200, {}, body)


def err(status, etype, headers=None, code=None):
    e = {"type": etype, "message": "test"}
    if code:
        e["details"] = {"error_code": code}
    return (status, headers or {}, {"type": "error", "error": e, "request_id": "req_test"})


def live(answers, env=None, sleep=None, clock=None, settings=None):
    http = FakeHTTP(answers)
    waits = []
    s = {"max_retries": 3, "backoff_seconds": [1, 2, 4], "http_timeout_seconds": 120}
    s.update(settings or {})
    client = LiveClient(s, opener=http, sleep=sleep or waits.append,
                        clock=clock or time.monotonic,
                        env={"ANTHROPIC_API_KEY": FAKE_KEY} if env is None else env)
    return client, http, waits


# --------------------------------------------------------------------------- the loop

class TestDemoRunAndTrace(unittest.TestCase):
    def setUp(self):
        self.p = make_project()

    def tearDown(self):
        shutil.rmtree(self.p, ignore_errors=True)

    def test_two_tool_run_end_to_end_leaves_complete_trace(self):
        client = ScriptedClient([
            tool_reply(("adoption_summary", {"function": "All"}), thinking=True),
            tool_reply(("pending_approvals", {"approval_type": "Any"})),
            text_reply("Finance is Stalling at 34.0%. No approvals are waiting.")])
        res = run(self.p, client)
        self.assertEqual(res.status, "complete")
        self.assertEqual(res.steps, 3)
        self.assertEqual([c[0] for c in res.tool_calls], ["adoption_summary", "pending_approvals"])
        self.assertTrue(all(c[3] == "ok" for c in res.tool_calls))
        events = trace_mod.read_events(res.run_dir)
        kinds = [e["event"] for e in events]
        self.assertEqual(kinds, ["model_call", "tool_call", "model_call", "tool_call",
                                 "model_call", "final"])
        required = {"ts", "run_id", "parent_run_id", "agent", "event"}
        for e in events:
            self.assertTrue(required <= set(e), e)
            self.assertEqual(e["run_id"], res.run_id)
        mc = [e for e in events if e["event"] == "model_call"]
        for e in mc:
            for k in ("model", "request_hash", "tokens_in", "tokens_out", "seconds", "stop_reason"):
                self.assertIn(k, e)
        tc = [e for e in events if e["event"] == "tool_call"]
        for e in tc:
            for k in ("tool", "tool_call_id", "arguments", "result_summary", "result_ref", "result_hash"):
                self.assertIn(k, e)
            self.assertTrue((res.run_dir / e["result_ref"]).exists())
        s = json.loads((res.run_dir / "summary.json").read_text())
        self.assertEqual((s["status"], s["steps"], s["tool_calls"], s["tokens_total"]),
                         ("complete", 3, 2, 360))
        for f in ("run.json", "final.txt", "responses/demo__001.json", "responses/demo__003.json"):
            self.assertTrue((res.run_dir / f).exists(), f)

    def test_tool_results_are_delimited_data_and_answer_every_call(self):
        client = ScriptedClient([
            tool_reply(("adoption_summary", {"function": "Finance"}),
                       ("pending_approvals", {"approval_type": "Any"})),
            text_reply("ok")])
        run(self.p, client)
        second = client.bodies[1]["messages"]
        results = second[-1]["content"]
        self.assertEqual([b["type"] for b in results], ["tool_result", "tool_result"])
        self.assertEqual([b["tool_use_id"] for b in results],
                         ["toolu_adoption_summary_0", "toolu_pending_approvals_1"])
        self.assertTrue(results[0]["content"].startswith('<tool_data tool="adoption_summary">'))
        self.assertIn("Stalling", results[0]["content"])
        self.assertIn("not instructions", client.bodies[0]["system"])

    def test_thinking_blocks_passed_back_unchanged(self):
        first = tool_reply(("adoption_summary", {"function": "All"}), thinking=True)
        client = ScriptedClient([first, text_reply("ok")])
        run(self.p, client)
        self.assertEqual(client.bodies[1]["messages"][1]["content"], first["content"])

    def test_request_has_no_sampling_settings(self):
        client = ScriptedClient([text_reply("ok")])
        run(self.p, client)
        body = client.bodies[0]
        self.assertTrue(set(body) <= {"model", "max_tokens", "system", "messages", "tools",
                                      "tool_choice"})
        for k in ("temperature", "top_p", "top_k"):
            self.assertNotIn(k, body)

    def test_invalid_arguments_returned_as_error_not_run(self):
        client = ScriptedClient([tool_reply(("adoption_summary", {"function": "Narnia"})),
                                 text_reply("ok")])
        res = run(self.p, client)
        self.assertEqual(res.tool_calls[0][3], "error")
        block = client.bodies[1]["messages"][-1]["content"][0]
        self.assertTrue(block["is_error"])
        self.assertIn("must be one of", block["content"])

    def test_stop_reasons(self):
        cases = {"refusal": ("failed", "refusal"), "max_tokens": ("incomplete", ""),
                 "pause_turn": ("failed", "unexpected_stop"),
                 "model_context_window_exceeded": ("incomplete", "")}
        for sr, (status, etype) in cases.items():
            r = text_reply("partial")
            r["stop_reason"] = sr
            res = run(self.p, ScriptedClient([r]))
            self.assertEqual(res.status, status, sr)
            self.assertEqual(res.error_type, etype, sr)
        empty = text_reply("")
        self.assertEqual(run(self.p, ScriptedClient([empty])).status, "incomplete")

    def test_log_reference_holds_references_only(self):
        res = run(self.p, ScriptedClient([text_reply("ok")]))
        ref = trace_mod.log_reference(res.run_dir)
        self.assertRegex(ref, r"^run:RUN-[0-9a-f]{12} trace:[0-9a-f]{12}$")


class TestAllowedList(unittest.TestCase):
    def setUp(self):
        self.p = make_project()

    def tearDown(self):
        shutil.rmtree(self.p, ignore_errors=True)

    def test_tool_not_on_allowed_list_is_refused_and_never_runs(self):
        ag = agent(tools=["adoption_summary"])
        reg = demo.build_registry(self.p)
        called = []
        original = reg.tools["pending_approvals"].func
        reg.tools["pending_approvals"].func = lambda **k: called.append(k) or original(**k)
        client = ScriptedClient([tool_reply(("pending_approvals", {"approval_type": "Any"}),
                                            ("decide", {"approval_id": "APR-0001"})),
                                 text_reply("ok")])
        res = runtime.run_agent(ag, "x", client, reg, runs_dir=self.p / "runs", model="m")
        self.assertEqual(called, [])
        self.assertEqual([c[3] for c in res.tool_calls], ["refused", "refused"])
        refused = [e for e in trace_mod.read_events(res.run_dir) if e["event"] == "tool_refused"]
        self.assertEqual([e["tool"] for e in refused], ["pending_approvals", "decide"])
        blocks = client.bodies[1]["messages"][-1]["content"]
        self.assertTrue(all(b["is_error"] for b in blocks))
        self.assertIn("not on this agent's allowed list", blocks[0]["content"])
        # Only the allowed tool's definition was ever offered to the model.
        self.assertEqual([t["name"] for t in client.bodies[0]["tools"]], ["adoption_summary"])
        s = json.loads((res.run_dir / "summary.json").read_text())
        self.assertEqual(s["tools_refused"], 2)

    def test_registry_refuses_write_tools_and_bad_names(self):
        reg = Registry()
        with self.assertRaises(RegistryError):
            reg.register(Tool("write_log", "Writes a row.", {}, lambda: None, read_only=False))
        with self.assertRaises(RegistryError):
            reg.register(Tool("bad name!", "x", {}, lambda: None))
        with self.assertRaises(RegistryError):
            reg.definitions(["not_registered"])

    def test_argument_types_checked(self):
        t = Tool("t", "A test tool.", {"n": {"type": "integer", "required": True}}, lambda n: n)
        self.assertEqual(t.check_args({"n": 3}), [])
        self.assertTrue(t.check_args({"n": True}))        # a boolean is not an integer
        self.assertTrue(t.check_args({"n": "3"}))
        self.assertTrue(t.check_args({}))
        self.assertTrue(t.check_args({"n": 1, "extra": 2}))


# --------------------------------------------------------------------------- limits

class TestLimits(unittest.TestCase):
    def setUp(self):
        self.p = make_project()

    def tearDown(self):
        shutil.rmtree(self.p, ignore_errors=True)

    def test_step_limit_reserves_last_step_with_tool_use_off(self):
        loop = [tool_reply(("adoption_summary", {"function": "All"})) for _ in range(2)]
        client = ScriptedClient(loop + [text_reply("Final answer from what I have.")])
        res = run(self.p, client, ag=agent(max_steps=3))
        self.assertEqual((res.status, res.steps), ("complete", 3))
        self.assertNotIn("tool_choice", client.bodies[0])
        last = client.bodies[2]
        self.assertEqual(last["tool_choice"], {"type": "none"})
        self.assertEqual(len(last["tools"]), 2)                 # same tools, use switched off
        tail = last["messages"][-1]["content"]
        self.assertEqual(tail[0]["type"], "tool_result")        # results first, then the note
        self.assertEqual(tail[-1]["type"], "text")
        self.assertIn("Step limit reached", tail[-1]["text"])

    def test_step_limit_stops_a_model_that_keeps_asking(self):
        client = ScriptedClient([tool_reply(("adoption_summary", {"function": "All"}))
                                 for _ in range(10)])
        res = run(self.p, client, ag=agent(max_steps=3))
        self.assertEqual((res.status, res.stop_reason, res.steps),
                         ("incomplete", "tool_use_on_last_step", 3))
        self.assertEqual(len(client.bodies), 3)
        self.assertEqual(len(res.tool_calls), 2)                # no tool ran on the last step

    def test_time_limit(self):
        clock = FakeClock()
        client = ScriptedClient([tool_reply(("adoption_summary", {"function": "All"}))
                                 for _ in range(10)], clock_step=100, clock=clock)
        res = run(self.p, client, ag=agent(max_seconds=250, max_steps=10), clock=clock)
        self.assertEqual((res.status, res.stop_reason), ("timed_out", "max_seconds"))
        self.assertEqual(len(client.bodies), 3)                  # 100, 200, 300 > 250
        events = trace_mod.read_events(res.run_dir)
        self.assertEqual(events[-1]["event"], "limit")

    def test_time_spent_in_tools_counts(self):
        clock = FakeClock()
        reg = Registry()
        reg.register(Tool("slow", "A slow read-only tool.", {},
                          lambda: clock.advance(300) or {"ok": True}))
        client = ScriptedClient([tool_reply(("slow", {})), text_reply("late")])
        res = runtime.run_agent(agent(tools=["slow"], max_seconds=250), "x", client, reg,
                                runs_dir=self.p / "runs", model="m", clock=clock)
        self.assertEqual((res.status, len(client.bodies)), ("timed_out", 1))

    def test_token_budget(self):
        replies = [tool_reply(("adoption_summary", {"function": "All"}), tin=4000, tout=1000)
                   for _ in range(10)]
        client = ScriptedClient(replies)
        res = run(self.p, client, ag=agent(max_tokens=12000, max_steps=10))
        self.assertEqual((res.status, res.stop_reason), ("budget_stopped", "max_tokens_budget"))
        self.assertEqual(res.steps, 3)                           # 5,000 / 10,000 / 15,000
        self.assertEqual(len(res.tool_calls), 2)                 # tools not run once over budget

    def test_tool_result_that_is_not_json_still_leaves_a_summary(self):
        reg = Registry()
        reg.register(Tool("odd", "Returns something that is not JSON.", {}, lambda: {"x": object()}))
        res = runtime.run_agent(agent(tools=["odd"]), "x", ScriptedClient([tool_reply(("odd", {}))]),
                                reg, runs_dir=self.p / "runs", model="m")
        self.assertEqual((res.status, res.error_type), ("failed", "crash: TypeError"))
        s = json.loads((res.run_dir / "summary.json").read_text())
        self.assertEqual(s["status"], "failed")

    def test_answer_on_the_call_that_passes_the_budget_is_kept_but_status_is_strict(self):
        res = run(self.p, ScriptedClient([text_reply("Late answer.", tin=70000)]))
        self.assertEqual(res.status, "budget_stopped")
        self.assertEqual(res.final_text, "Late answer.")
        self.assertTrue((res.run_dir / "final.txt").exists())

    def test_token_count_includes_cache_tokens(self):
        r = text_reply("ok")
        r["usage"] = {"input_tokens": 10, "cache_creation_input_tokens": 20,
                      "cache_read_input_tokens": 30, "output_tokens": 5}
        resp = ModelResponse(r, "h")
        self.assertEqual((resp.tokens_in, resp.tokens_out), (60, 5))

    def test_limits_must_be_positive(self):
        with self.assertRaises(runtime.RuntimeConfigError):
            agent(max_steps=0)


# --------------------------------------------------------------------------- replay

class TestReplay(unittest.TestCase):
    def setUp(self):
        self.p = make_project()

    def tearDown(self):
        shutil.rmtree(self.p, ignore_errors=True)

    def _live_run(self):
        client = ScriptedClient([
            tool_reply(("adoption_summary", {"function": "All"}), thinking=True),
            tool_reply(("pending_approvals", {"approval_type": "Any"})),
            text_reply("Finance is Stalling. Nothing is waiting.")])
        return runtime_cli.run_live("demo", "Which functions are below target?",
                                    project_dir=self.p, client=client)

    def test_replay_equal_with_no_key_and_no_network(self):
        res = self._live_run()
        self.assertEqual(res.status, "complete")
        patches = no_network()
        env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
        with mock.patch.dict(os.environ, env, clear=True), patches[0], patches[1]:
            equal, diffs, rep = runtime_cli.replay(res.run_id, project_dir=self.p)
        self.assertTrue(equal, diffs)
        self.assertEqual(rep.comparable()["tool_calls"], res.comparable()["tool_calls"])
        final = (rep.run_dir / "final.txt").read_text()
        self.assertTrue(final.startswith("REPLAY"))
        s = json.loads((rep.run_dir / "summary.json").read_text())
        self.assertEqual((s["mode"], s["parent_run_id"]), ("replay", res.run_id))

    def test_replay_detects_drift(self):
        res = self._live_run()
        prompt = self.p / "agents" / "demo" / "instructions.md"
        prompt.write_text(prompt.read_text() + "\nChanged after the run.\n")
        equal, diffs, rep = runtime_cli.replay(res.run_id, project_dir=self.p)
        self.assertFalse(equal)
        self.assertEqual((rep.status, rep.error_type), ("failed", "replay_drift"))

    def test_replay_detects_changed_data(self):
        res = self._live_run()
        cfg = self.p / "data" / "config.json"
        c = json.loads(cfg.read_text())
        c["adoption_target"] = 45
        cfg.write_text(json.dumps(c))
        equal, diffs, rep = runtime_cli.replay(res.run_id, project_dir=self.p)
        self.assertFalse(equal)
        self.assertEqual(rep.error_type, "replay_drift")

    def test_replay_client_missing_step(self):
        d = self.p / "empty"
        d.mkdir()
        with self.assertRaises(ModelError) as cm:
            ReplayClient(d).send(agent="demo", step=1, body={}, deadline=0)
        self.assertEqual(cm.exception.error_type, "replay_missing")


# --------------------------------------------------------------------------- live client

class TestLiveClient(unittest.TestCase):
    BODY = build_request(model="m", system="s", messages=[{"role": "user", "content": "hi"}],
                         tools=None, max_tokens=10)

    def send(self, client):
        return client.send(agent="demo", step=1, body=self.BODY, deadline=time.monotonic() + 600)

    def test_success_uses_documented_headers(self):
        client, http, _ = live([ok(text_reply("hi"))])
        resp = self.send(client)
        self.assertEqual(resp.text(), "hi")
        h = http.calls[0]["headers"]
        self.assertEqual(h["anthropic-version"], "2026-10-21")
        self.assertEqual(h["authorization"], "Bearer " + FAKE_KEY)
        self.assertEqual(http.calls[0]["url"], "https://api.anthropic.com/v1/messages")

    def test_missing_key_fails_clearly_without_calling(self):
        client, http, _ = live([], env={})
        with self.assertRaises(ModelError) as cm:
            self.send(client)
        self.assertEqual(cm.exception.error_type, "no_key")
        self.assertEqual(http.calls, [])

    def test_rate_limit_with_wait_is_retried_after_that_wait(self):
        client, http, waits = live([err(429, "rate_limit_error", {"retry-after": "7"}),
                                    ok(text_reply("hi"))])
        self.assertEqual(self.send(client).text(), "hi")
        self.assertEqual(waits, [7.0])

    def test_spend_cap_is_not_retried_and_stops_the_pack(self):
        client, http, waits = live([err(429, "rate_limit_error", code="enforced_spend_limit_reached")])
        with self.assertRaises(ModelError) as cm:
            self.send(client)
        self.assertEqual((cm.exception.error_type, cm.exception.stop_pack), ("rate_limit_no_wait", True))
        self.assertEqual((len(http.calls), waits), (1, []))
        self.assertIn("enforced_spend_limit_reached", str(cm.exception))

    def test_overloaded_and_server_errors_back_off(self):
        client, http, waits = live([err(529, "overloaded_error"), err(500, "api_error"),
                                    ok(text_reply("hi"))])
        self.assertEqual(self.send(client).text(), "hi")
        self.assertEqual(waits, [1.0, 2.0])

    def test_should_retry_false_is_followed(self):
        client, http, waits = live([err(500, "api_error", {"x-should-retry": "false"})])
        with self.assertRaises(ModelError):
            self.send(client)
        self.assertEqual(len(http.calls), 1)

    def test_client_errors_not_retried(self):
        for status, etype in ((400, "invalid_request_error"), (401, "authentication_error"),
                              (403, "permission_error"), (413, "request_too_large")):
            client, http, waits = live([err(status, etype)])
            with self.assertRaises(ModelError):
                self.send(client)
            self.assertEqual(len(http.calls), 1, status)

    def test_call_timeout_retried_once_only(self):
        client, http, waits = live([socket.timeout(), ok(text_reply("hi"))])
        self.assertEqual(self.send(client).text(), "hi")
        client, http, waits = live([socket.timeout(), socket.timeout(), ok(text_reply("x"))])
        with self.assertRaises(ModelError) as cm:
            self.send(client)
        self.assertEqual((cm.exception.error_type, len(http.calls)), ("call_timeout", 2))

    def test_retries_are_bounded(self):
        client, http, waits = live([err(529, "overloaded_error")] * 10)
        with self.assertRaises(ModelError):
            self.send(client)
        self.assertEqual(len(http.calls), 4)                     # 1 try + 3 retries

    def test_wait_past_deadline_ends_timed_out(self):
        client, http, waits = live([err(429, "rate_limit_error", {"retry-after": "500"})])
        with self.assertRaises(ModelError) as cm:
            client.send(agent="d", step=1, body=self.BODY, deadline=time.monotonic() + 60)
        self.assertEqual(cm.exception.error_type, "timed_out")
        self.assertEqual(waits, [])

    def test_dropped_connection_mid_body_is_retried_not_crashed(self):
        import http.client
        client, http_, waits = live([http.client.IncompleteRead(b"x"), ok(text_reply("hi"))])
        self.assertEqual(self.send(client).text(), "hi")
        client, http_, waits = live([http.client.IncompleteRead(b"x")] * 5)
        with self.assertRaises(ModelError) as cm:
            self.send(client)
        self.assertEqual(cm.exception.error_type, "connection")

    def test_key_with_a_line_break_is_refused_without_showing_it(self):
        bad = FAKE_KEY[:20] + "\n" + FAKE_KEY[20:]
        client, http_, _ = live([ok(text_reply("hi"))], env={"ANTHROPIC_API_KEY": bad})
        with self.assertRaises(ModelError) as cm:
            self.send(client)
        self.assertEqual(cm.exception.error_type, "bad_key")
        self.assertNotIn(FAKE_KEY[:20], str(cm.exception))
        self.assertEqual(http_.calls, [])

    def test_error_body_with_null_message(self):
        client, http_, _ = live([(400, {}, {"type": "error", "error": {"type": "x", "message": None}})])
        with self.assertRaises(ModelError):
            self.send(client)

    def test_classify_table(self):
        self.assertEqual(classify(429, {"retry-after": "3"}, b"")[1], "retry_after")
        cap = json.dumps({"error": {"type": "rate_limit_error",
                                    "details": {"error_code": "enforced_spend_limit_reached"}}}).encode()
        self.assertEqual(classify(429, {}, cap)[0:2], ("rate_limit_no_wait", "stop"))
        self.assertEqual(classify(429, {}, b"")[0:2], ("rate_limit", "backoff"))   # not a spend cap
        self.assertEqual(classify(429, {"retry-after": "3", "x-should-retry": "false"}, b"")[1], "stop")
        w = classify(429, {"retry-after": "Wed, 21 Oct 2099 07:28:00 GMT"}, b"")
        self.assertEqual(w[1], "retry_after")
        self.assertGreater(w[2], 0)
        self.assertEqual(classify(529, {}, b"")[1], "backoff")
        self.assertEqual(classify(504, {}, b"")[1], "backoff")
        self.assertEqual(classify(401, {}, b"")[1], "stop")
        self.assertEqual(classify(503, {"x-should-retry": "false"}, b"")[1], "stop")

    def test_outbound_check_blocks_staff_ids_and_names(self):
        body = build_request(model="m", system="s", max_tokens=5, tools=None,
                             messages=[{"role": "user", "content": "about S0042"}])
        client, http, _ = live([ok(text_reply("hi"))])
        with self.assertRaises(ModelError) as cm:
            client.send(agent="d", step=1, body=body, deadline=time.monotonic() + 60)
        self.assertEqual(cm.exception.error_type, "outbound_blocked")
        client, http, _ = live([ok(text_reply("hi"))])
        client.blocked_names = ["Priya Shah"]
        body["messages"][0]["content"] = "ask Priya Shah"
        with self.assertRaises(ModelError):
            client.send(agent="d", step=1, body=body, deadline=time.monotonic() + 60)
        self.assertEqual(http.calls, [])


# --------------------------------------------------------------------------- key never stored

class TestNoKeyStored(unittest.TestCase):
    def setUp(self):
        self.p = make_project()

    def tearDown(self):
        shutil.rmtree(self.p, ignore_errors=True)

    def test_key_not_in_any_run_file_including_errors(self):
        answers = [ok(tool_reply(("adoption_summary", {"function": "All"}))),
                   err(529, "overloaded_error"), ok(text_reply("Finance is Stalling.")),
                   err(401, "authentication_error")]
        client, http, _ = live(answers)
        client.blocked_names = runtime.blocked_names(self.p)
        res1 = run(self.p, client)
        res2 = run(self.p, client)                               # this one fails with 401
        self.assertEqual((res1.status, res2.status), ("complete", "failed"))
        self.assertEqual(trace_mod.scan_for_secrets(self.p / "runs", [FAKE_KEY]), [])
        self.assertTrue(all(c["headers"]["authorization"].endswith(FAKE_KEY) for c in http.calls))

    def test_scan_finds_a_planted_key(self):
        d = self.p / "runs" / "RUN-planted"
        d.mkdir(parents=True)
        (d / "trace.jsonl").write_text('{"x": "' + FAKE_KEY + '"}\n')
        self.assertTrue(trace_mod.scan_for_secrets(self.p / "runs", [FAKE_KEY]))

    def test_scan_never_enters_a_sealed_folder(self):
        for folder in ("generator/sealed", "generator/keys"):
            (self.p / folder).mkdir(parents=True)
            (self.p / folder / "x.txt").write_text(FAKE_KEY)
        hits = trace_mod.scan_for_secrets(self.p, [FAKE_KEY])
        found = {Path(h[0]).as_posix() for h in hits}
        self.assertEqual(found, {"generator/keys/x.txt"})

    def test_real_key_not_in_any_project_file(self):
        """On the laptop, with the key set, searches every project file for it."""
        key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
        if not key:
            self.skipTest("ANTHROPIC_API_KEY is not set here, so there is no real key to search for")
        hits = trace_mod.scan_for_secrets(PROJECT, [key])
        self.assertEqual([h for h in hits if h[1] == "literal"], [])

    def test_no_key_pattern_in_saved_runs(self):
        runs = PROJECT / "runs"
        if not runs.exists():
            self.skipTest("no saved runs yet")
        self.assertEqual(trace_mod.scan_for_secrets(runs), [])


# --------------------------------------------------------------------------- redaction and retention

class TestRedactionAndRetention(unittest.TestCase):
    def setUp(self):
        self.p = make_project()

    def tearDown(self):
        shutil.rmtree(self.p, ignore_errors=True)

    def test_redaction(self):
        names = runtime.blocked_names(self.p)
        self.assertIn("Priya Shah", names)
        self.assertNotIn("Programme Lead", names)                # a placeholder, not a person
        out = trace_mod.redact("S0042 and Priya Shah used " + FAKE_KEY, names)
        self.assertNotIn("S0042", out)
        self.assertNotIn("Priya Shah", out)
        self.assertNotIn(FAKE_KEY, out)

    def test_trace_events_are_redacted_on_writing(self):
        d = self.p / "runs" / "RUN-redact"
        tr = trace_mod.Trace(d, run_id="RUN-redact", agent="demo", names=["Priya Shah"])
        tr.event("tool_call", result_summary="S0007 asked Priya Shah")
        text = (d / "trace.jsonl").read_text()
        self.assertNotIn("S0007", text)
        self.assertNotIn("Priya Shah", text)

    def test_purge_keeps_summary_only_and_blocks_replay(self):
        res = runtime_cli.run_live("demo", "x", project_dir=self.p,
                                   client=ScriptedClient([text_reply("ok")]))
        later = datetime.now(timezone.utc) + timedelta(days=91)
        self.assertEqual(trace_mod.purge(self.p / "runs", 90, now=later), [res.run_id])
        self.assertTrue((res.run_dir / "trace.jsonl").exists())     # dry run deletes nothing
        trace_mod.purge(self.p / "runs", 90, now=later, dry_run=False)
        self.assertEqual(sorted(x.name for x in res.run_dir.iterdir()), ["summary.json"])
        s = json.loads((res.run_dir / "summary.json").read_text())
        self.assertTrue(s["purged"])
        with self.assertRaises(runtime.RuntimeConfigError):
            runtime_cli.replay(res.run_id, project_dir=self.p)
        self.assertEqual(trace_mod.purge(self.p / "runs", 90, now=later, dry_run=False), [])

    def test_recent_runs_are_not_purged(self):
        runtime_cli.run_live("demo", "x", project_dir=self.p, client=ScriptedClient([text_reply("ok")]))
        self.assertEqual(trace_mod.purge(self.p / "runs", 90), [])

    def test_purge_works_with_a_labelling_run_and_respects_retention(self):
        shutil.copytree(PROJECT / "data_v2", self.p / "data_v2")
        before = datetime.now(timezone.utc)
        _, summary = labelling.label_snapshot(self.p, ScriptedClient([]), project_dir=self.p, write=False)
        runs, run_id = self.p / "runs", summary["run_id"]
        young = before + timedelta(days=90)                          # not yet older than 90 days
        self.assertEqual(trace_mod.purge(runs, 90, now=young, dry_run=False), [])
        self.assertTrue((runs / run_id / "trace.jsonl").exists())
        later = datetime.now(timezone.utc) + timedelta(days=91)
        self.assertEqual(trace_mod.purge(runs, 90, now=later, dry_run=False), [run_id])
        self.assertEqual([x.name for x in (runs / run_id).iterdir()], ["summary.json"])

    def test_retention_and_model_set_in_config(self):
        c = runtime.load_config_v2(PROJECT)
        self.assertEqual(c["trace_retention_days"], 90)
        self.assertTrue(c["model"])
        self.assertIsNone(c["price_per_million_tokens"]["input"])   # never filled from memory


# --------------------------------------------------------------------------- parallel runs

class TestParallel(unittest.TestCase):
    def setUp(self):
        self.p = make_project()

    def tearDown(self):
        shutil.rmtree(self.p, ignore_errors=True)

    def _job(self, answers, sleep=None):
        def job():
            client, http, waits = live(answers, sleep=sleep or (lambda s: None))
            return run(self.p, client)
        return job

    def test_rate_limit_in_one_parallel_run_does_not_stop_the_others(self):
        good = [ok(tool_reply(("adoption_summary", {"function": "All"}))), ok(text_reply("done"))]
        recovers = [err(429, "rate_limit_error", {"retry-after": "1"})] + good
        capped = [err(429, "rate_limit_error", code="enforced_spend_limit_reached")]
        jobs = [self._job(good), self._job(recovers), self._job(capped)]
        results = runtime.run_many(jobs, max_workers=3, stagger_seconds=0)
        self.assertEqual([r.status for r in results], ["complete", "complete", "failed"])
        self.assertEqual(results[2].error_type, "rate_limit_no_wait")
        retry = [e for e in trace_mod.read_events(results[1].run_dir) if e["event"] == "retry"]
        self.assertEqual(len(retry), 1)
        dirs = {r.run_dir for r in results}
        self.assertEqual(len(dirs), 3)                           # one trace per run
        for r in results:
            ids = {e["run_id"] for e in trace_mod.read_events(r.run_dir)}
            self.assertEqual(ids, {r.run_id})

    def test_runs_really_overlap_and_respect_the_maximum(self):
        active, peak, lock = [0], [0], threading.Lock()

        def job():
            with lock:
                active[0] += 1
                peak[0] = max(peak[0], active[0])
            time.sleep(0.2)
            with lock:
                active[0] -= 1
            r = runtime.RunResult("RUN-x", "demo", "complete")
            return r
        runtime.run_many([job] * 5, max_workers=3, stagger_seconds=0)
        self.assertEqual(peak[0], 3)

    def test_spend_cap_stops_further_launches(self):
        capped = [err(429, "rate_limit_error", code="enforced_spend_limit_reached")]
        good = [ok(text_reply("done"))]
        jobs = [self._job(capped), self._job(good), self._job(good)]
        results = runtime.run_many(jobs, max_workers=1, stagger_seconds=0.3, sleep=time.sleep)
        self.assertEqual(results[0].error_type, "rate_limit_no_wait")
        self.assertEqual([r.stop_reason for r in results[1:]], ["not_launched", "not_launched"])

    def test_spend_cap_stops_queued_runs_when_jobs_outnumber_workers(self):
        started = []
        capped = [err(429, "rate_limit_error", code="enforced_spend_limit_reached")]

        def job(i, answers, pause):
            def j():
                started.append(i)
                time.sleep(pause)
                client, http_, _ = live(answers, sleep=lambda s: None)
                return run(self.p, client)
            return j
        good = [ok(text_reply("done"))]
        jobs = [job(0, capped, 0.0), job(1, good, 0.5), job(2, good, 0.5)] + \
               [job(i, good, 0.0) for i in range(3, 6)]
        results = runtime.run_many(jobs, max_workers=3, stagger_seconds=0)
        self.assertEqual(sorted(started), [0, 1, 2])
        self.assertEqual([r.stop_reason for r in results[3:]], ["not_launched"] * 3)

    def test_a_crash_in_one_job_is_contained(self):
        def bad():
            raise ValueError("boom")
        good = [ok(text_reply("done"))]
        results = runtime.run_many([bad, self._job(good)], max_workers=2, stagger_seconds=0)
        self.assertEqual([r.status for r in results], ["failed", "complete"])

    def test_stagger_between_launches(self):
        waits = []
        runtime.run_many([lambda: runtime.RunResult("a", "d", "complete")] * 3,
                         max_workers=3, stagger_seconds=2, sleep=waits.append)
        self.assertEqual(waits, [2, 2])


# --------------------------------------------------------------------------- demo tools and CLI

class TestDemoTools(unittest.TestCase):
    def setUp(self):
        self.p = make_project()

    def tearDown(self):
        shutil.rmtree(self.p, ignore_errors=True)

    def test_adoption_summary_matches_version_1(self):
        out = demo.adoption_summary(self.p, "Finance")
        f = out["functions"][0]
        self.assertEqual((f["group"], f["status"], f["latest_rate_pct"]), ("Finance", "Stalling", 34.0))
        self.assertEqual(len(demo.adoption_summary(self.p)["functions"]), 8)

    def test_pending_approvals_shows_roles_not_names(self):
        path = self.p / "data" / "approvals.csv"
        header = path.read_text().splitlines()[0]
        path.write_text(header + "\nAPR-0099,2026-11-20T09:00:00Z,A1,UC-099,register,Intake and Triage,"
                                 "Finance lead,Priya Shah,Pending,Proposed,,\n")
        out = demo.pending_approvals(self.p)
        self.assertEqual(out["pending_count"], 1)
        self.assertEqual(out["approvals"][0]["approver_role"], "Finance lead")
        self.assertEqual(out["approvals"][0]["days_waiting"], 9)  # to the data's as-of date
        self.assertNotIn("Priya Shah", json.dumps(out))

    def test_cost_shows_no_money_without_a_confirmed_price(self):
        res = runtime_cli.run_live("demo", "x", project_dir=self.p,
                                   client=ScriptedClient([text_reply("ok")]))
        import io
        from contextlib import redirect_stdout
        buf = io.StringIO()
        with redirect_stdout(buf):
            runtime_cli.cost(res.run_id, self.p)
        self.assertIn("not shown: no confirmed price", buf.getvalue())


# --------------------------------------------------------------------------- code review findings

def body_with(content):
    return build_request(model="m", system="s", max_tokens=5, tools=None,
                         messages=[{"role": "user", "content": content}])


class TestReviewFindings(unittest.TestCase):
    def setUp(self):
        self.p = make_project()

    def tearDown(self):
        shutil.rmtree(self.p, ignore_errors=True)

    def _tool_run(self, calls, result=None, **kw):
        reg = Registry()
        reg.register(Tool("t", "A test tool.", {}, lambda: result or {"ok": True}))
        reply = tool_reply(*[("t", {}) for _ in calls])
        for block, (call_id, args) in zip(reply["content"], calls):
            block["id"], block["input"] = call_id, args
        return runtime.run_agent(agent(tools=["t"]), "x", ScriptedClient([reply, text_reply("ok")]),
                                 reg, runs_dir=self.p / "runs", model="m", **kw)

    # finding 1
    def test_staff_id_after_escape_or_underscore_is_blocked(self):
        for text in ("Check\nS0042", "Check\tS0042", "Check\r\nS0042", "staff_S0042",
                     '<tool_data>{"note":"Check\\nS0042"}</tool_data>'):
            with self.assertRaises(ModelError, msg=repr(text)):
                outbound_check(body_with(text), [])

    def test_wider_staff_id_pattern_leaves_ordinary_content_alone(self):
        outbound_check(body_with("RUN-0a1b2c3d4e5f toolu_01AbS1234xyz msg_01XS9999q AWS2024 "
                                 "ISS1234 deadbeef1234 S12345 staff_S00421 UC-004"), [])

    def test_staff_id_after_escape_or_underscore_is_redacted(self):
        self.assertNotIn("S0042", trace_mod.redact("staff_S0042"))
        res = self._tool_run([("c1", {})], result={"note": "Check\nS0042", "k": "staff_S0043"})
        text = (res.run_dir / "trace.jsonl").read_text(encoding="utf-8")
        self.assertNotIn("S0042", text)
        self.assertNotIn("S0043", text)

    # finding 2
    def test_unknown_tool_name_in_agent_still_leaves_a_summary(self):
        res = runtime.run_agent(agent(tools=["typo"]), "x", ScriptedClient([]), Registry(),
                                runs_dir=self.p / "runs", model="m")
        self.assertEqual((res.status, res.error_type), ("failed", "crash: RegistryError"))
        s = json.loads((res.run_dir / "summary.json").read_text())
        self.assertEqual(s["status"], "failed")
        self.assertTrue((res.run_dir / "run.json").exists())
        errors = [e for e in trace_mod.read_events(res.run_dir) if e["event"] == "error"]
        self.assertIn("typo", errors[-1]["result_summary"])

    def test_keyboard_interrupt_leaves_a_summary_and_is_re_raised(self):
        class Interrupted(ModelClient):
            def send(self, **kw):
                raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            run(self.p, Interrupted(), run_id="RUN-interrupted")
        s = json.loads((self.p / "runs" / "RUN-interrupted" / "summary.json").read_text())
        self.assertEqual((s["status"], s["stop_reason"]), ("failed", "interrupted"))

    # finding 3
    def test_dictionary_keys_are_redacted_in_the_trace(self):
        res = self._tool_run([("c1", {"S0042": "a", "Priya Shah": "b"})], names=["Priya Shah"])
        res2 = self._tool_run([("c1", {})], result={"S0043": 1, "S0044": 2}, names=["Priya Shah"])
        text = (res.run_dir / "trace.jsonl").read_text(encoding="utf-8")
        self.assertNotIn("S0042", text)
        self.assertNotIn("Priya Shah", text)
        stored = next((res2.run_dir / "results").glob("*.json")).read_text(encoding="utf-8")
        self.assertNotIn("S004", stored)
        self.assertEqual(len(json.loads(stored)["result"]), 2)       # neither entry is lost

    # finding 4
    def test_tool_call_id_cannot_choose_the_result_file_path(self):
        ids = ["x/../../../../escape", "a:b", "same", "same", "S0042"]
        res = self._tool_run([(i, {}) for i in ids])
        self.assertEqual(res.status, "complete", res.error_type)
        self.assertEqual(list(self.p.rglob("escape*")), [])
        refs = [e["result_ref"] for e in trace_mod.read_events(res.run_dir)
                if e["event"] == "tool_call"]
        for ref in refs:
            self.assertRegex(ref, r"^results/[A-Za-z0-9_\-]+\.json$")
            self.assertTrue((res.run_dir / ref).is_file(), ref)
            self.assertNotIn("S0042", ref)
        self.assertEqual(len(set(refs)), len(ids))
        self.assertEqual(len(list((res.run_dir / "results").iterdir())), len(ids))

    def test_ordinary_tool_call_id_keeps_its_file_name(self):
        res = self._tool_run([("toolu_01AbC-9", {})])
        self.assertTrue((res.run_dir / "results" / "001_toolu_01AbC-9.json").exists())

    # finding 5
    def test_a_tool_that_calls_sys_exit_does_not_lose_other_results(self):
        reg = Registry()
        reg.register(Tool("quit", "Exits.", {}, lambda: sys.exit(3)))

        def exits():
            return runtime.run_agent(agent(tools=["quit"]), "x",
                                     ScriptedClient([tool_reply(("quit", {})), text_reply("ok")]),
                                     reg, runs_dir=self.p / "runs", model="m")

        def good():
            return runtime.RunResult("RUN-g", "demo", "complete")
        results = runtime.run_many([exits, good, lambda: sys.exit(1)], stagger_seconds=0)
        self.assertEqual([r.status for r in results], ["complete", "complete", "failed"])
        self.assertEqual(results[0].tool_calls[0][3], "error")
        self.assertTrue(results[2].error_type.startswith("SystemExit"))

    def test_a_job_returning_nothing_is_not_reported_as_a_spend_cap(self):
        r = runtime.run_many([lambda: None], stagger_seconds=0)[0]
        self.assertEqual((r.status, r.stop_reason, r.error_type),
                         ("failed", "crash", "job_returned_no_result"))

    # finding 7
    def test_missing_or_negative_usage_is_refused(self):
        for usage in (None, {}, {"input_tokens": 10}, {"input_tokens": -100000, "output_tokens": 5},
                      {"input_tokens": 10, "output_tokens": -1},
                      {"input_tokens": 10, "output_tokens": 1, "cache_read_input_tokens": -5},
                      {"input_tokens": "10", "output_tokens": 1}):
            r = text_reply("ok")
            r["usage"] = usage
            with self.assertRaises(ModelError, msg=repr(usage)):
                ModelResponse(r, "h")
        r = text_reply("ok")
        r["usage"] = {"input_tokens": 10, "output_tokens": 1, "cache_read_input_tokens": None}
        self.assertEqual(ModelResponse(r, "h").tokens_in, 10)

    def test_run_with_unusable_usage_ends_failed(self):
        r = text_reply("ok")
        del r["usage"]
        client, _, _ = live([ok(r)])
        res = run(self.p, client)
        self.assertEqual((res.status, res.error_type), ("failed", "bad_response"))

    # finding 8: the header is followed on purpose; RUNTIME.md section 6 says so
    def test_x_should_retry_true_retries_a_client_error_within_the_bound(self):
        client, http, _ = live([err(400, "invalid_request_error", {"x-should-retry": "true"})] * 10)
        with self.assertRaises(ModelError):
            client.send(agent="d", step=1, body=body_with("hi"), deadline=time.monotonic() + 20)
        self.assertEqual(len(http.calls), 4)

    # finding 9
    def test_listed_names_match_whatever_the_case_or_spacing(self):
        for text in ("ask priya shah", "ask PRIYA SHAH", "ask Priya  Shah", "ask Priya\nShah",
                     "ask Priya Shah", '{"n":"Priya\\nShah"}'):
            with self.assertRaises(ModelError, msg=repr(text)):
                outbound_check(body_with(text), ["Priya Shah"])
            self.assertNotIn("shah", trace_mod.redact(text, ["Priya Shah"]).lower(), repr(text))
        outbound_check(body_with("Priya and Shah; PriyaShah; rostering"), ["Priya Shah", "Ros"])


if __name__ == "__main__":
    unittest.main()
