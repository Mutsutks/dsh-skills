# -*- coding: utf-8 -*-
"""Pre-delivery audit for review Markdown/HTML.

Checks Markdown structure (code fences, tables, images, animation fragments,
display math, placeholders) and pairs of HTML (duplicate ids, table column
counts, missing figures, local index links). Exit code 1 on errors.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

IMAGE_RE = re.compile(r"!\[[^\]]*\]\(([^)]+)\)")
ANIM_RE = re.compile(r"<!--\s*ANIM:([A-Za-z0-9_-]+)\s*-->")
CODE_FENCE_RE = re.compile(r"^\s*```")


def strip_fences(text: str) -> str:
    out, in_fence = [], False
    for line in text.splitlines():
        if CODE_FENCE_RE.match(line):
            in_fence = not in_fence
            continue
        if not in_fence:
            out.append(line)
    return "\n".join(out)


def audit_md(md: Path) -> tuple[list[str], list[str]]:
    errors, warns = [], []
    text = md.read_text(encoding="utf-8")
    lines = text.splitlines()
    fences = sum(1 for l in lines if CODE_FENCE_RE.match(l))
    if fences % 2:
        errors.append("code fences unbalanced")
    body = strip_fences(text)
    if body.count("$$") % 2:
        errors.append("display math $$ pairs unbalanced")
    h1 = sum(1 for l in body.splitlines() if l.startswith("# "))
    if h1 != 1:
        warns.append(f"expected exactly one H1, found {h1}")
    # table column consistency (outside code fences)
    in_table = False
    expected = None
    for no, line in enumerate(body.splitlines(), 1):
        if line.strip().startswith("|"):
            n = line.count("|")
            if not in_table:
                in_table, expected = True, n
            elif n != expected:
                errors.append(f"table pipe mismatch near line {no}: expected {expected}, got {n}")
        else:
            in_table, expected = False, None
    for ref in IMAGE_RE.findall(body):
        if re.match(r"^[a-z]+://", ref):
            continue
        target = (md.parent / ref).resolve()
        if not target.exists():
            errors.append(f"missing image: {ref}")
        else:
            if target.stat().st_size < 100:
                warns.append(f"very small image: {ref}")
    for key in ANIM_RE.findall(body):
        frag = md.parent / "animations" / f"{key}.html"
        if not frag.exists():
            errors.append(f"missing animation fragment: {key}")
    for word in ("TODO", "TBD", "FIXME", "待补", "占位"):
        if word in body:
            warns.append(f"placeholder text found: {word}")
    return errors, warns


def audit_html(html_path: Path) -> tuple[list[str], list[str]]:
    errors, warns = [], []
    text = html_path.read_text(encoding="utf-8")
    try:
        from lxml import html as lhtml
        doc = lhtml.parse(str(html_path)).getroot()
    except Exception:
        if 'class="missing-figure"' in text:
            errors.append("missing figure placeholder present")
        if len(re.findall(r'id="([^"]+)"', text)) != len(set(re.findall(r'id="([^"]+)"', text))):
            errors.append("duplicate ids")
        return errors, warns
    ids = doc.xpath("//@id")
    dup = sorted({i for i in ids if ids.count(i) > 1})
    if dup:
        errors.append("duplicate ids: " + ", ".join(dup[:10]))
    if doc.xpath('//p[contains(@class,"missing-figure")]'):
        errors.append("missing figure/animation placeholder present")
    for tno, table in enumerate(doc.xpath("//table"), 1):
        ncols = len(table.xpath("./thead/tr/th"))
        if ncols == 0:
            continue
        for tr in table.xpath("./tbody/tr"):
            if len(tr.xpath("./td")) != ncols:
                errors.append(f"HTML table {tno}: row column count != {ncols}")
                break
    # Local links in an index page should resolve.
    if html_path.name.lower() == "index.html":
        for href in doc.xpath("//a/@href"):
            if href.startswith(("#", "http://", "https://", "mailto:", "javascript:")):
                continue
            target = (html_path.parent / href.split("#", 1)[0]).resolve()
            if not target.exists():
                errors.append(f"index link missing: {href}")
    if "mathjax" in text.lower() and "src=" in text and "$" not in text:
        warns.append("MathJax page without math delimiters (harmless but heavy)")
    return errors, warns


def main() -> int:
    ap = argparse.ArgumentParser(description="Audit review Markdown/HTML files")
    ap.add_argument("paths", nargs="+", help=".md/.html files or directories")
    args = ap.parse_args()
    targets: list[Path] = []
    for raw in args.paths:
        p = Path(raw).resolve()
        if p.is_dir():
            targets += sorted(p.glob("*.md")) + sorted(p.glob("*.html"))
        elif p.is_file():
            targets.append(p)
        else:
            print(f"not found: {p}")
            return 1
    failed = False
    for path in targets:
        if path.suffix.lower() == ".md":
            errors, warns = audit_md(path)
        elif path.suffix.lower() == ".html":
            errors, warns = audit_html(path)
        else:
            continue
        status = "FAIL" if errors else "PASS"
        print(f"[{status}] {path}")
        for e in errors:
            print(f"  ERROR: {e}")
        for w in warns:
            print(f"  warn: {w}")
        failed = failed or bool(errors)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
