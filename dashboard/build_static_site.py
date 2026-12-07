"""
Static, self-contained version of the adoption dashboard (T16 public repository).

Main.dc.html needs the design-canvas runtime (support.js) and does not render on
its own, and render_dashboard.py only fills that same canvas template. So this
script builds a plain page instead:

  * it reuses the canvas layout, colours and text from Main.dc.template.html;
  * it reuses the display-only view model from render_dashboard.py (view() and
    view_v2()), which copies every figure from dashboard_metrics.json;
  * it expands the template's {{ }}, sc-if and sc-for markers itself, so there is
    no script, no external request, no CDN and no web font on the page.

Both views are on one page. View 1 shows by default; the link "#view2" shows
View 2 (CSS :target, no JavaScript). The four Investigators are shown in full
one after another instead of one at a time.

Staff-style names are not shown: approvers appear by role only.

Run from the project folder, after build_dashboard_data.py:
    python dashboard/build_static_site.py [output.html]

Standard-library Python only.
"""

import html
import json
import re
import sys
from pathlib import Path

DASH = Path(__file__).resolve().parent
sys.path.insert(0, str(DASH))
import render_dashboard as rd  # noqa: E402

DEFAULT_OUT = DASH.parent / "docs" / "T16 Demo pack" / "public" / "docs" / "site" / "index.html"

FONT = "system-ui,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"

EXTRA_CSS = """
.tab{text-decoration:none;display:inline-flex;align-items:center;background:transparent;color:#C9D2DF}
.anchor{position:absolute;top:0;left:0;width:1px;height:1px}
#view2p{display:none !important}
body:has(#view2:target, [id^="inv-"]:target) #view1p{display:none !important}
body:has(#view2:target, [id^="inv-"]:target) #view2p{display:flex !important}
body:not(:has(#view2:target, [id^="inv-"]:target)) .tab1{background:#EEF1F4;color:#142033}
body:has(#view2:target, [id^="inv-"]:target) .tab2{background:#EEF1F4;color:#142033}
.invcard{text-decoration:none}
.invcard:hover{border-color:#9DB8FF !important}
html{scroll-behavior:auto}
@media (max-width:640px){
 h1{font-size:28px !important}
 main{padding:16px 12px 0 !important;gap:20px !important}
 header > div, header > nav{padding-left:12px !important;padding-right:12px !important}
 [style*="padding:28px 32px"]{padding:20px 16px !important}
 [style*="padding:32px 36px"]{padding:20px 16px !important}
 [style*="padding:36px 36px 40px"]{padding:20px 12px 24px !important}
 [style*="padding:24px 26px"]{padding:16px 14px !important}
 [style*="padding:28px 28px 20px"]{padding:20px 16px !important}
 [style*="grid-template-columns:140px"]{grid-template-columns:92px minmax(0,1fr) 100px !important;gap:8px !important}
 [style*="grid-template-columns:190px"]{grid-template-columns:minmax(0,1fr) !important;gap:6px !important}
 [style*="flex:999 1"]{flex-basis:100% !important}
 [style*="flex:1 1 4"],[style*="flex:1 1 5"],[style*="flex:1 1 3"],[style*="flex:1 1 6"]{flex-basis:100% !important}
 h2{font-size:20px !important}
 h3{font-size:20px !important}
 .tab{min-height:44px !important;padding:0 14px !important;font-size:15px !important}
}
"""


# ---------------------------------------------------------------------------
# A small expander for the canvas template markers.
# ---------------------------------------------------------------------------
TAG = re.compile(r"<(/?)sc-(if|for)\b([^>]*)>")
VAR = re.compile(r"\{\{\s*([A-Za-z0-9_.]+)\s*\}\}")


def lookup(scope, path):
    cur = scope
    for part in path.split("."):
        if isinstance(cur, dict):
            cur = cur[part]
        else:
            raise KeyError(path)
    return cur


def parse(text):
    """Turn template text into a tree: str | ('if', expr, children) | ('for', expr, name, children)."""
    pos = 0
    stack = [[]]
    meta = []
    for m in TAG.finditer(text):
        stack[-1].append(text[pos:m.start()])
        pos = m.end()
        closing, kind, attrs = m.group(1), m.group(2), m.group(3)
        if closing:
            children = stack.pop()
            k, a = meta.pop()
            if k == "if":
                stack[-1].append(("if", a["value"], children))
            else:
                stack[-1].append(("for", a["list"], a["as"], children))
        else:
            a = dict(re.findall(r'([\w-]+)="([^"]*)"', attrs))
            for key in ("value", "list"):
                if key in a:
                    v = VAR.search(a[key])
                    a[key] = v.group(1)
            stack.append([])
            meta.append((kind, a))
    stack[-1].append(text[pos:])
    assert len(stack) == 1 and not meta, "unbalanced sc- tags"
    return stack[0]


def render(nodes, scope):
    out = []
    for n in nodes:
        if isinstance(n, str):
            out.append(VAR.sub(lambda m: html.escape(str(lookup(scope, m.group(1))), quote=True), n))
        elif n[0] == "if":
            if lookup(scope, n[1]):
                out.append(render(n[2], scope))
        else:
            for item in lookup(scope, n[1]):
                out.append(render(n[3], {**scope, n[2]: item}))
    return "".join(out)


# ---------------------------------------------------------------------------
def prepare_template(t):
    # Body of the canvas only: drop the runtime script, the helmet and the x-dc wrapper.
    body = t[t.index("<div style=\"font-family:"):t.index("</x-dc>")]
    body = body.replace("font-family:'Schibsted Grotesk',system-ui,sans-serif", f"font-family:{FONT}")

    # Tabs become links; no JavaScript.
    body = re.sub(
        r'<button type="button" onClick="\{\{ goPack \}\}"[^>]*?style="([^"]*?)background:\{\{tabPackBg\}\};color:\{\{tabPackFg\}\}">',
        r'<a class="tab tab1" href="#view1" style="\1">', body)
    body = re.sub(
        r'<button type="button" onClick="\{\{ goSystem \}\}"[^>]*?style="([^"]*?)background:\{\{tabSysBg\}\};color:\{\{tabSysFg\}\}">',
        r'<a class="tab tab2" href="#view2" style="\1">', body)
    body = body.replace("For the steering group</button>", "For the steering group</a>")
    body = body.replace("How the system worked</button>", "How the system worked</a>")

    # View wrappers so CSS :target can switch them.
    body = body.replace('<sc-if value="{{ showPack }}" hint-placeholder-val="{{ true }}">\n<div style="display:flex;flex-direction:column;gap:28px">',
                        '<div id="view1p" style="display:flex;flex-direction:column;gap:28px">')
    body = body.replace('</div>\n</sc-if>\n\n<sc-if value="{{ showSystem }}" hint-placeholder-val="{{ false }}">\n<div style="background:#101A2B;',
                        '</div>\n\n<div id="view2p" style="background:#101A2B;')
    body = body.replace('</div>\n</sc-if>\n\n<section style="background:#FFFFFF;border-radius:10px;padding:28px 32px" aria-labelledby="def-h">',
                        '</div>\n\n<section style="background:#FFFFFF;border-radius:10px;padding:28px 32px" aria-labelledby="def-h">')
    assert 'id="view1p"' in body and 'id="view2p"' in body and "showPack" not in body and "showSystem" not in body

    # Investigator picker buttons become anchors; the detail panel is repeated per Investigator.
    body = body.replace(
        '<button type="button" onClick="{{ i.pick }}" aria-pressed="{{ i.pressed }}" style="text-align:left;',
        '<a class="invcard" href="#inv-{{i.slot}}" style="text-align:left;color:#EAEFF7;')
    body = body.replace("</span>\n</button>\n</sc-for>\n</div>\n\n<div style=\"background:#18243A;border:1px solid #2A3954;border-radius:10px;padding:24px 26px;display:flex;flex-direction:column;gap:20px\">",
                        "</span>\n</a>\n</sc-for>\n</div>\n\n<sc-for list=\"{{invs}}\" as=\"cur\">\n<div id=\"inv-{{cur.slot}}\" style=\"background:#18243A;border:1px solid #2A3954;border-radius:10px;padding:24px 26px;display:flex;flex-direction:column;gap:20px\">")
    body = body.replace("</sc-if>\n</div>\n</section>\n\n<section style=\"display:flex;flex-wrap:wrap;gap:24px\" aria-labelledby=\"cp-h\">",
                        "</sc-if>\n</div>\n</sc-for>\n</section>\n\n<section style=\"display:flex;flex-wrap:wrap;gap:24px\" aria-labelledby=\"cp-h\">")
    assert "{{ i.pick }}" not in body and 'as="cur"' in body

    # The tab labels in the template are the canvas's; the page is otherwise unchanged.
    return body


def scrub(obj, people):
    """Remove personal-style names from every string in the view model."""
    if isinstance(obj, str):
        s = re.sub(r"\b[A-Z][a-z]+ [A-Z][a-z]+ \(([^)]*(?:lead|Officer))\)", r"\1", obj)
        s = s.replace("Programme Lead (Programme lead)", "Programme lead")
        for name, role in people.items():
            s = s.replace(f"{name}, {role}", role).replace(f"{name} ({role})", role).replace(name, role)
        return s
    if isinstance(obj, list):
        return [scrub(x, people) for x in obj]
    if isinstance(obj, dict):
        return {k: scrub(v, people) for k, v in obj.items()}
    return obj


def build(metrics):
    vm = rd.view(metrics)
    vm.update(rd.view_v2(metrics))
    # No personal names: approvers by role only.
    vm["approvals"] = [{**a, "who": a["who"].split(" (")[0]} for a in vm["approvals"]]  # role only
    # Fictional stand-in names stay out of the page: "Name (Role)" becomes "Role", "Name, Role" becomes "Role".
    people = {a["approver_name"]: a["approver_role"] for a in metrics["v2"]["approvals"]
              if a["approver_name"].lower() != a["approver_role"].lower()}
    vm = scrub(vm, people)
    for i in vm["invs"]:
        i["tabBg"], i["tabBorder"] = "#18243A", "#2A3954"
    template = (DASH / "Main.dc.template.html").read_text(encoding="utf-8")
    body = render(parse(prepare_template(template)), vm)
    head = (
        '<!doctype html>\n<html lang="en-GB">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        "<title>AI Adoption Control Tower - dashboard (synthetic data, simulated run)</title>\n"
        "<style>\nbody{margin:0;position:relative;background:#EEF1F4}\na{color:#1F4FD8}a:hover{color:#142033}\n"
        "*{box-sizing:border-box}\n.num{font-variant-numeric:tabular-nums}\n"
        + EXTRA_CSS + '</style>\n</head>\n<body>\n<span class="anchor" id="view1"></span><span class="anchor" id="view2"></span>\n')
    return head + body + "\n</body>\n</html>\n"


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_OUT
    metrics = json.loads((DASH / "dashboard_metrics.json").read_text(encoding="utf-8"))
    page = build(metrics)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8", newline="\n")
    print(f"Wrote {out.name} ({len(page):,} characters) to {out.parent}")


if __name__ == "__main__":
    main()
