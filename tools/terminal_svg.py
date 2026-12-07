"""
Render the real output of `python tests/system_check.py` as an SVG terminal window.

    python tools/terminal_svg.py [output.svg]

It runs the command from the project folder, captures its output, replaces every
absolute Windows path with <scratch>, and draws the text on a dark terminal card
with the title bar "python tests/system_check.py". The text is otherwise the real
output. If it is longer than MAX_LINES, the first and last KEEP lines are kept with
a "..." line between, and an XML comment in the SVG says so.

Standard-library Python only. Fictional Services, synthetic data.
"""

import re
import subprocess
import sys
from html import escape
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = PROJECT / "docs" / "T16 Demo pack" / "public" / "docs" / "assets" / "system-check.svg"
TITLE = "python tests/system_check.py"
MAX_LINES, KEEP = 40, 18
CHAR_W, LINE_H, FONT = 8.4, 20, 14
PAD = 20
ABS_PATH = re.compile(r"[A-Za-z]:[\\/][^\s'\"<>|]*")


def capture():
    r = subprocess.run([sys.executable, "tests/system_check.py"], cwd=PROJECT,
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    return (r.stdout + r.stderr), r.returncode


def clean(text):
    text = ABS_PATH.sub("<scratch>", text)
    return [ln.rstrip() for ln in text.replace("\r\n", "\n").split("\n")]


def colour(line):
    if line.startswith("PASS"):
        return "#7EE787"
    if line.startswith("FAIL"):
        return "#FF7B72"
    return "#C9D1D9"


def build(lines, note):
    width = int(max(len(x) for x in lines + [TITLE]) * CHAR_W + 2 * PAD)
    width = max(width, 640)
    top = 44
    height = top + len(lines) * LINE_H + PAD + 6
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
           f'viewBox="0 0 {width} {height}" role="img" aria-label="Terminal window showing the output of {escape(TITLE)}">']
    if note:
        out.append(f"<!-- {note} -->")
    out.append(f'<rect width="{width}" height="{height}" rx="10" fill="#0D1117"/>')
    out.append(f'<rect width="{width}" height="34" rx="10" fill="#161B22"/>')
    out.append(f'<rect y="24" width="{width}" height="10" fill="#161B22"/>')
    for i, c in enumerate(("#FF5F56", "#FFBD2E", "#27C93F")):
        out.append(f'<circle cx="{20 + i * 20}" cy="17" r="6" fill="{c}"/>')
    out.append(f'<text x="{width // 2}" y="22" text-anchor="middle" font-family="Consolas,Menlo,monospace" '
               f'font-size="13" fill="#8B949E">{escape(TITLE)}</text>')
    for n, ln in enumerate(lines):
        y = top + 14 + n * LINE_H
        out.append(f'<text x="{PAD}" y="{y}" xml:space="preserve" font-family="Consolas,Menlo,\'DejaVu Sans Mono\',monospace" '
                   f'font-size="{FONT}" fill="{colour(ln)}">{escape(ln)}</text>')
    out.append("</svg>")
    return "\n".join(out) + "\n"


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_OUT
    text, code = capture()
    lines = clean(text)
    while lines and not lines[-1]:
        lines.pop()
    note = ""
    if len(lines) > MAX_LINES:
        note = (f"Caption: the real output was {len(lines)} lines. Only the first {KEEP} and last {KEEP} are "
                f"shown, with a ... line between. Absolute paths are replaced by <scratch>.")
        lines = lines[:KEEP] + ["..."] + lines[-KEEP:]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(build(lines, note), encoding="utf-8", newline="\n")
    print(f"Wrote {out} ({len(lines)} lines shown, command exit code {code})")


if __name__ == "__main__":
    main()
