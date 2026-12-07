"""
Tests for the file-backed agent-session client (T35): the outbound name check and
the reply-file round trip.

Run:  python -m unittest tests.test_session_client -v
"""

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from core.model_client import ModelError
from tools.session_client import FileClient

BODY = {"messages": [{"role": "user", "content": [{"type": "text", "text": "hello"}]}]}


class FileClientTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ct_session_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def client(self, **kw):
        return FileClient(self.tmp, wait_seconds=5, poll=0.05, **kw)

    def send(self, c, body=BODY):
        return c.send(agent="reviewer", step=1, body=body, deadline=None)

    def test_listed_name_is_refused_before_anything_is_written(self):
        c = self.client(blocked_names=["Priya Shah"])
        body = {"messages": [{"role": "user", "content": [{"type": "text", "text": "ask priya  shah"}]}]}
        with self.assertRaises(ModelError) as cm:
            self.send(c, body)
        self.assertEqual(cm.exception.error_type, "outbound_blocked")
        self.assertEqual(list(self.tmp.glob("*.request.json")), [])
        with self.assertRaises(ModelError):                              # staff ID too
            self.send(c, {"t": "S0042"})

    def test_reply_file_round_trips_text_and_tool_call(self):
        c = self.client(blocked_names=["Priya Shah"])
        (self.tmp / "001_reviewer_01.reply.json").write_text(json.dumps({"text": "all done"}), encoding="utf-8")
        resp = self.send(c)
        self.assertEqual(resp.raw["content"][0]["text"], "all done")
        self.assertEqual(resp.raw["stop_reason"], "end_turn")
        self.assertTrue((self.tmp / "001_reviewer_01.request.json").exists())
        (self.tmp / "002_reviewer_01.reply.json").write_text(
            json.dumps({"tool": "evidence_pack", "input": {}}), encoding="utf-8")
        resp = self.send(c)
        block = resp.raw["content"][0]
        self.assertEqual((block["type"], block["name"], block["input"]), ("tool_use", "evidence_pack", {}))
        self.assertEqual(resp.raw["stop_reason"], "tool_use")


if __name__ == "__main__":
    unittest.main()
