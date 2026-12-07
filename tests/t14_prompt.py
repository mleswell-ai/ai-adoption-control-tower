"""Fill a T14 prompt template (tests/t14_prompts.md) from the task file only.
  python tests/t14_prompt.py ROLE key=value ...    ROLE in V1, SINGLE, PLAN, INVESTIGATOR
Agent-session check harness; standard-library Python only."""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
src = (HERE / "t14_prompts.md").read_text(encoding="utf-8")
parts = dict(re.findall(r"^## (\w+)\n\n(.*?)(?=^## |\Z)", src, re.S | re.M))
role, kv = sys.argv[1], dict(a.split("=", 1) for a in sys.argv[2:])
if "TASK" in kv:
    kv["QUESTION"] = {t["id"]: t["question"] for t in
                      json.loads((HERE / "t14_tasks.json").read_text(encoding="utf-8"))["tasks"]}[kv["TASK"]]
text = parts[role].replace("{COMMON}", parts["COMMON"].strip())
for k, v in kv.items():
    text = text.replace("{" + k + "}", v)
print(text.strip())
