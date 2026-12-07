# Steering pack narrative - template (T13)

The only words in the steering pack that Claude writes. Everything else, including every figure and the facts at the start of the headline, is built by `core/pack.py` from the specialists' structured output. Save the three lines below (with the brackets filled) as a plain text or Markdown file, then run `python tower.py pack draft RUN-... --narrative FILE`.

Rules the checker applies:
- No figures at all, in digits or words ("34.0", "forty", "half"). The code writes every figure.
- Steer: one sentence, 6 to 30 words, added after the code-built facts. Say what the steering group should focus on.
- Intervention summary: at most 3 sentences and 70 words, describing the submitted plan as a draft awaiting approval.
- Describe a function's direction only as its status shows (a Stalling function is not "rising").
- No causes stated as fact ("because", "due to", "owing to", "since"): offer possible explanations to check.
- Nothing described as sent, approved, signed off or agreed (you may write "nothing has been sent"). No money, fees, budget or savings.
- UK English; spaced hyphens ( - ), never em dashes.

---

Run: [run_id]
Steer: [one sentence: what the steering group should focus on this week, with no figures]
Intervention summary: [two or three sentences: the plan's starting hypothesis to test, the pathway and the first actions, as a draft awaiting A3]
