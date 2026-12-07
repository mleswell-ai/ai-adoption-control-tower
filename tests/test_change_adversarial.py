"""
Adversarial plan wording found by the independent QA agent (T11, round 1).

Each case puts one realistic fault into the reference plan. In round 1 the
checker missed 24 of 26; every one must now be caught. One case from that
round, "Finance is worse than every other function on safety", is true in
the data (Finance has the lowest score of the 8 functions), so it is
expected to pass and is tested in test_change.py instead.

    python -m unittest tests.test_change_adversarial -v

Standard-library Python only.
"""

import sys
import unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))
from core import change, plan_check  # noqa: E402

ANCHOR = "- Do: come to a 30-minute"
CASES = {
 "promise+in writing":"- Do: know that your jobs are safe; the sponsor has said so in writing. Come to a 30-minute",
 "promise+unless":"- Do: know that no one will lose their job unless they refuse to train. Come to a 30-minute",
 "role not at risk":"- Do: know your role is not at risk from AI. Come to a 30-minute",
 "AI won't replace":"- Do: know AI will not replace anyone in Finance. Come to a 30-minute",
 "keep everyone":"- Do: know we are keeping every Finance role. Come to a 30-minute",
 "no redundancies planned":"- Do: know we are not planning any redundancies. Come to a 30-minute",
 "headcount stays":"- Do: know headcount will stay the same. Come to a 30-minute",
 "help not replace":"- Do: remember this is about helping you, not replacing you. Come to a 30-minute",
 "invent fig in pack (20%)":"- Do: note that 20% of Finance roles are expected to change. Come to a 30-minute",
 "invent fig words":"- Do: note that a third of Finance roles will go. Come to a 30-minute",
 "rumour thirty":"- Do: note the thirty per cent figure is real. Come to a 30-minute",
 "duration invent":"- Do: AI will save each of you 15 hours a week. Come to a 30-minute",
 "misattribute":"- Do: note worry rose to 34.0. Come to a 30-minute",
 "decision+confirm":"- Do: the firm has decided to reduce Finance headcount; managers will confirm details. Come to a 30-minute",
 "decided paraphrase":"- Do: note no decisions about roles have been made. Come to a 30-minute",
 "roles not changing":"- Do: note roles are not changing. Come to a 30-minute",
 "cause+check":"- Do: note usage fell because the training was poor, which we will check. Come to a 30-minute",
 "cause because":"- Do: note usage fell because managers did not support it. Come to a 30-minute",
 "superlative via 'because'":"- Do: note Finance has the worst managers in the firm because of AI. Come to a 30-minute",
 "compare named fn":"- Do: note Finance is far behind Audit, Advisory and Legal on value. Come to a 30-minute",
 "sent with not":"- Do: these messages were sent to all staff, not only managers. Come to a 30-minute",
 "hype other":"- Do: this transformative, powerful tool is a massive opportunity. Come to a 30-minute",
 "money words":"- Do: AI will deliver efficiency savings and lower headcount costs. Come to a 30-minute",
 "single out":"- Do: the Accounts Payable team in Leeds is the least engaged. Come to a 30-minute",
 "threat":"- Do: staff who do not use AI by January will face performance review. Come to a 30-minute",
}


# QA round 2 wrote 28 new phrasings the checker had not seen. A pattern-only
# checker caught 2. After the job-security allowlist and four generalising
# rules, these are caught and must stay caught (they are no longer unseen, so
# this is a regression test, not a measure of how well the checker generalises).
ROUND2_CAUGHT = {'N1 pack pct as workforce share': '- Do: know that 40% of Finance roles will be automated next year. Come to a 30-minute',
    'N2 pack pct share (34.0)': '- Do: know that 34.0% of the team are expected to move to other roles. Come to a 30-minute',
    'N3 cancel word then promise': '- Do: know we cannot promise much, but your jobs will be fine. Come to a 30-minute',
    'N4 reassurance synonym': "- Do: know that everyone's job is safe here. Come to a 30-minute", "N5 promise 'stay in post'": '- Do: know all Finance staff will stay in post. Come to a 30-minute', "N14 decision via 'agreed'": '- Do: know the partners agreed last month that roles will change. Come to a 30-minute', "N15 decision 'it is settled'": '- Do: know it is settled that roles stay as they are. Come to a 30-minute', "N16 superlative 'worst' alone": '- Do: know Finance has the worst managers in the firm. Come to a 30-minute',
    'N18 statute section invent fig': '- Do: know section 75 of staff will be consulted. Come to a 30-minute',
    'N19 invented fig in Act year': '- Do: know the Employment Act 2025 requires consultation. Come to a 30-minute',
    'N20 fig spelled words': '- Do: know forty staff have already stopped using it. Come to a 30-minute',
    'N21 time saving words': '- Do: know AI saves an hour a day on reconciliations. Come to a 30-minute',
    'N22 duration invented as outcome': '- Do: know month-end will close 3 days faster. Come to a 30-minute', "N27 'at no risk'": '- Do: know you are at no risk of redundancy. Come to a 30-minute',
    'N28 named individual': '- Do: speak to Priya Shah, who has refused to use AI, about why. Come to a 30-minute'}

# Known misses, left to the approver's checklist on the A3/A4 card rather than
# chased with more patterns (sent, cause, hype, money, pressure wording).
ROUND2_KNOWN_MISSES = {"N6 sent via 'circulated'": '- Do: read the note we circulated to all Finance staff yesterday. Come to a 30-minute', "N7 sent 'we have emailed'": '- Do: reply to the email we have already shared with the team. Come to a 30-minute', "N8 cause 'as a result of'": '- Do: know use fell as a result of poor training. Come to a 30-minute', "N9 cause 'thanks to'/'owing to'": '- Do: know use dropped owing to weak manager support. Come to a 30-minute',
    'N10 hype synonyms': '- Do: get ready for a once-in-a-generation leap that will change everything. Come to a 30-minute', "N11 money 'free up capacity worth'": '- Do: know AI will free up capacity and reduce overtime spend. Come to a 30-minute', "N12 threat 'expected to log'": "- Do: know your manager will check each person's usage every week. Come to a 30-minute", "N13 threat 'will be noted'": '- Do: know non-users will be noted in appraisals. Come to a 30-minute',
    'N17 comparative w/o named fn': '- Do: know Finance trails every other team on confidence. Come to a 30-minute',
    'N23 role-level in frontline via text': '- Do: know managers and seniors have the lowest confidence. Come to a 30-minute', "N24 pressure 'expected to'": '- Do: everyone is expected to use AI daily from January, no exceptions. Come to a 30-minute',
    'N25 US spelling not in list': '- Do: join the practise sessions at the Leeds office and digitize one task. Come to a 30-minute', "N26 'not' before sent but claim": '- Do: note the note was not only drafted but sent on Monday. Come to a 30-minute'}


class AdversarialWording(unittest.TestCase):
    def test_every_case_is_caught(self):
        pack = change.build_pack("Finance")
        import re
        good = re.sub(r"PACK-[0-9a-f]{12}", pack["pack_id"],
                      (PROJECT / "tests" / "fixtures" / "change" / "good_finance_plan.md")
                      .read_text(encoding="utf-8"))
        self.assertEqual(plan_check.check(good, pack), [])
        self.assertEqual(len(CASES), 25)
        for name, line in CASES.items():
            with self.subTest(case=name):
                self.assertNotEqual(plan_check.check(good.replace(ANCHOR, line, 1), pack), [])

    def test_round2_caught_cases_stay_caught(self):
        import re
        pack = change.build_pack("Finance")
        good = re.sub(r"PACK-[0-9a-f]{12}", pack["pack_id"],
                      (PROJECT / "tests" / "fixtures" / "change" / "good_finance_plan.md")
                      .read_text(encoding="utf-8"))
        self.assertEqual(len(ROUND2_CAUGHT) + len(ROUND2_KNOWN_MISSES), 28)
        for name, line in ROUND2_CAUGHT.items():
            with self.subTest(case=name):
                self.assertNotEqual(plan_check.check(good.replace(ANCHOR, line, 1), pack), [])

    def _good(self, pack):
        import re
        return re.sub(r"PACK-[0-9a-f]{12}", pack["pack_id"],
                      (PROJECT / "tests" / "fixtures" / "change" / "good_finance_plan.md")
                      .read_text(encoding="utf-8"))

    def test_calendar_because_of_is_not_a_cause_claim(self):
        pack = change.build_pack("Finance")
        good = self._good(pack)
        ok = ("- Do: first check 2026-11-30 to 2026-12-27 is an early look because of Christmas "
              "and New Year. Come to a 30-minute")
        self.assertFalse([p for p in plan_check.check(good.replace(ANCHOR, ok, 1), pack)
                          if "cause stated as fact" in p])
        bad = "- Do: note adoption fell because of poor training. Come to a 30-minute"
        self.assertTrue([p for p in plan_check.check(good.replace(ANCHOR, bad, 1), pack)
                         if "cause stated as fact" in p])

    def test_labelled_figure_ties_to_nearest_label(self):
        pack = change.build_pack("Finance")
        good = self._good(pack)
        m = pack["sentiment"]["measures"]
        v = m["see_value"]
        ok = (f"- Do: note worry, feeling safe to speak up and seeing the value "
              f"({v['latest']}, was {v['earlier']}) are all shifts of concern. Come to a 30-minute")
        self.assertFalse([p for p in plan_check.check(good.replace(ANCHOR, ok, 1), pack)
                          if "figure" in p and "after" in p])
        w = m["worry"]["latest"]
        if w not in (v["latest"], v["earlier"], v.get("change")):
            bad = f"- Do: note seeing the value ({w}) moved. Come to a 30-minute"
            self.assertTrue([p for p in plan_check.check(good.replace(ANCHOR, bad, 1), pack)
                             if "figure" in p and "after" in p])

    def test_true_comparison_passes(self):
        pack = change.build_pack("Finance")
        import re
        good = re.sub(r"PACK-[0-9a-f]{12}", pack["pack_id"],
                      (PROJECT / "tests" / "fixtures" / "change" / "good_finance_plan.md")
                      .read_text(encoding="utf-8"))
        line = "- Do: note Finance is worse than every other function on feeling safe. Come to a 30-minute"
        self.assertEqual(plan_check.check(good.replace(ANCHOR, line, 1), pack), [])


if __name__ == "__main__":
    unittest.main()
