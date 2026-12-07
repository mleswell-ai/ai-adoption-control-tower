"""
File-backed model client for agent-session checks (T35). NOT a live client.

The real runtime and loop code run as normal. Each model request is written
to a folder as JSON; the run then waits until a reply file appears. A Claude
Code sub-agent reads exactly that request and writes the reply. So the sub-agent
sees only what code built, and plan_check, verdict validation, limits and
logging all run for real. Token counts in replies are estimates (characters
divided by 4), not API usage, and are labelled as such.

Reply file (same name as the request, ending .reply.json):
  {"text": "..."}                       a final answer
  {"tool": "name", "input": {...}}      one tool request

Standard-library Python only.
"""

import json
import time
from pathlib import Path

from core.model_client import (ModelClient, ModelError, ModelResponse, canonical, fingerprint,
                               outbound_check)


class FileClient(ModelClient):
    name = "agent-session-file"

    def __init__(self, folder, *, wait_seconds=3600, poll=2.0, blocked_names=()):
        self.blocked_names = list(blocked_names)
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.wait_seconds = wait_seconds
        self.poll = poll
        self.seq = len(list(self.folder.glob("*.request.json")))

    def send(self, *, agent, step, body, deadline, on_retry=None):
        outbound_check(body, self.blocked_names)      # same refusal as LiveClient
        self.seq += 1
        stem = f"{self.seq:03d}_{agent}_{step:02d}"
        req = self.folder / f"{stem}.request.json"
        req.write_text(json.dumps(body, indent=1, ensure_ascii=False), encoding="utf-8")
        reply = self.folder / f"{stem}.reply.json"
        end = time.monotonic() + self.wait_seconds
        while not reply.exists():
            if time.monotonic() > end:
                raise ModelError("session_timeout", f"No reply for {stem} within {self.wait_seconds} s.")
            time.sleep(self.poll)
        time.sleep(0.5)                       # let the writer finish
        data = json.loads(reply.read_text(encoding="utf-8"))
        tokens_in = len(canonical(body)) // 4
        if "tool" in data:
            content = [{"type": "tool_use", "id": f"toolu_{stem}", "name": data["tool"],
                        "input": data.get("input") or {}}]
            stop, out = "tool_use", 20
        else:
            content = [{"type": "text", "text": data["text"]}]
            stop, out = "end_turn", max(1, len(data["text"]) // 4)
        raw = {"content": content, "stop_reason": stop, "model": "agent-session (estimated tokens)",
               "usage": {"input_tokens": tokens_in, "output_tokens": out}}
        return ModelResponse(raw, fingerprint(body))
