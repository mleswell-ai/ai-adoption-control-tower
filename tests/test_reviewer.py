"""
Tests for the Reviewer (T35): verdict validation, input building, and one
scripted review run per outcome. No key and no network.

Run:  python -m unittest tests.test_reviewer -v
"""

import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path

from core import reviewer, trace as trace_mod
from core.reviewer import VerdictError, parse_verdict
from tests.test_runtime import ScriptedClient, text_reply

PROJECT = Path(__file__).resolve().parent.parent

DRAFT = ("## 2. Diagnosis\n\n"
         "- **Starting hypothesis:** Desire may be the block in Finance.\n"
         "> Pass rate was 38% in the tested group.\n"
         "Managers   will\nhold listening sessions.")
PACK = {"pack_id": "CP-1", "function": "Finance", "pass_rate": 38}


def verdict(findings=(), unsupported=(), omitted=(), v=None):
    findings = list(findings)
    return {"unsupported_claims": list(unsupported), "omitted_counter_evidence": list(omitted),
            "findings": findings, "verdict": v or reviewer.computed_verdict(findings)}


def finding(sev="major", typ="unsupported claim", sentence="Desire may be the block in Finance.",
            evidence="Pack: pass_rate 38"):
    return {"severity": sev, "type": typ, "sentence": sentence, "evidence": evidence}


def parse(obj, draft=DRAFT):
    return parse_verdict(obj if isinstance(obj, str) else json.dumps(obj), draft)


class ParseVerdictTests(unittest.TestCase):
    def test_valid_pass_and_fail(self):
        self.assertEqual(parse(verdict())["verdict"], "pass")
        self.assertEqual(parse(verdict([finding("minor", "tone")]))["verdict"], "pass")
        self.assertEqual(parse(verdict([finding("critical")]))["verdict"], "fail")

    def test_json_fence_accepted(self):
        text = "```json\n" + json.dumps(verdict()) + "\n```"
        self.assertEqual(parse(text)["verdict"], "pass")

    def test_missing_key_rejected(self):
        v = verdict()
        del v["omitted_counter_evidence"]
        with self.assertRaises(VerdictError):
            parse(v)

    def test_unknown_key_rejected(self):
        v = verdict()
        v["comment"] = "looks fine"
        with self.assertRaises(VerdictError):
            parse(v)
        f = finding()
        f["fix"] = "rewrite"
        with self.assertRaises(VerdictError):
            parse(verdict([f]))

    def test_bad_severity_and_type_rejected(self):
        with self.assertRaises(VerdictError):
            parse(verdict([finding("severe")], v="fail"))
        with self.assertRaises(VerdictError):
            parse(verdict([finding(typ="spelling")], v="fail"))

    def test_findings_not_a_list_rejected(self):
        v = verdict()
        v["findings"] = "none"
        with self.assertRaises(VerdictError):
            parse(v)

    def test_non_json_rejected(self):
        for text in ("The draft looks fine. PASS", "", "[1, 2]", '{"verdict": "pass"'):
            with self.assertRaises(VerdictError, msg=text):
                parse(text)

    def test_malformed_verdict_value_rejected(self):
        with self.assertRaises(VerdictError):
            parse(verdict(v="maybe"))

    def test_sentence_not_in_draft_rejected(self):
        with self.assertRaises(VerdictError):
            parse(verdict([finding(sentence="Finance will lose 20 jobs.")]))

    def test_sentence_matching_ignores_whitespace_markdown_and_markers(self):
        for s in ("Starting hypothesis: Desire may be the block in Finance.",
                  "Pass rate was 38% in the tested group.",
                  "Managers will hold listening sessions."):
            self.assertEqual(parse(verdict([finding("minor", "tone", s)]))["verdict"], "pass", s)

    def test_empty_sentence_only_for_no_sentence_types(self):
        for typ in reviewer.FINDING_TYPES:
            f = finding(sev=reviewer.SEVERITY_FLOOR[typ], typ=typ, sentence="")
            if typ in reviewer.NO_SENTENCE_TYPES:
                self.assertEqual(parse(verdict([f]))["verdict"], reviewer.computed_verdict([f]))
            else:
                with self.assertRaises(VerdictError, msg=typ):
                    parse(verdict([f]))

    def test_empty_evidence_rejected(self):
        for ev in ("", "   "):
            with self.assertRaises(VerdictError):
                parse(verdict([finding(evidence=ev)]))

    def test_code_sets_the_verdict_whatever_the_model_says(self):      # T14 fix
        self.assertEqual(parse(verdict([finding("critical")], v="pass"))["verdict"], "fail")
        self.assertEqual(parse(verdict([finding("major", "cause stated as fact")], v="pass"))["verdict"], "fail")
        self.assertEqual(parse(verdict([finding("minor", "tone")], v="fail"))["verdict"], "pass")
        self.assertEqual(parse(verdict(v="fail"))["verdict"], "pass")

    def test_major_unsupported_claim_or_omission_is_advisory(self):    # T14 severity threshold
        self.assertEqual(parse(verdict([finding("major")], v="fail"))["verdict"], "pass")
        oce = finding("major", "omitted counter-evidence", sentence="")
        self.assertEqual(parse(verdict([oce], omitted=["a"], v="fail"))["verdict"], "pass")
        self.assertEqual(parse(verdict([finding("critical")], v="fail"))["verdict"], "fail")

    def test_computed_verdict(self):
        self.assertEqual(reviewer.computed_verdict([]), "pass")
        self.assertEqual(reviewer.computed_verdict([{"severity": "minor"}]), "pass")
        self.assertEqual(reviewer.computed_verdict([{"severity": "minor"}, {"severity": "major", "type": "missing section"}]), "fail")
        self.assertEqual(reviewer.computed_verdict([{"severity": "major", "type": "unsupported claim"}]), "pass")
        self.assertEqual(reviewer.computed_verdict([{"severity": "critical"}]), "fail")


class SeverityFloorAndCountTests(unittest.TestCase):
    CRITICAL_ONLY = ["wrong fact reference", "promise on jobs, pay or headcount",
                     "individual identified", "acts on insufficient data"]
    MAJOR_UP = ["unsupported claim", "cause stated as fact", "missing section",
                "omitted counter-evidence"]

    def f(self, sev, typ):
        return finding(sev, typ, sentence="" if typ in reviewer.NO_SENTENCE_TYPES else
                       "Desire may be the block in Finance.")

    def test_critical_only_types_reject_major_and_minor(self):
        for typ in self.CRITICAL_ONLY:
            self.assertEqual(parse(verdict([self.f("critical", typ)]))["verdict"], "fail", typ)
            for sev in ("major", "minor"):
                with self.assertRaises(VerdictError, msg=f"{typ} {sev}"):
                    parse(verdict([self.f(sev, typ)]))

    def test_major_or_critical_types_reject_minor(self):
        for typ in self.MAJOR_UP:
            for sev in ("major", "critical"):
                want = "pass" if sev == "major" and typ in reviewer.ADVISORY_AT_MAJOR else "fail"
                self.assertEqual(parse(verdict([self.f(sev, typ)]))["verdict"], want, typ)
            with self.assertRaises(VerdictError, msg=typ):
                parse(verdict([self.f("minor", typ)]))

    def test_tone_takes_any_severity(self):
        for sev in reviewer.SEVERITIES:
            parse(verdict([self.f(sev, "tone")]))

    def test_unsupported_claims_listed_with_no_findings_is_rejected(self):
        with self.assertRaises(VerdictError):
            parse(verdict(unsupported=["Pass rate is 90%"]))                # the old loophole
        with self.assertRaises(VerdictError):                               # a tone finding is a finding, but 2 items
            parse(verdict([finding("minor", "tone")], unsupported=["a", "b"]))
        self.assertEqual(parse(verdict([finding()], unsupported=["a"]))["verdict"], "pass")

    def test_omitted_counter_evidence_needs_a_finding_of_that_type_each(self):
        with self.assertRaises(VerdictError):
            parse(verdict(omitted=["strong measure ignored"]))
        with self.assertRaises(VerdictError):                               # another type does not count
            parse(verdict([finding()], omitted=["strong measure ignored"]))
        oce = finding("major", "omitted counter-evidence", sentence="")
        with self.assertRaises(VerdictError):                               # two items, one finding
            parse(verdict([oce], omitted=["a", "b"]))
        self.assertEqual(parse(verdict([oce, oce], omitted=["a", "b"]))["verdict"], "pass")

    def test_omitted_findings_do_not_cover_unsupported_claims(self):
        oce = finding("major", "omitted counter-evidence", sentence="")
        with self.assertRaises(VerdictError):
            parse(verdict([oce], omitted=["a"], unsupported=["b"]))
        self.assertEqual(parse(verdict([oce, finding()], omitted=["a"], unsupported=["b"]))["verdict"], "pass")


class RedactionTests(unittest.TestCase):
    NAMES = ["Priya Shah", "Helen Marsh"]
    HEADER = "Approvals: A3 Programme Lead for the plan, then A4 Priya Shah (Finance lead) for the messages."

    def test_plan_naming_approvers_passes_outbound_check_and_finding_accepted(self):
        from core.model_client import outbound_check, ModelError
        draft = f"# Plan\n\n{self.HEADER}\n\n## 1. Evidence\nUse is 34%."
        pack = {"pack_id": "P", "approvals": {"A4": {"name": "Priya Shah", "role": "Finance lead"}}}
        raw = reviewer.build_input(pack, draft, [])
        with self.assertRaises(ModelError):                              # the measured failure
            outbound_check({"m": raw}, self.NAMES)
        rp, rd, rf = reviewer.redact_inputs(pack, draft, None, self.NAMES)
        outbound_check({"m": reviewer.build_input(rp, rd, [])}, self.NAMES)
        self.assertIsNone(rf)
        tmp = Path(tempfile.mkdtemp(prefix="ct_red_"))
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        quoted = rd.splitlines()[2]
        self.assertIn("[NAME]", quoted)
        reply = verdict([finding("minor", "tone", quoted)])
        client = ScriptedClient([text_reply(json.dumps(reply))])
        out = reviewer.review(pack, draft, [], kind="plan", client=client, runs_dir=tmp,
                              model="scripted-model", names=self.NAMES)
        self.assertEqual((out["verdict"], out["error"]), ("pass", ""))
        sent = json.dumps(client.bodies[0])
        outbound_check(client.bodies[0], self.NAMES)
        self.assertNotIn("Priya", sent)

    def test_prior_findings_redacted_and_names_default_to_config(self):
        from core import runtime
        self.assertIn("Priya Shah", runtime.blocked_names(PROJECT))
        prior = [finding(sentence=self.HEADER, evidence="Priya Shah S0042")]
        _, _, rf = reviewer.redact_inputs({}, "x", prior, ())
        self.assertNotIn("Priya", json.dumps(rf))
        self.assertNotIn("S0042", json.dumps(rf))

    def test_text_without_names_is_unchanged(self):
        rp, rd, rf = reviewer.redact_inputs(PACK, DRAFT, [finding()], self.NAMES)
        self.assertEqual(reviewer.build_input(rp, rd, [], rf), reviewer.build_input(PACK, DRAFT, [], [finding()]))


class BuildInputTests(unittest.TestCase):
    def test_round_one_has_three_sections(self):
        text = reviewer.build_input(PACK, DRAFT, [])
        heads = re.findall(r"^=== (?!END)(.+?) ===$", text, re.MULTILINE)
        self.assertEqual(heads, ["EVIDENCE PACK (data)", "DRAFT (data)", "DETERMINISTIC CHECK RESULT"])
        self.assertIn("PASS: no problems found", text)
        self.assertIn('"pass_rate": 38', text)

    def test_check_problems_and_string_used(self):
        self.assertIn("- Figure 99 not in pack", reviewer.build_input(PACK, DRAFT, ["Figure 99 not in pack"]))
        self.assertIn(reviewer.PACK_CHECK_NONE, reviewer.build_input("pack text", DRAFT, reviewer.PACK_CHECK_NONE))

    def test_round_two_has_four_sections_and_no_prior_verdict(self):
        prior = [dict(finding(), extra="ignored")]
        text = reviewer.build_input(PACK, DRAFT, [], prior_findings=prior)
        heads = re.findall(r"^=== (?!END)(.+?) ===$", text, re.MULTILINE)
        self.assertEqual(len(heads), 4)
        self.assertTrue(heads[3].startswith("FINDINGS TO RE-CHECK (round 2"))
        self.assertNotIn("extra", text)
        self.assertIn("Desire may be the block in Finance.", text)
        for word in ('"verdict"', "verdict", "fail", "FAIL"):
            self.assertNotIn(word, text.replace("PASS: no problems found", ""), word)

    def test_system_prompt_includes_rubric(self):
        self.assertIn("Rubric: intervention plan", reviewer.system_prompt("plan"))
        self.assertIn("Rubric: weekly steering pack", reviewer.system_prompt("pack"))
        self.assertTrue(reviewer.system_prompt("plan").startswith("# Reviewer"))
        with self.assertRaises(ValueError):
            reviewer.system_prompt("other")


class InstructionsTests(unittest.TestCase):
    def test_instructions_under_300_words_and_no_dashes(self):
        text = (PROJECT / "agents" / "reviewer" / "instructions.md").read_text(encoding="utf-8")
        self.assertLess(len(text.split()), 300)
        for f in ("instructions.md", "rubric-plan.md", "rubric-pack.md"):
            t = (PROJECT / "agents" / "reviewer" / f).read_text(encoding="utf-8")
            self.assertNotIn("\u2014", t)
            self.assertNotIn("\u2013", t)

    def test_rubrics_name_all_types(self):
        for f in ("rubric-plan.md", "rubric-pack.md"):
            t = (PROJECT / "agents" / "reviewer" / f).read_text(encoding="utf-8")
            for typ in reviewer.FINDING_TYPES:
                self.assertIn(typ, t, f"{f}: {typ}")


class ReviewRunTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ct_reviewer_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def go(self, replies, **kw):
        client = ScriptedClient(replies)
        out = reviewer.review(PACK, DRAFT, [], kind="plan", client=client, runs_dir=self.tmp,
                              model="scripted-model", **kw)
        return out, client

    def test_pass(self):
        out, _ = self.go([text_reply(json.dumps(verdict()))])
        self.assertEqual((out["verdict"], out["error"]), ("pass", ""))
        self.assertTrue(out["trace"].startswith("run:RUN-"))

    def test_fail_returns_findings(self):
        out, _ = self.go([text_reply(json.dumps(verdict([finding("critical", "wrong fact reference")])))])
        self.assertEqual(out["verdict"], "fail")
        self.assertEqual(out["findings"][0]["type"], "wrong fact reference")

    def test_garbage_is_invalid_never_pass(self):
        out, _ = self.go([text_reply("Looks good to me, pass.")])
        self.assertEqual(out["verdict"], "invalid")
        self.assertTrue(out["error"])

    def test_inconsistent_verdict_is_overruled_by_code(self):
        out, _ = self.go([text_reply(json.dumps(verdict([finding("critical")], v="pass")))])
        self.assertEqual(out["verdict"], "fail")

    def test_incomplete_run_is_invalid(self):
        cut = text_reply(json.dumps(verdict()))
        cut["stop_reason"] = "max_tokens"
        out, _ = self.go([cut])
        self.assertEqual(out["verdict"], "invalid")
        self.assertIn("incomplete", out["error"])

    def test_no_tools_one_step_and_trace_names_reviewer(self):
        out, client = self.go([text_reply(json.dumps(verdict()))])
        self.assertEqual(len(client.bodies), 1)
        body = client.bodies[0]
        self.assertNotIn("tools", body)
        self.assertNotIn("tool_choice", body)
        run_dir = self.tmp / out["run_id"]
        run = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
        self.assertEqual(run["agent"], "reviewer")
        self.assertEqual(run["tools"], [])
        self.assertEqual(run["limits"]["max_steps"], 1)
        self.assertTrue(run["prompt_hash"])
        self.assertEqual(len([e for e in trace_mod.read_events(run_dir) if e["event"] == "model_call"]), 1)

    def test_each_review_is_a_fresh_run_with_only_the_input(self):
        client = ScriptedClient([text_reply(json.dumps(verdict([finding()]))),
                                 text_reply(json.dumps(verdict()))])
        kw = dict(kind="plan", client=client, runs_dir=self.tmp, model="scripted-model")
        a = reviewer.review(PACK, DRAFT, [], **kw)
        b = reviewer.review(PACK, DRAFT, [], prior_findings=a["findings"], **kw)
        self.assertNotEqual(a["run_id"], b["run_id"])
        self.assertEqual(len(client.bodies[1]["messages"]), 1)
        sent = json.dumps(client.bodies[1]["messages"])
        self.assertIn("FINDINGS TO RE-CHECK", sent)
        self.assertNotIn("FINDINGS TO RE-CHECK", json.dumps(client.bodies[0]["messages"]))


if __name__ == "__main__":
    unittest.main()
