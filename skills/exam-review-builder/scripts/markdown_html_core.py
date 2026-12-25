# -*- coding: utf-8 -*-
"""Build standalone HTML review pages from Markdown files.

The Markdown used here is a constrained subset:
- ATX headings #..####
- paragraphs, blockquotes, flat/nested bullet & ordered lists
- pipe tables
- fenced code blocks
- display math blocks delimited by $$ ... $$
- inline math $...$ (protected before HTML escaping)
- **bold**, `code`, [text](url) links
"""
from __future__ import annotations

import base64
import html
import mimetypes
import os
import re
from pathlib import Path

BASE = Path(__file__).resolve().parent
OUT = BASE / "期末复习资料"
ASSETS = OUT / "assets"
ANIMATIONS = OUT / "animations"

LIST_RE = re.compile(r"^(\s*)([-*+]|\d+\.)\s+(.*)$")
HEADING_RE = re.compile(r"^(#{1,4})\s+(.*)$")
HR_RE = re.compile(r"^\s{0,3}(?:-{3,}|\*{3,}|_{3,})\s*$")

MATH_INLINE_RE = re.compile(r"(?<!\\)\$(?!\$)(.+?)(?<!\\)\$")
MATH_PAREN_RE = re.compile(r"\\\((.+?)\\\)")
CODE_RE = re.compile(r"`([^`]+)`")
LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
IMAGE_RE = re.compile(r"^!\[([^\]]*)\]\(([^)]+)\)\s*$")
ANIM_RE = re.compile(r"^<!--\s*ANIM:([A-Za-z0-9_-]+)\s*-->\s*$")


def esc(text: str) -> str:
    return html.escape(text, quote=False)


def inline(text: str) -> str:
    """Convert inline Markdown, protecting math and code first."""
    tokens: list[str] = []

    def stash(value: str) -> str:
        tokens.append(value)
        return f"\x01{len(tokens) - 1}\x01"

    # Protect inline math ($...$ and \(...\)).
    def math_repl(m: re.Match) -> str:
        body = m.group(1)
        return stash(f'<span class="math inline">\\({esc(body)}\\)</span>')

    text = MATH_INLINE_RE.sub(math_repl, text)
    text = MATH_PAREN_RE.sub(math_repl, text)

    # Protect code spans.
    def code_repl(m: re.Match) -> str:
        return stash(f"<code>{esc(m.group(1))}</code>")

    text = CODE_RE.sub(code_repl, text)

    # Escape remaining HTML, then apply the light inline formatting.
    text = esc(text)
    text = BOLD_RE.sub(r"<strong>\1</strong>", text)
    text = LINK_RE.sub(r'<a href="\2">\1</a>', text)

    # Restore tokens. Content of math/code was already escaped by the token builder.
    def restore(m: re.Match) -> str:
        return tokens[int(m.group(1))]

    text = re.sub(r"\x01(\d+)\x01", restore, text)
    return text


def join_lines(lines: list[str]) -> str:
    """Join soft-wrapped lines; honour Markdown hard breaks (two trailing spaces)."""
    parts: list[str] = []
    for i, line in enumerate(lines):
        stripped = line.rstrip()
        hard = len(line) - len(line.rstrip(" ")) >= 2
        parts.append(inline(stripped.strip()))
        if i != len(lines) - 1:
            if hard:
                parts.append("<br>")
            else:
                prev = stripped[-1:] if stripped else ""
                nxt = lines[i + 1].lstrip()[:1]
                cjk_prev = bool(re.match(r"[\u3000-\u9fff\uf900-\ufaff，。；：、！？）》”’]", prev))
                cjk_next = bool(re.match(r"[\u3000-\u9fff\uf900-\ufaff，。；：、！？》（《“‘]", nxt))
                parts.append("" if (cjk_prev or cjk_next) else " ")
    return "".join(parts)


class Renderer:
    def __init__(self, lines: list[str]):
        self.lines = lines
        self.heading_no = 0

    def heading(self, level: int, text: str) -> str:
        self.heading_no += 1
        hid = f"sec-{self.heading_no}"
        tag = f"h{level}"
        cls = "toc-" + tag if level in (2, 3) else ""
        cls_attr = f' class="{cls}"' if cls else ""
        return f'<{tag} id="{hid}"{cls_attr}>{inline(text)}<a class="anchor" href="#{hid}" aria-label="链接"></a></{tag}>'

    def display_math(self, body: str) -> str:
        return f'<div class="math-display">\\[{esc(body)}\\]</div>'

    def figure(self, alt: str, src: str) -> str:
        path = (OUT / src).resolve()
        if not path.exists():
            path = (BASE / src).resolve()
        if not path.exists():
            return f'<p class="missing-figure">[缺少图片：{esc(alt)}（{esc(src)}）]</p>'
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        data = base64.b64encode(path.read_bytes()).decode("ascii")
        caption = f"<figcaption>{esc(alt)}</figcaption>" if alt else ""
        return (
            f'<figure class="figure"><img src="data:{mime};base64,{data}" '
            f'alt="{esc(alt)}">{caption}</figure>'
        )

    def animation(self, key: str) -> str:
        frag = ANIMATIONS / f"{key}.html"
        if not frag.exists():
            return f'<p class="missing-figure">[缺少动画：{esc(key)}]</p>'
        return frag.read_text(encoding="utf-8")

    def table(self, raw_lines: list[str]) -> str:
        rows = []
        for line in raw_lines:
            s = line.strip()
            if s.startswith("|"):
                s = s[1:]
            if s.endswith("|"):
                s = s[:-1]
            rows.append([c.strip() for c in s.split("|")])
        if len(rows) < 2:
            return "<pre>" + esc("\n".join(raw_lines)) + "</pre>"
        header = rows[0]
        aligns: list[str] = []
        for c in rows[1]:
            c = c.strip()
            if c.startswith(":") and c.endswith(":"):
                aligns.append("center")
            elif c.endswith(":"):
                aligns.append("right")
            else:
                aligns.append("left")
        body_rows = rows[2:]
        out = ['<div class="table-wrap"><table>', "<thead><tr>"]
        for i, cell in enumerate(header):
            al = aligns[i] if i < len(aligns) else "left"
            out.append(f'<th style="text-align:{al}">{inline(cell)}</th>')
        out.append("</tr></thead><tbody>")
        for row in body_rows:
            out.append("<tr>")
            for i in range(len(header)):
                cell = row[i] if i < len(row) else ""
                al = aligns[i] if i < len(aligns) else "left"
                out.append(f'<td style="text-align:{al}">{inline(cell)}</td>')
            out.append("</tr>")
        out.append("</tbody></table></div>")
        return "".join(out)

    def list_block(self, start: int) -> tuple[str, int]:
        """Parse a (possibly nested) list starting at start. Returns (html, next_index)."""
        lines = self.lines
        first = lines[start]
        m0 = LIST_RE.match(first)
        if not m0:
            return "", start
        base_indent = len(m0.group(1))
        ordered0 = m0.group(2).endswith(".")
        out: list[str] = []
        tag = "ol" if ordered0 else "ul"
        out.append(f"<{tag}>")
        i = start
        while i < len(lines):
            line = lines[i]
            if not line.strip():
                # A blank line ends the list unless the next nonblank is still an item at the same indent.
                j = i + 1
                while j < len(lines) and not lines[j].strip():
                    j += 1
                if j < len(lines):
                    mj = LIST_RE.match(lines[j])
                    if mj and len(mj.group(1)) >= base_indent:
                        i = j
                        continue
                break
            m = LIST_RE.match(line)
            if not m:
                break
            indent = len(m.group(1))
            if indent < base_indent:
                break
            if indent > base_indent:
                nested, i = self.list_block(i)
                # Attach nested list to the previous li.
                if out and out[-1].endswith("</li>"):
                    out[-1] = out[-1][:-5] + nested + "</li>"
                else:
                    out.append(nested)
                continue
            ordered = m.group(2).endswith(".")
            if ordered != ordered0:
                break
            content = m.group(3)
            item_html = inline(content)
            i += 1
            # Collect following nested list(s), if any.
            nested_html = ""
            while i < len(lines):
                nl = lines[i]
                if not nl.strip():
                    # Look past blank lines for a nested item.
                    j = i + 1
                    while j < len(lines) and not lines[j].strip():
                        j += 1
                    if j < len(lines) and LIST_RE.match(lines[j]) and len(LIST_RE.match(lines[j]).group(1)) > indent:
                        i = j
                        continue
                    break
                nm = LIST_RE.match(nl)
                if not nm:
                    break
                if len(nm.group(1)) > indent:
                    nested, i = self.list_block(i)
                    nested_html += nested
                    continue
                break
            out.append(f"<li>{item_html}{nested_html}</li>")
        out.append(f"</{tag}>")
        return "".join(out), i

    def render(self, lines: list[str] | None = None) -> str:
        if lines is None:
            lines = self.lines
        out: list[str] = []
        i = 0
        n = len(lines)
        while i < n:
            line = lines[i]
            if not line.strip():
                i += 1
                continue

            # Fenced code block
            if line.strip().startswith("```"):
                fence = line.strip()[:3]
                i += 1
                code_lines = []
                while i < n and not lines[i].strip().startswith(fence):
                    code_lines.append(lines[i])
                    i += 1
                if i < n:
                    i += 1
                out.append("<pre><code>" + esc("\n".join(code_lines)) + "</code></pre>")
                continue

            # Display math block
            if line.strip().startswith("$$"):
                first = line.strip()
                if len(first) > 3 and first.endswith("$$"):
                    body = first[2:-2]
                    out.append(self.display_math(body))
                    i += 1
                    continue
                body_lines = [first[2:]]
                i += 1
                while i < n:
                    s = lines[i].strip()
                    if s.endswith("$$"):
                        body_lines.append(s[:-2])
                        i += 1
                        break
                    body_lines.append(lines[i])
                    i += 1
                out.append(self.display_math("\n".join(body_lines).strip()))
                continue

            # Inline animation placeholder
            am = ANIM_RE.match(line.strip())
            if am:
                out.append(self.animation(am.group(1)))
                i += 1
                continue

            # Standalone image -> figure
            im = IMAGE_RE.match(line.strip())
            if im:
                out.append(self.figure(im.group(1), im.group(2)))
                i += 1
                continue

            # Heading
            hm = HEADING_RE.match(line)
            if hm:
                level = len(hm.group(1))
                out.append(self.heading(level, hm.group(2)))
                i += 1
                continue

            # Horizontal rule
            if HR_RE.match(line):
                out.append("<hr>")
                i += 1
                continue

            # Table
            if line.strip().startswith("|"):
                rows = []
                while i < n and lines[i].strip().startswith("|"):
                    rows.append(lines[i])
                    i += 1
                out.append(self.table(rows))
                continue

            # Blockquote
            if line.lstrip().startswith(">"):
                inner = []
                while i < n and lines[i].lstrip().startswith(">"):
                    s = lines[i].lstrip()[1:]
                    if s.startswith(" "):
                        s = s[1:]
                    inner.append(s)
                    i += 1
                out.append("<blockquote>" + self.render(inner) + "</blockquote>")
                continue

            # List
            if LIST_RE.match(line):
                html_list, i = self.list_block(i)
                out.append(html_list)
                continue

            # Paragraph
            para = [line]
            i += 1
            while i < n:
                nxt = lines[i]
                if not nxt.strip():
                    break
                if (HEADING_RE.match(nxt) or nxt.strip().startswith("|")
                        or nxt.lstrip().startswith(">") or LIST_RE.match(nxt)
                        or nxt.strip().startswith("```")
                        or nxt.strip().startswith("$$")
                        or nxt.strip().startswith("<!--")
                        or IMAGE_RE.match(nxt.strip())
                        or HR_RE.match(nxt)):
                    break
                para.append(nxt)
                i += 1
            out.append(f"<p>{join_lines(para)}</p>")
        return "\n".join(out)


TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN" class="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="{desc}">
<script>
try {{ if (localStorage.getItem('review-color-scheme') === 'light') document.documentElement.classList.remove('dark'); }} catch (e) {{}}
</script>
<title>{title}</title>
<style>
:root {{
  --accent: {accent};
  --accent-dark: {accent_dark};
  --accent-light: {accent_light};
  --bg: #eef2f7;
  --paper: #ffffff;
  --text: #1f2937;
  --muted: #64748b;
  --line: #e2e8f0;
  --code-bg: #f1f5f9;
}}
* {{ box-sizing: border-box; }}
html {{ scroll-behavior: smooth; }}
body {{
  margin: 0; color: var(--text); background: var(--bg);
  font-family: "Segoe UI", "Microsoft YaHei", "PingFang SC", "Noto Sans SC", sans-serif;
  font-size: 16px; line-height: 1.85;
}}
#progress {{
  position: fixed; top: 0; left: 0; height: 3px; width: 0;
  background: linear-gradient(90deg, var(--accent), var(--accent-dark));
  z-index: 1000; transition: width .12s linear;
}}
.layout {{ display: grid; grid-template-columns: 300px minmax(0, 1fr); }}
.sidebar {{
  position: sticky; top: 0; height: 100vh; overflow-y: auto;
  padding: 26px 20px 30px; background: #0f172a; color: #e2e8f0;
  border-right: 1px solid rgba(255,255,255,.08); z-index: 20;
}}
.brand {{ font-size: 13px; letter-spacing: .12em; color: #94a3b8; margin-bottom: 8px; }}
.side-title {{ font-size: 20px; line-height: 1.45; font-weight: 700; margin: 0 0 18px; }}
.side-actions {{ display: flex; gap: 8px; margin-bottom: 20px; }}
.side-actions button, .side-actions a {{
  flex: 1; text-align: center; text-decoration: none; cursor: pointer;
  border: 1px solid rgba(255,255,255,.16); border-radius: 8px;
  background: rgba(255,255,255,.06); color: #e2e8f0; padding: 8px 6px; font-size: 13px;
}}
.side-actions button:hover, .side-actions a:hover {{ background: rgba(255,255,255,.14); }}
.toc-title {{ font-size: 12px; letter-spacing: .14em; color: #94a3b8; margin: 4px 0 10px; }}
#toc ul {{ list-style: none; margin: 0; padding: 0; }}
#toc li {{ margin: 0; padding: 0; }}
#toc a {{
  display: block; padding: 5px 8px; margin: 2px 0; border-radius: 6px;
  color: #cbd5e1; text-decoration: none; font-size: 13px; line-height: 1.5;
  border-left: 2px solid transparent;
}}
#toc a:hover {{ color: #fff; background: rgba(255,255,255,.07); }}
#toc a.toc-h3 {{ padding-left: 20px; font-size: 12.5px; color: #94a3b8; }}
#toc a.active {{ color: #fff; background: rgba(255,255,255,.11); border-left-color: var(--accent); }}
.side-foot {{ margin-top: 26px; padding-top: 16px; border-top: 1px solid rgba(255,255,255,.1); font-size: 12px; color: #64748b; line-height: 1.7; }}
main {{ min-width: 0; padding: 34px 38px 60px; }}
.page {{ max-width: 1000px; margin: 0 auto; }}
.hero {{
  background: linear-gradient(135deg, var(--accent-dark), var(--accent));
  color: #fff; border-radius: 16px; padding: 30px 34px 28px;
  box-shadow: 0 12px 32px rgba(15,23,42,.14); margin-bottom: 22px;
}}
.hero .kicker {{ font-size: 12px; letter-spacing: .16em; opacity: .82; margin-bottom: 8px; }}
.hero h1 {{ margin: 0 0 10px; font-size: 30px; line-height: 1.35; font-weight: 800; }}
.hero p {{ margin: 0; opacity: .9; font-size: 14px; }}
.paper {{
  background: var(--paper); border-radius: 16px; padding: 34px 40px 44px;
  box-shadow: 0 6px 22px rgba(15,23,42,.06); border: 1px solid rgba(226,232,240,.8);
}}
h1, h2, h3, h4 {{ line-height: 1.45; }}
h2 {{
  font-size: 24px; margin: 44px 0 16px; padding-left: 14px;
  border-left: 5px solid var(--accent); color: var(--accent-dark);
  scroll-margin-top: 20px;
}}
h3 {{ font-size: 19px; margin: 28px 0 10px; color: #0f172a; scroll-margin-top: 20px; }}
h4 {{ font-size: 16.5px; margin: 22px 0 8px; color: #334155; }}
h2 .anchor, h3 .anchor {{ text-decoration: none; color: var(--accent); opacity: 0; margin-left: 8px; font-weight: 400; font-size: .8em; }}
h2:hover .anchor, h3:hover .anchor {{ opacity: .7; }}
p {{ margin: 10px 0; }}
a {{ color: var(--accent); }}
strong {{ color: #0f172a; }}
blockquote {{
  margin: 16px 0; padding: 12px 18px; border-left: 4px solid var(--accent);
  background: var(--accent-light); border-radius: 0 10px 10px 0; color: #334155;
}}
blockquote p {{ margin: 6px 0; }}
ul, ol {{ margin: 10px 0 12px; padding-left: 26px; }}
li {{ margin: 4px 0; }}
li > ul, li > ol {{ margin: 4px 0; }}
code {{ background: var(--code-bg); padding: 2px 6px; border-radius: 5px; font-size: .92em; }}
pre {{ background: #0f172a; color: #e2e8f0; padding: 14px 16px; border-radius: 10px; overflow-x: auto; }}
pre code {{ background: transparent; padding: 0; color: inherit; }}
.table-wrap {{ overflow-x: auto; margin: 16px 0 20px; }}
table {{ border-collapse: collapse; width: 100%; font-size: 14.5px; line-height: 1.65; }}
th, td {{ border: 1px solid var(--line); padding: 8px 10px; vertical-align: top; }}
th {{ background: var(--accent-light); color: var(--accent-dark); font-weight: 700; white-space: nowrap; }}
tbody tr:nth-child(even) {{ background: #f8fafc; }}
tbody tr:hover {{ background: #f1f5fb; }}
figure.figure {{ margin: 22px 0 26px; text-align: center; }}
figure.figure img {{
  display: block; max-width: 100%; height: auto; margin: 0 auto;
  border: 1px solid #e2e8f0; border-radius: 12px; background: #fff;
  box-shadow: 0 4px 18px rgba(15,23,42,.06);
}}
figure.figure figcaption {{ margin-top: 8px; font-size: 13px; color: var(--muted); line-height: 1.65; }}
.missing-figure {{ color: #b91c1c; background: #fef2f2; border: 1px solid #fecaca; padding: 8px 12px; border-radius: 8px; }}
.anim-card {{
  margin: 22px 0 26px; border: 1px solid #dbeafe; border-radius: 14px; overflow: hidden;
  background: #fff; box-shadow: 0 5px 20px rgba(15,23,42,.06);
}}
.anim-head {{
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
  padding: 11px 16px; background: linear-gradient(90deg, var(--accent-light), #fff);
  border-bottom: 1px solid #e2e8f0;
}}
.anim-title {{ font-size: 15.5px; font-weight: 800; color: var(--accent-dark); }}
.anim-tag {{
  font-size: 11.5px; color: var(--accent-dark); background: #fff;
  border: 1px solid #dbeafe; border-radius: 999px; padding: 2px 9px; white-space: nowrap;
}}
.anim-body {{ padding: 12px 14px 14px; }}
.anim-stage {{ background: #fbfdff; border: 1px solid #e6eef8; border-radius: 10px; padding: 6px; }}
.anim-stage canvas {{ display: block; width: 100%; height: auto; border-radius: 6px; }}
.anim-controls {{
  display: flex; flex-wrap: wrap; align-items: center; gap: 10px 16px;
  margin-top: 10px; font-size: 13px; color: #475569;
}}
.anim-controls button {{
  border: none; border-radius: 8px; background: var(--accent); color: #fff;
  padding: 6px 12px; font-size: 13px; cursor: pointer;
}}
.anim-controls button.ghost {{
  background: #fff; color: var(--accent-dark); border: 1px solid #cbd5e1;
}}
.anim-controls button:hover {{ filter: brightness(.96); }}
.anim-controls select, .anim-controls input[type="range"] {{ accent-color: var(--accent); }}
.anim-controls label {{ display: inline-flex; align-items: center; gap: 6px; }}
.anim-readout {{
  display: inline-block; font-family: Consolas, "SFMono-Regular", monospace;
  background: #f1f5f9; color: #0f172a; border-radius: 6px; padding: 2px 7px; font-size: 12.5px;
}}
.anim-note {{ margin-top: 8px; font-size: 12.5px; color: var(--muted); line-height: 1.7; }}
.anim-legend {{ display: flex; flex-wrap: wrap; gap: 6px 16px; margin-top: 8px; font-size: 12.5px; color: #475569; }}
.anim-legend i {{ display: inline-block; width: 10px; height: 10px; border-radius: 50%; margin-right: 5px; }}
.math-display {{
  margin: 14px 0; padding: 10px 14px; overflow-x: auto;
  background: #fbfdff; border: 1px solid #e6eef8; border-radius: 10px;
}}
hr {{ border: none; border-top: 1px dashed #cbd5e1; margin: 28px 0; }}
#backtop {{
  position: fixed; right: 22px; bottom: 22px; width: 44px; height: 44px;
  border: none; border-radius: 50%; background: var(--accent); color: #fff;
  font-size: 20px; cursor: pointer; display: none; box-shadow: 0 6px 18px rgba(15,23,42,.25); z-index: 50;
}}
#backtop:hover {{ background: var(--accent-dark); }}
footer {{ text-align: center; color: #94a3b8; font-size: 12.5px; margin-top: 22px; }}
@media (max-width: 980px) {{
  .layout {{ grid-template-columns: 1fr; }}
  .sidebar {{ position: static; height: auto; max-height: none; padding: 18px 20px; }}
  .side-title {{ font-size: 17px; }}
  #toc {{ max-height: 260px; overflow-y: auto; }}
  main {{ padding: 20px 14px 40px; }}
  .paper {{ padding: 24px 18px 30px; }}
  .hero {{ padding: 24px 22px; }}
  .hero h1 {{ font-size: 24px; }}
}}
@media print {{
  body {{ background: #fff; font-size: 11.5pt; }}
  .sidebar, #progress, #backtop, .side-actions, .hero {{ display: none !important; }}
  .layout {{ display: block; }}
  main {{ padding: 0; }}
  .paper {{ box-shadow: none; border: none; padding: 0; max-width: none; }}
  h2 {{ break-after: avoid; page-break-after: avoid; }}
  h3, h4 {{ break-after: avoid; page-break-after: avoid; }}
  table, tr, blockquote, .math-display {{ break-inside: avoid; page-break-inside: avoid; }}
  a {{ color: inherit; text-decoration: none; }}
}}

#modeToggle {{
  position: fixed; right: 22px; bottom: 78px; width: 44px; height: 44px;
  border: none; border-radius: 50%; background: var(--accent); color: #fff;
  font-size: 19px; cursor: pointer; box-shadow: 0 6px 18px rgba(15,23,42,.25); z-index: 50;
}}
#modeToggle:hover {{ background: var(--accent-dark); }}

/* ---------- dark mode (default) ---------- */
html.dark {{
  color-scheme: dark;
  --bg: #0b1120;
  --paper: #0f172a;
  --text: #e5e7eb;
  --muted: #94a3b8;
  --line: #243044;
  --code-bg: #172033;
}}
html.dark body {{ background: var(--bg); color: var(--text); }}
html.dark .paper {{
  background: var(--paper); border-color: var(--line);
  box-shadow: 0 10px 30px rgba(0,0,0,.35);
}}
html.dark .hero {{ box-shadow: 0 14px 34px rgba(0,0,0,.35); }}
html.dark h2 {{ color: var(--accent-light); }}
html.dark h3 {{ color: #e2e8f0; }}
html.dark h4 {{ color: #cbd5e1; }}
html.dark strong {{ color: #f8fafc; }}
html.dark a {{ color: var(--accent-light); }}
html.dark blockquote {{
  background: rgba(148,163,184,.09);
  border-left-color: var(--accent);
  color: #cbd5e1;
}}
html.dark code {{ background: var(--code-bg); color: #e2e8f0; }}
html.dark pre {{ background: #07101e; color: #e2e8f0; border: 1px solid var(--line); }}
html.dark th {{ background: rgba(148,163,184,.12); color: var(--accent-light); }}
html.dark tbody tr:nth-child(even) {{ background: rgba(255,255,255,.025); }}
html.dark tbody tr:hover {{ background: rgba(255,255,255,.06); }}
html.dark figure.figure img {{
  border-color: var(--line); background: var(--paper);
  filter: invert(.88) hue-rotate(180deg);
}}
html.dark .missing-figure {{ color: #fecaca; background: #3f1111; border-color: #7f1d1d; }}
html.dark .anim-card {{
  background: var(--paper); border-color: var(--line);
  box-shadow: 0 6px 22px rgba(0,0,0,.3);
}}
html.dark .anim-head {{
  background: linear-gradient(90deg, rgba(148,163,184,.12), transparent);
  border-bottom-color: var(--line);
}}
html.dark .anim-title {{ color: var(--accent-light); }}
html.dark .anim-tag {{
  background: var(--paper); border-color: var(--line); color: var(--accent-light);
}}
html.dark .anim-stage {{ background: #07101e; border-color: var(--line); }}
html.dark .anim-stage canvas {{ filter: invert(.88) hue-rotate(180deg); }}
html.dark .anim-controls {{ color: var(--muted); }}
html.dark .anim-controls button.ghost {{
  background: var(--paper); color: var(--accent-light); border-color: var(--line);
}}
html.dark .anim-readout {{ background: var(--code-bg); color: #e2e8f0; }}
html.dark .anim-note, html.dark .anim-legend {{ color: var(--muted); }}
html.dark .math-display {{ background: #07101e; border-color: var(--line); color: var(--text); }}
html.dark .math {{ color: var(--text); }}
html.dark hr {{ border-top-color: var(--line); }}
html.dark footer {{ color: #64748b; }}

@media print {{
  #modeToggle {{ display: none !important; }}
  .anim-card {{ display: none !important; }}
  html.dark {{
    --bg: #fff; --paper: #fff; --text: #111827; --muted: #555; --line: #ddd; --code-bg: #f1f5f9;
  }}
  html.dark body, html.dark .paper {{ background: #fff !important; color: #111827 !important; }}
  html.dark h2 {{ color: var(--accent-dark); }}
  html.dark h3, html.dark h4, html.dark strong {{ color: #111827; }}
  html.dark a {{ color: inherit; }}
  html.dark blockquote {{ background: #eef2f7; color: #1f2937; }}
  html.dark th {{ background: #eef2f7; color: var(--accent-dark); }}
  html.dark tbody tr:nth-child(even) {{ background: #f8fafc; }}
  html.dark tbody tr:hover {{ background: #f1f5fb; }}
  html.dark code {{ background: #f1f5f9; color: #111827; }}
  html.dark pre {{ background: #f8fafc; color: #111827; border-color: #ddd; }}
  html.dark .math-display {{ background: #fff; border-color: #ddd; color: #111827; }}
  html.dark figure.figure img {{ filter: none !important; background: #fff; border-color: #ddd; }}
}}
</style>
</head>
<body>
<div id="progress"></div>
<div class="layout">
  <aside class="sidebar">
    <div class="brand">{brand}</div>
    <div class="side-title">{side_title}</div>
    <div class="side-actions">
      <button type="button" onclick="window.print()">打印 / 导出 PDF</button>
      <a href="#top">回到顶部</a>
    </div>
    <div class="toc-title">本页目录</div>
    <nav id="toc"></nav>
    <div class="side-foot">
      由 Markdown 自动生成<br>
      {source_note}
    </div>
  </aside>
  <main id="top">
    <div class="page">
      <header class="hero">
        <div class="kicker">{kicker}</div>
        <h1>{title}</h1>
        <p>{subtitle}</p>
      </header>
      <article class="paper">
{content}
      </article>
      <footer>{footer}</footer>
    </div>
  </main>
</div>
<button id="backtop" type="button" aria-label="回到顶部">↑</button>
<button id="modeToggle" type="button" aria-label="切换深色/浅色模式">☀</button>

<script>
window.MathJax = {{
  tex: {{
    inlineMath: [['\\\\(', '\\\\)'], ['$', '$']],
    displayMath: [['\\\\[', '\\\\]']],
    processEscapes: true,
    tags: 'none'
  }},
  options: {{
    skipHtmlTags: ['script', 'noscript', 'style', 'textarea', 'pre', 'code'],
    ignoreHtmlClass: 'tex2jax_ignore',
    processHtmlClass: 'tex2jax_process'
  }},
  chtml: {{ scale: 1.02 }}
}};
</script>
<script id="mathjax-primary" src="https://cdn.bootcdn.net/ajax/libs/mathjax/3.2.2/es5/tex-mml-chtml.js"></script>
<script>
(function () {{
  var loaded = false;
  function fallback() {{
    if (loaded || document.getElementById('mathjax-fallback')) return;
    loaded = true;
    var s = document.createElement('script');
    s.id = 'mathjax-fallback';
    s.src = 'https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-mml-chtml.js';
    document.head.appendChild(s);
  }}
  var primary = document.getElementById('mathjax-primary');
  if (primary) primary.addEventListener('error', fallback);
  window.addEventListener('load', function () {{
    if (!window.MathJax || !window.MathJax.typesetPromise) fallback();
  }});
}})();

(function () {{
  var toc = document.getElementById('toc');
  var heads = Array.prototype.slice.call(document.querySelectorAll('main h2.toc-h2, main h3.toc-h3'));
  if (toc) {{
    var html = '<ul>';
    heads.forEach(function (h) {{
      var id = h.id;
      var text = h.textContent.replace('#', '').trim();
      var cls = h.tagName === 'H3' ? 'toc-h3' : 'toc-h2';
      html += '<li><a class="' + cls + '" href="#' + id + '">' + text.replace(/</g, '&lt;').replace(/>/g, '&gt;') + '</a></li>';
    }});
    html += '</ul>';
    toc.innerHTML = html;
    var links = Array.prototype.slice.call(toc.querySelectorAll('a'));
    function setActive(id) {{
      links.forEach(function (a) {{ a.classList.toggle('active', a.getAttribute('href') === '#' + id); }});
    }}
    if (heads.length) {{
      var observer = new IntersectionObserver(function (entries) {{
        entries.forEach(function (e) {{
          if (e.isIntersecting) setActive(e.target.id);
        }});
      }}, {{ rootMargin: '-10% 0px -75% 0px', threshold: 0 }});
      heads.forEach(function (h) {{ observer.observe(h); }});
      setActive(heads[0].id);
    }}
  }}

  var prog = document.getElementById('progress');
  var backtop = document.getElementById('backtop');
  function onScroll() {{
    var st = window.scrollY || document.documentElement.scrollTop;
    var max = document.documentElement.scrollHeight - window.innerHeight;
    if (prog) prog.style.width = (max > 0 ? (st / max * 100) : 0) + '%';
    if (backtop) backtop.style.display = st > 600 ? 'block' : 'none';
  }}
  window.addEventListener('scroll', onScroll, {{ passive: true }});
  onScroll();
  if (backtop) backtop.addEventListener('click', function () {{ window.scrollTo({{ top: 0, behavior: 'smooth' }}); }});
}})();

(function () {{
  var root = document.documentElement;
  var btn = document.getElementById('modeToggle');
  function sync() {{
    if (!btn) return;
    var dark = root.classList.contains('dark');
    btn.textContent = dark ? '☀' : '🌙';
    btn.title = dark ? '切换到浅色模式' : '切换到深色模式';
    btn.setAttribute('aria-label', btn.title);
  }}
  if (btn) {{
    btn.addEventListener('click', function () {{
      root.classList.toggle('dark');
      try {{ localStorage.setItem('review-color-scheme', root.classList.contains('dark') ? 'dark' : 'light'); }} catch (e) {{}}
      sync();
    }});
  }}
  sync();
}})();
</script>
</body>
</html>
"""
