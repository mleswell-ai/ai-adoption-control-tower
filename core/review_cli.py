"""
Command line for the review and submit step (T35).

    python -m core.review_cli card APR-0007
    python -m core.review_cli draft Finance --session runs/session1 [--notes "..."] [--role-levels Manager Senior]

"card" prints the approval card, with a failed review shown above the plan.
"draft" runs the drafter, the code check and the Reviewer through tools.session_client.FileClient
(an agent session answers each request file; there is no live client because no API key
exists), then submits the plan unless it failed its code check.

Standard-library Python only.
"""

import argparse
import json
import sys

from core import approvals, review_submit, runtime
from tools.session_client import FileClient


def main(argv=None, project_dir=runtime.PROJECT_DIR):
    ap = argparse.ArgumentParser(prog="python -m core.review_cli")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("card", help="print an approval card with any failed review above the plan")
    c.add_argument("approval_id")
    d = sub.add_parser("draft", help="draft, review and submit a plan using an agent-session folder")
    d.add_argument("function")
    d.add_argument("--session", required=True, help="folder for request and reply files")
    d.add_argument("--notes", default="")
    d.add_argument("--role-levels", nargs="+", default=None, help="for example Manager Senior")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "card":
            print(review_submit.review_card_for(args.approval_id, project_dir))
            return 0
        client = FileClient(args.session, blocked_names=runtime.blocked_names(project_dir))
        out = review_submit.run_and_submit(args.function, client=client, project_dir=project_dir,
                                           role_levels=args.role_levels, notes=args.notes)
        print(json.dumps(out, indent=1))
        if out.get("approval_id"):
            print()
            print(review_submit.review_card_for(out["approval_id"], project_dir))
        return 0
    except (approvals.ApprovalError, runtime.RuntimeConfigError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
