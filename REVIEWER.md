# The Reviewer (T35)

Synthetic data only - Fictional Services is a fictional organisation.

Status on 4 December 2026: **built and tested against a scripted model; checked with models through Claude Code sub-agents (agent-session checks, not live runs on the runtime).** No API key is held (key decision 35), so live runtime behaviour is unproven. The Reviewer has **not** been run on the 12 frozen drafts: they wait for the programme lead's labels and for T14.

## What it is, in plain English

The Reviewer is a second pair of eyes on a draft plan or steering pack. It reads the draft against its evidence and says **pass** or **fail**, listing what is not supported first.

- It runs in its **own model call**, with no tools.
- It sees only what code gives it: the evidence pack (plus the drafter's theme counts and past reasons, built by code), the draft, the code check result and a rubric. It **never** sees the drafting conversation, the drafter's instructions or an earlier verdict.
- It **cannot** edit, approve, send or soften anything. The programme lead still decides at A3.
- A pass adds nothing to the approval card. A fail puts **REVIEW FAILED** and the findings above the plan.

```
 drafter (3 read-only tools) --> plan_check (code) --> Reviewer (fresh, no tools)
        ^                              |                      |
        +---- ONE revision in total ---+----------------------+   (check fail or review fail)
                                                              v
          A3 card for the programme lead (REVIEW FAILED shown if the review failed)
```

There is **one revision in total**, shared by a code-check fail and a review fail, so at most two review rounds (spec 5.5, key decision 29). If the Reviewer fails a draft and the revision then fails the code check, the reviewed draft still goes to the programme lead as "review failed". A "pass" that still lists an unsupported claim is treated as invalid by the loop.

The REVIEW FAILED block shows through `python -m core.review_cli card`; the main `tower.py show` card does not show it yet (a proposal for the programme lead).

## Files

| File | What it does |
|---|---|
| `agents/reviewer/instructions.md` | Reviewer instructions, 286 words, frozen (hash in `tests/reviewer_set/HASHES.md`) |
| `agents/reviewer/rubric-plan.md`, `rubric-pack.md` | What to check for plans and steering packs; nine finding types with minimum severities |
| `core/reviewer.py` | Builds the input, runs one fresh call, validates the verdict (an invalid reply is never a pass) |
| `core/review_loop.py` | Check first, review, one revision, second review, then "review failed" |
| `core/review_submit.py`, `core/review_cli.py` | Runs the loop, submits to A3, prints the card |
| `core/change_v2.py`, `tools/change_tools.py`, `agents/change-enablement/instructions_v2.md` | Change and Enablement version 2: three read-only tools, step limit 5 |
| `tools/session_client.py` | Lets a Claude Code sub-agent answer model requests (agent-session checks only) |
| `tests/reviewer_set/` | The 12 frozen drafts, hashes, practice set, `LABEL-ME.md`, `mark_labels.csv` |

## How to run it

```
python -m unittest tests.test_reviewer tests.test_review_loop tests.test_review_submit tests.test_change_v2 tests.test_session_client
python tests/mutation_check_t35.py
python -m core.review_cli card APR-nnnn        (needs an existing approval; the real project has none yet)
python -m core.review_cli draft Finance --session runs/session1 [--role-levels Manager Senior] [--notes "..."]
```

`draft` waits for an agent session to answer each request file; with no API key it cannot run on its own.

## Evidence

| Check | Result |
|---|---|
| Unit tests | 371 baseline tests pass (one generator test was checked in the project, because it needs sealed inputs); 76 new T35 tests pass |
| Deliberate faults | 26 of 26 caught before the last fixes; a partial re-run after them caught 13 of 13 (stopped early to save time); the full check has not completed on the final code |
| Practice set, 3 repeats x 4 drafts (agent-session) | Both planted faults caught in all 3; the sound plan passed all 3; the sound steering pack never passed (1 fail, 2 invalid replies) |
| Independence | Tested in code (canary test) and from real request files: one message, no tools, no drafter text |
| T11 scenarios through version 2 (agent-session, final attempt) | S3 met (Legal sent to A3 as "review failed", though its one major finding looks over-strict; Tax no plan; Finance partners too small). S1 and S2 **not met**: the final drafts failed the code check, so nothing was submitted |

## Known limits

- Same model family as the drafter, so shared blind spots are possible.
- Too strict on steering packs in practice; 12 drafts and one labeller is a smoke test, not a measure.
- The single revision is also used up when a draft fails the code check, so a second review round never ran in the T11 checks.
- `plan_check` rejects theme bands from the theme tool and gave one apparent false alarm on a movement rule.
- `guards.py` does not flag one planted instruction in past reasons; it reaches the Reviewer and drafter as data.
- Agent-session token counts are estimates; the 240-second time limit was not exercised.

## Credits

Concepts only, no code copied: Anthropic, "Building effective agents" (evaluator-optimiser pattern; published article); Inspect, UK AI Security Institute (input, target and scorer test shape; MIT). Research read at source is listed in `_t35/research/T35-EVIDENCE.md` (Huang 2024, Kamoi 2024, Madaan 2023, Cemri 2025, Zheng 2023, Panickssery 2024, Thakur 2025, Shankar 2024, Wang 2023).
