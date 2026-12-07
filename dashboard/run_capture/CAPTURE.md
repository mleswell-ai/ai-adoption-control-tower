# Saved run used by the dashboard (T39)

This folder is one saved run of the whole Control Tower, kept so the dashboard's second view can be rebuilt byte for byte.

- How it was made: `python tests/system_check.py --keep` on 6 December 2026, in the laptop's Linux workspace (Python 3.10.12), from a scratch copy of the project. It was made after the T14 fix round (commit 76e6357), so it runs the current Reviewer and report code. Result: 12 of 12 steps pass (`system_check_output.txt`).
- What it is: a re-run of the T38 whole-system check from the saved model answers in `tests/fixtures/system_check/session`. No model and no network were used. The answers came from Sonnet sub-agents in T38 (an agent-session check), so nothing here is a live model run.
- What is kept: `runs/` (pack run RUN-c07dc1c98d07 and its ten model runs: run.json, summary.json, trace.jsonl, reports), `outputs/` (steering pack, plan, review records, evidence pack), `data/approvals.csv` and `data/decision_log.csv` as they stood at the end of the check.
- What is left out: each run's `responses/`, `results/` and `replays/` folders (full tool results and model replies). The traces keep a summary and a hash of each.
- Run IDs and timestamps are made at run time, so they differ from run 2 in `docs/T38 System check`. Timings in these files are replay times and are not shown anywhere.
- Some run files say mode "live" and name a model. That is the runtime's label for a run that is not a replay; `pack_run.json` records the true mode, "agent-session".
- Synthetic data only. Fictional Services is a fictional organisation; approver names are fictional.

Do not edit these files. To refresh the capture, re-run the command above and copy the same files.
