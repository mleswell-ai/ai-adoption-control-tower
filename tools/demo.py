"""
The first two read-only tools (T33), used by the two-tool demo agent.

They wrap version 1 functions that are already tested, and return facts only:
  adoption_summary   - core/adoption.py: weekly active rate by function,
                       change on the previous 4 weeks and status. Function-level
                       aggregates only; the version 1 module already applies the
                       minimum group size and secondary suppression.
  pending_approvals  - core/approvals.py: approvals waiting for a decision, by
                       reference, type and approver ROLE. Approver names are left
                       out on purpose: no person's name goes to the model.

Neither tool writes anything, raises an approval or runs decide.
Standard-library Python only.
"""

import json
from datetime import date
from pathlib import Path

from core import adoption, approvals
from core.registry import Registry, Tool

FUNCTIONS = ["Audit", "Tax", "Advisory", "Legal", "Finance", "People", "Technology",
             "Business Development and Marketing"]
APPROVAL_TYPES = ["A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8"]


def adoption_summary(project_dir, function="All"):
    result = adoption.analyse(project_dir=project_dir)
    usage = result["usage"]
    rows = []
    for g in usage["groups"]:
        if function != "All" and g["group"] != function:
            continue
        rows.append({k: g.get(k) for k in ("group", "headcount", "latest_rate_pct",
                                           "previous_rate_pct", "change_points",
                                           "rest_of_firm_latest_pct", "status")})
    return {"synthetic_data": True, "as_of_date": result["as_of_date"],
            "adoption_target_pct": result["settings"]["adoption_target"],
            "latest_block": usage["latest_block"], "previous_block": usage["previous_block"],
            "measure": "weekly active rate: staff who used AI that week / headcount, "
                       "averaged over the 4-week block",
            "functions": rows, "data_fingerprint": result["data_fingerprint"]}


def pending_approvals(project_dir, approval_type="Any"):
    rows = approvals.pending(project_dir=project_dir)
    # Days are counted to the data's as-of date, not today's date, so the same
    # data always gives the same result (which replay depends on).
    config = json.loads((Path(project_dir) / "data" / "config.json").read_text(encoding="utf-8"))
    as_of = date.fromisoformat(config["as_of_date"])
    items = []
    for r in rows:
        if approval_type != "Any" and r["approval_type"] != approval_type:
            continue
        try:
            waiting = (as_of - date.fromisoformat(r["created"][:10])).days
        except ValueError:
            waiting = None
        items.append({"approval_id": r["approval_id"], "approval_type": r["approval_type"],
                      "item_ref": r["item_ref"], "approver_role": r["approver_role"],
                      "created": r["created"][:10], "days_waiting": waiting})
    return {"synthetic_data": True, "pending_count": len(items), "approvals": items,
            "note": "Approver names are not shown to agents; roles only."}


def build_registry(project_dir):
    project_dir = Path(project_dir)
    reg = Registry()
    reg.register(Tool(
        "adoption_summary",
        "Weekly AI adoption rate by function for the latest and previous 4-week blocks, with status.",
        {"function": {"type": "string", "enum": ["All"] + FUNCTIONS,
                      "description": "One function, or All"}},
        lambda function="All": adoption_summary(project_dir, function)))
    reg.register(Tool(
        "pending_approvals",
        "Approvals waiting for a human decision, by reference, type and approver role.",
        {"approval_type": {"type": "string", "enum": ["Any"] + APPROVAL_TYPES,
                           "description": "One approval type (A1 to A8), or Any"}},
        lambda approval_type="Any": pending_approvals(project_dir, approval_type)))
    return reg
