"""
T41 agent-session plumbing for tools/session_client.FileClient (no change to that file).

  python tests/t41_session.py wait FOLDER [SECONDS]
      For the Haiku sub-agent answering one role folder. Blocks until a request in FOLDER has no
      reply, then prints "REQUEST <path>" and "WRITE <staged path>". If the watcher rejected the
      last staged reply it prints "INVALID <reason>" and the same WRITE line (one retry).
  python tests/t41_session.py watch ROOT
      Run by the coordinator. Moves each valid NNN_x.staged.json to NNN_x.reply.json, so the run
      only ever reads a complete, valid reply. A first invalid reply is kept as .invalid1.json and
      the sub-agent may rewrite it once; a second invalid reply is passed through unchanged, so the
      runtime records it (failed closed). Prints NEW FOLDER, VALID, INVALID and PASSED lines.
      Stops when ROOT/STOP exists.

The envelope (tools/session_client.py): {"text": "..."} or {"tool": "name", "input": {...}}.
Agent-session check, not a live model run. Standard-library Python only.
"""
import json
import sys
import time
from pathlib import Path


def problem(raw):
    try:
        data = json.loads(raw)
    except ValueError as e:
        return f"not valid JSON ({e})"
    if not isinstance(data, dict):
        return "not a JSON object"
    if set(data) == {"text"} and isinstance(data["text"], str):
        return ""
    if set(data) == {"tool", "input"} and isinstance(data["tool"], str) and isinstance(data["input"], dict):
        return ""
    return 'needs exactly {"text": "..."} or {"tool": "name", "input": {...}}'


def stem(req):
    return req.name[: -len(".request.json")]


def wait(folder, limit=3600):
    folder = Path(folder)
    end = time.monotonic() + limit
    while time.monotonic() < end:
        for req in sorted(folder.glob("*.request.json")):
            s = stem(req)
            if (folder / f"{s}.reply.json").exists():
                continue
            staged = folder / f"{s}.staged.json"
            bad = folder / f"{s}.invalid1.json"
            if staged.exists():
                break                                  # watcher has not picked it up yet
            if bad.exists():
                print(f"INVALID {bad.with_suffix('.reason').read_text(encoding='utf-8')}")
            print(f"REQUEST {req}")
            print(f"WRITE {staged}")
            return 0
        time.sleep(2)
    print("TIMEOUT no new request in this folder")
    return 1


def watch(root):
    root = Path(root)
    seen = set()
    while not (root / "STOP").exists():
        for req in root.rglob("*.request.json"):
            if req.parent not in seen:
                seen.add(req.parent)
                print(f"NEW FOLDER {req.parent.relative_to(root).as_posix()}", flush=True)
        for staged in root.rglob("*.staged.json"):
            raw = staged.read_text(encoding="utf-8", errors="replace")
            time.sleep(0.3)
            if raw != staged.read_text(encoding="utf-8", errors="replace"):
                continue                               # still being written
            s = staged.name[: -len(".staged.json")]
            reply = staged.parent / f"{s}.reply.json"
            bad = staged.parent / f"{s}.invalid1.json"
            why = problem(raw)
            rel = staged.relative_to(root).as_posix()
            if not why:
                staged.replace(reply)
                print(f"VALID {rel}", flush=True)
            elif not bad.exists():
                staged.replace(bad)
                bad.with_suffix(".reason").write_text(why, encoding="utf-8")
                print(f"INVALID {rel}: {why}", flush=True)
            else:
                staged.replace(reply)
                print(f"PASSED {rel}: second invalid reply passed through ({why})", flush=True)
        time.sleep(1)
    print("WATCH STOPPED", flush=True)


if __name__ == "__main__":
    assert problem('{"text": "x"}') == "" and problem('{"tool": "t", "input": {}}') == ""
    assert problem('{"verdict": "pass"}') and problem("not json") and problem('{"tool": "t"}')
    cmd, path = sys.argv[1], sys.argv[2]
    limit = int(sys.argv[3]) if len(sys.argv) > 3 else 3600       # T16: optional wait limit in seconds
    sys.exit(wait(path, limit) if cmd == "wait" else watch(path))
