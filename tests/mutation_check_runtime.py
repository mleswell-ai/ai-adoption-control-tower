"""
Deliberate-fault check for the runtime (T33).

Breaks each safeguard in turn, runs tests/test_runtime.py, and checks that at
least one test fails. Every file is restored after each fault, even on error.

Run from the project folder:  python tests/mutation_check_runtime.py
"""
import os
import subprocess
import sys
from pathlib import Path

os.chdir(Path(__file__).resolve().parent.parent)
M = [
 ("core/registry.py", "        if name not in allowed:\n", "        if False:\n", "allowed-list check removed"),
 ("core/registry.py", "if read_only is not True:", "if False:", "read-only check removed"),
 ("core/runtime.py", 'tool_choice={"type": "none"} if (last and tool_defs) else None', "tool_choice=None", "last-step tool use not switched off"),
 ("core/runtime.py", "if res.tokens_in + res.tokens_out > agent.max_tokens:", "if False:", "token budget removed"),
 ("core/runtime.py", "            if clock() >= deadline:\n                stop(\"timed_out\", \"max_seconds\")\n                break\n            last", "            last", "pre-call time check removed"),
 ("core/runtime.py", "                if last:\n                    stop(\"incomplete\", \"tool_use_on_last_step\")", "                if False:\n                    stop(\"incomplete\", \"tool_use_on_last_step\")", "tools run on last step"),
 ("core/model_client.py", "        if got != record[\"request_hash\"]:", "        if False:", "replay fingerprint check removed"),
 ("core/model_client.py", "    outbound_check(body, self.blocked_names)\n", "", "outbound check removed"),
 ("core/model_client.py", "        return \"rate_limit_no_wait\", \"stop\", None", "        return \"rate_limit_no_wait\", \"backoff\", None", "spend cap retried"),
 ("core/model_client.py", "action = \"backoff\" if timeouts <= 1 else \"stop\"", "action = \"backoff\"", "time-outs retried without limit"),
 ("core/model_client.py", "if action == \"stop\" or retries >= self.max_retries:", "if action == \"stop\":", "retries unbounded"),
 ("core/trace.py", "    text = STAFF_ID.sub(\"[STAFF-ID]\", text)\n", "", "staff-ID redaction removed"),
 ("core/trace.py", "        text = rx.sub(\"[REDACTED-KEY]\", text)", "        pass", "key redaction removed"),
 ("core/runtime.py", "        if getattr(r, \"stop_pack\", False):\n            stop_launching.set()", "        pass", "spend cap does not stop launches"),
 ("core/runtime.py", "        if stop_launching.is_set():                # queued behind a spend cap: do not start\n            results[i] = None\n            return None\n", "", "queued runs start after a spend cap"),
 ("core/model_client.py", "        if key and not KEY_SHAPE.match(key):", "        if False:", "key shape check removed"),
 ("core/model_client.py", "    if status == 429 and code == \"enforced_spend_limit_reached\":", "    if status == 429 and code == \"never\":", "spend cap not recognised"),
 ("core/runtime.py", "        messages.append({\"role\": \"assistant\", \"content\": resp.content})", "        messages.append({\"role\": \"assistant\", \"content\": [b for b in resp.content if b.get('type') != 'thinking']})", "thinking blocks dropped"),
 ("core/trace.py", 'for name in ("trace.jsonl", "final.txt", "run.json"):', 'for name in ():', "purge keeps content"),
]
caught = 0
for f, old, new, label in M:
    raw = open(f, "rb").read()
    src = raw.decode("utf-8").replace("\r\n", "\n")      # match whatever line endings arrived
    assert old in src, "fault target not found: " + label
    try:
        open(f, "w", encoding="utf-8", newline="").write(src.replace(old, new, 1))
        r = subprocess.run([sys.executable, "-m", "unittest", "tests.test_runtime"],
                           capture_output=True, text=True)
    finally:
        open(f, "wb").write(raw)                              # restore the exact original bytes
    ok = r.returncode != 0; caught += ok
    print(("CAUGHT " if ok else "MISSED ") + label)
print(f"{caught} of {len(M)} deliberate faults caught")
sys.exit(0 if caught == len(M) else 1)
