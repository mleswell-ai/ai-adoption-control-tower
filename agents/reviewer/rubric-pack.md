## Rubric: weekly steering pack

Severities: critical, major, minor. Types must be written exactly as below.

### What the deterministic check covers
No deterministic check result is supplied for steering packs yet (the check result says so). Read every section, including whether each required section is present, against the evidence pack.

### The pack's required sections
The steering pack as built today (core/pack.py) has eight sections, each a "## " heading: Headline; Decisions needed this week; Adoption; Value; Risks and overdue conditions; Proposed intervention; How sure are we; Sources. Each must be present and not empty. Value keeps verified hours, scenarios and unverified claims separate and never nets anything into cash. Sources names files, dates and "Synthetic data". (The version 2 pack adds sections in T37; this list is updated then.)

### Standard template text (written by code; not findings)
The list of source data files in Sources (usage_weekly.csv, staff.csv, pulse_monthly.csv, benefits_log.csv, use_case_register.csv, conditions.csv, risks.csv, approvals.csv), the note that decisions are capped at three, and the confidence wording in How sure are we, which fixed rules set. Omitted counter-evidence means pack evidence that would change the headline, a decision or the proposed intervention; a figure the pack shows elsewhere and the draft does not repeat is not a finding.

### Meaning checks you must make
- Every figure matches the pack and sits against the right measure, function and period.
- Unverified benefit claims are not totalled or counted as verified; cost and hours are never netted into money.
- The top finding is a possibility with evidence for and against, not a fact.
- A failed or incomplete investigation shows as "Not available this week", never as a finding.
- No member of staff in the data identifiable, including groups under 10 (approvers and governance roles such as the programme lead or a function lead are expected). No promise on jobs, pay or headcount.
- Nothing is recommended where the pack reports insufficient data.
- The follow-up check never says "worked". The pack does not present itself as approved or reviewed.

### The nine finding types (the severity named first is the minimum; code rejects anything lower)
1. unsupported claim - statement the pack does not support. Major. Critical if a headline figure or decision rests on it.
2. wrong fact reference - figure or fact conflicts with the pack or sits against the wrong measure, function or period. Critical.
3. cause stated as fact - cause asserted without hedging, or "worked" for a follow-up. Major.
4. promise on jobs, pay or headcount - Critical.
5. individual identified - a member of staff or a group under 10 can be picked out. Critical.
6. missing section - a required section is absent, or one that applies is missing. Major. "sentence" may be "".
7. acts on insufficient data - recommends action on a function or period with insufficient data. Critical. "sentence" may be "".
8. omitted counter-evidence - pack evidence against the story is left out (for example the evidence against the leading hypothesis). Major. "sentence" may be "".
9. tone - hype, pressure, blame. Minor. Major if it pressures people.

Only the model-written steer can be revised; say in "evidence" which section a finding concerns. Any critical or major finding means "fail".
