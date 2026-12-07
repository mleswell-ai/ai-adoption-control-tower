"""
Tests for the static dashboard page (dashboard/build_static_site.py).

Run from the project folder:
    python -m unittest dashboard/test_static_site.py -v

The page is parsed, and its figures are compared with dashboard_metrics.json and the saved run
in dashboard/run_capture. Standard-library Python only.
"""

import json
import re
import sys
import unittest
from html.parser import HTMLParser
from pathlib import Path

DASH = Path(__file__).resolve().parent
sys.path.insert(0, str(DASH))
import build_static_site as bs  # noqa: E402
import render_dashboard as rd  # noqa: E402

METRICS = json.loads((DASH / "dashboard_metrics.json").read_text(encoding="utf-8"))
PACK_RUN = json.loads((DASH / "run_capture" / "runs" / "RUN-c07dc1c98d07" / "pack_run.json").read_text(encoding="utf-8"))
NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")


class TextParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.text, self.tags, self.attrs, self._skip = [], [], [], 0

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.attrs.extend(attrs)
        if tag in ("style", "script"):
            self._skip += 1

    def handle_endtag(self, tag):
        if tag in ("style", "script"):
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip:
            self.text.append(data)


def parse(page):
    p = TextParser()
    p.feed(page)
    return p


PAGE = bs.build(METRICS)
P = parse(PAGE)
TEXT = re.sub(r"\s+", " ", " ".join(P.text))


def numbers_in(obj, out):
    if isinstance(obj, bool):
        return
    if isinstance(obj, (int, float)):
        out.add(abs(float(obj)))
    elif isinstance(obj, str):
        for t in NUM.findall(obj):
            out.add(float(t.replace(",", "")))
    elif isinstance(obj, dict):
        for k, v in obj.items():
            numbers_in(k, out)
            numbers_in(v, out)
    elif isinstance(obj, list):
        for v in obj:
            numbers_in(v, out)


def places(token):
    return len(token.split(".")[1]) if "." in token else 0


class FigureTests(unittest.TestCase):
    def test_every_number_on_the_page_comes_from_the_json_or_the_fixed_text(self):
        allowed = set()
        numbers_in(METRICS, allowed)
        # fixed wording that is not data: the canvas template text, the metric definitions, the render script labels
        static = re.sub(r"\{\{.*?\}\}", " ", (DASH / "Main.dc.template.html").read_text(encoding="utf-8"))
        static = re.sub(r"<[^>]+>", " ", static)
        numbers_in(static, allowed)
        numbers_in([list(d) for d in rd.DEFINITIONS], allowed)
        # table positions and block labels written by the script, not data
        numbers_in(["Stage 1 2 3 4 5 6 7 8 9 10 Slot 1 2 3 4 wk 3-6 7-10 11-14 15-18 19-22 23-26 1 to 5"], allowed)
        # the one figure the page adds up: checking plus rework hours (equals claimed minus net, asserted below)
        v = METRICS["value"]
        both = v["verified_checking_hours"] + v["verified_rework_hours"]
        self.assertEqual(both, v["verified_claimed_hours"] - v["verified_net_hours"])
        allowed.add(float(both))
        unexplained = []
        for t in NUM.findall(TEXT):
            v = float(t.replace(",", ""))
            tol = 0.5 * 10 ** -places(t) + 1e-9
            if not any(abs(v - a) <= tol for a in allowed):
                unexplained.append(t)
        self.assertEqual(unexplained, [], "numbers on the page that no JSON value explains")

    def test_headline_figures_equal_the_json(self):
        firm = METRICS["firm"]
        fin = next(f for f in METRICS["functions"] if f["function"] == "Finance")
        v = METRICS["value"]
        expect = [
            f"{firm['weekly_active_pct']:.1f}%",
            f"{fin['weekly_active_pct']:.1f}%",
            f"{-fin['gap_to_rest_points']:.1f}",
            f"{v['verified_net_hours']:,}",
            f"{v['cautious_hours']:,}", f"{v['downside_hours']:,}",
            f"{v['unverified_claimed_hours']:,}",
            f"{firm['capability_month6_pass_pct']:.1f}%", f"{firm['capability_baseline_pass_pct']:.1f}%",
            f"{firm['capability_month6_took']:,}",
            f"{firm['functions_at_or_above_target']} of {len(METRICS['functions'])}",
        ]
        for e in expect:
            self.assertIn(e, TEXT, e)

    def test_every_function_row_matches(self):
        for f in METRICS["functions"]:
            self.assertIn(f"{f['weekly_active_pct']:.1f}%", TEXT)
            self.assertIn(f["short_name"], TEXT)
            self.assertIn(f"{f['headcount']:,}", TEXT)
            if f["function"] == "Finance":          # only the lead chart prints block values; other rows are bars
                for r in f["block_rates_pct"]:
                    self.assertIn(f"{r:.1f}", TEXT)

    def test_system_view_figures_equal_the_json(self):
        v2 = METRICS["v2"]
        run = v2["run"]
        expect = [
            f"{v2['system_check']['passed']} of {v2['system_check']['out_of']}",
            f"{run['tokens_estimated']:,}", f"{run['token_share_pct']}%", f"{run['token_limit']:,}",
            f"{run['most_at_once']} of {run['max_at_once_allowed']}", run["pack_run_id"], run["pack_id"],
        ]
        for e in expect:
            self.assertIn(e, TEXT, e)
        self.assertIn(f">{run['figures_checked']}<", PAGE.replace(" ", ""))
        for s in v2["evaluation"]["systems"]:
            self.assertIn(f"{s['passed']} of {s['out_of']}", TEXT)
            self.assertIn(f"{s['wilson95_low_pct']}% to {s['wilson95_high_pct']}%", TEXT)
        for r in v2["licence"]["rows"]:
            self.assertIn(f"{float(r['quarter_cost_gbp']):,.0f}", TEXT)
            self.assertIn(f"{r['verified_net_hours']:,}", TEXT)
        for i in v2["investigators"]:
            self.assertIn(f"{i['steps']} of {i['max_steps']} steps", TEXT)
            self.assertIn(f"{i['tokens_estimated']:,} estimated tokens", TEXT)

    def test_run_figures_equal_the_saved_run(self):
        run = METRICS["v2"]["run"]
        self.assertEqual(run["figures_checked"], PACK_RUN["figures_checked"])
        self.assertEqual(run["pack_run_id"], PACK_RUN["pack_run_id"])
        self.assertEqual(run["model_runs"], len(PACK_RUN["role_runs"]))
        self.assertIn(f"{PACK_RUN['figures_checked']}", TEXT)
        self.assertIn(PACK_RUN["pack_run_id"], TEXT)

    def test_page_is_built_from_a_json_change(self):
        import copy
        m = copy.deepcopy(METRICS)
        m["value"]["verified_net_hours"] = 987654
        self.assertIn("987,654", re.sub(r"\s+", " ", " ".join(parse(bs.build(m)).text)))


class PageRuleTests(unittest.TestCase):
    def test_both_views_and_labels_present(self):
        for s in ("For the steering group", "How the system worked", "Synthetic data, simulated run",
                  'id="view1p"', 'id="view2p"', 'id="view2"', "Not a live model run"):
            self.assertIn(s, PAGE)
        for n in (1, 2, 3, 4):
            self.assertIn(f'id="inv-{n}"', PAGE)

    def test_self_contained(self):
        self.assertNotIn("<script", PAGE)
        self.assertNotIn("support.js", PAGE)
        self.assertEqual(re.findall(r"https?://", PAGE), [])
        self.assertNotIn("@import", PAGE)
        self.assertNotIn("<link", PAGE)
        self.assertNotIn("<img", PAGE)
        urls = [v for k, v in P.attrs if k in ("href", "src") and v]
        self.assertTrue(all(u.startswith("#") for u in urls), urls)

    def test_no_artifact_or_claude_links(self):
        low = PAGE.lower()
        for bad in ("claude.ai", "artifact", "anthropic"):
            self.assertNotIn(bad, low)

    def test_no_personal_names(self):
        names = {a["approver_name"] for a in METRICS["v2"]["approvals"]}
        names |= {"Imran Haddad", "Daniel Osei", "Alexis Brennan", "Priya Shah"}
        for n in names:
            if n.lower() in ("programme lead", "chief of staff"):
                continue
            self.assertNotIn(n, PAGE)
        self.assertEqual(re.findall(r"\b[A-Z][a-z]+ [A-Z][a-z]+ \((?:[^)]*lead|[^)]*Officer)\)", TEXT), [])

    def test_no_unfilled_markers_and_no_user_paths(self):
        for s in ("{{", "}}", "sc-if", "sc-for", "__VIEW_JSON__", "C:\\", "C:/", "Users"):
            self.assertNotIn(s, PAGE)

    def test_readable_on_a_phone(self):
        self.assertIn('name="viewport" content="width=device-width, initial-scale=1"', PAGE)
        self.assertIn("@media (max-width:640px)", PAGE)
        self.assertIn("overflow-x:auto", PAGE)             # wide tables scroll inside their card

    def test_no_em_or_en_dashes(self):
        self.assertNotIn("\u2014", PAGE)
        self.assertNotIn("\u2013", PAGE)

    def test_build_is_repeatable_and_matches_file_on_disk(self):
        self.assertEqual(bs.build(METRICS), PAGE)
        if bs.DEFAULT_OUT.exists():
            self.assertEqual(bs.DEFAULT_OUT.read_text(encoding="utf-8"), PAGE)


if __name__ == "__main__":
    unittest.main()
