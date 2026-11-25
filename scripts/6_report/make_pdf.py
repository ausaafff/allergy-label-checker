"""Turn REPORT.md into REPORT.pdf (A4), using the free `markdown` package + headless Google Chrome.

Run:     .venv/bin/python scripts/6_report/make_pdf.py
Output:  REPORT.pdf
"""
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parents[2]
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

CSS = """
@page { size: A4; margin: 18mm 16mm 18mm 16mm; }
body { font: 10.5pt/1.5 -apple-system, "Helvetica Neue", Arial, sans-serif; color: #2f3b3a; }
h1 { font-size: 22pt; color: #4a7568; margin: 0 0 6pt; }
h2 { font-size: 15pt; color: #4a7568; border-bottom: 1.5px solid #c9d8d2; padding-bottom: 3pt; margin-top: 20pt;
     break-after: avoid; }
h3 { font-size: 12pt; color: #2f3b3a; margin-top: 14pt; break-after: avoid; }
a { color: #4a7568; text-decoration: none; }
table { border-collapse: collapse; width: 100%; margin: 8pt 0; font-size: 9.5pt; break-inside: avoid; }
th { background: #e9f2ee; color: #2f3b3a; text-align: left; }
th, td { border: 1px solid #dcd7cc; padding: 4pt 6pt; vertical-align: top; }
tr:nth-child(even) td { background: #faf9f6; }
code { font: 9pt Menlo, monospace; background: #f3f1eb; padding: 1px 3px; border-radius: 3px; }
pre { background: #f3f1eb; padding: 8pt 10pt; border-radius: 6px; font-size: 7.6pt; overflow: hidden;
      white-space: pre; break-inside: avoid; }
pre code { background: none; padding: 0; }
blockquote { margin: 8pt 0; padding: 6pt 12pt; background: #fbf2e1; border-left: 4px solid #e2c48a; border-radius: 4px; }
blockquote p { margin: 0; }
hr { border: 0; border-top: 1px solid #e9e5dc; margin: 14pt 0; }
li { margin: 2pt 0; }
"""

LIST = re.compile(r"^\s*([-*]|\d+\.) ")


def prepare(md: str) -> str:
    """Make GitHub-style Markdown readable for the `markdown` package: a blank line before each list, nested
    bullets indented by 4 spaces (GitHub accepts 2), and line breaks kept in the title block."""
    out, in_code = [], False
    for line in md.splitlines():
        if line.startswith("```"):
            in_code = not in_code
        if not in_code:
            if LIST.match(line) and out and out[-1].strip() and not LIST.match(out[-1]) \
                    and not out[-1].startswith("    "):
                out.append("")
            m = re.match(r"^( +)([-*]|\d+\.) ", line)
            if m and len(m.group(1)) < 4:
                line = "    " + line.lstrip()
            if line.startswith("**") and out and out[-1].startswith("**Live app"):
                out[-1] += "  "                        # keep the line break
        out.append(line)
    return "\n".join(out)


text = prepare((ROOT / "REPORT.md").read_text())
body = markdown.markdown(text, extensions=["tables", "fenced_code", "sane_lists"])
html = f"<!doctype html><html><head><meta charset='utf-8'><title>Allergy Label Risk Checker: Final Report</title>" \
       f"<style>{CSS}</style></head><body>{body}</body></html>"

with tempfile.TemporaryDirectory() as tmp:
    page = Path(tmp) / "report.html"
    page.write_text(html)
    out = Path(tmp) / "report.pdf"
    subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                    f"--user-data-dir={tmp}/chrome", f"--print-to-pdf={out}", page.as_uri()],
                   check=True, capture_output=True, timeout=120)
    shutil.copy2(out, ROOT / "REPORT.pdf")
print(f"Saved {ROOT / 'REPORT.pdf'} ({(ROOT / 'REPORT.pdf').stat().st_size // 1024} KB)")
