# -*- coding: utf-8 -*-
"""Extract text from a course-material directory for review authoring.

Supported: .pdf, .docx, .pptx, .txt, .md, .csv (text files are copied as-is).
Outputs one .txt per source (with page/slide markers) plus manifest.json with
quality flags. Flagged files (LOW_TEXT / SUSPECT_ENCODING) should be rendered
with document_render / OCR and read visually before writing review content.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass


def clean_text(text: str) -> str:
    text = (text or "").replace("\x00", "")
    return "".join(ch if (ch in "\n\t" or ord(ch) >= 32) else " " for ch in text)


def quality_flags(pages: list[str], kind: str, source_name: str = "") -> list[str]:
    flags: list[str] = []
    total = sum(len(p.strip()) for p in pages)
    if total < 100:
        flags.append("LOW_TEXT")
    if kind == "pdf":
        short = [i + 1 for i, p in enumerate(pages) if len(p.strip()) < 40]
        if pages and len(short) >= max(2, len(pages) // 2):
            flags.append("LOW_TEXT_OR_SCANNED")
        if total and total / max(1, len(pages)) < 80:
            flags.append("LOW_TEXT")
    if any("\ufffd" in p for p in pages):
        flags.append("SUSPECT_ENCODING")
    # A Chinese-named source whose text has no CJK characters is very likely
    # the common PDF font-encoding failure (mojibake), not an English document.
    if (re.search(r"[\u4e00-\u9fff]", source_name)
            and total > 200
            and sum(1 for p in pages for ch in p if "\u4e00" <= ch <= "\u9fff") / total < 0.01):
        flags.append("POSSIBLE_MOJIBAKE")
    if pages and total:
        # Text made mostly of replacement/control-like characters is not useful.
        bad = sum(1 for p in pages for ch in p if ch == "\ufffd" or (ord(ch) < 32 and ch not in "\n\t\r"))
        if bad > max(10, total // 50):
            flags.append("SUSPECT_ENCODING")
    return sorted(set(flags))


def extract_pdf(path: Path) -> tuple[list[str], dict]:
    from pypdf import PdfReader
    reader = PdfReader(str(path))
    pages = []
    for page in reader.pages:
        try:
            pages.append(clean_text(page.extract_text() or ""))
        except Exception as exc:  # keep going; the page is flagged as empty
            pages.append("")
    return pages, {"pages": len(pages)}


def extract_docx(path: Path) -> tuple[list[str], dict]:
    from docx import Document
    doc = Document(str(path))
    parts: list[str] = []
    for p in doc.paragraphs:
        if p.text.strip():
            parts.append(p.text)
    for table in doc.tables:
        for row in table.rows:
            cells = [c.text.replace("\n", " ").strip() for c in row.cells]
            if any(cells):
                parts.append("\t".join(cells))
    return ["\n".join(parts)], {"paragraphs": len(doc.paragraphs), "tables": len(doc.tables)}


def extract_pptx(path: Path) -> tuple[list[str], dict]:
    from pptx import Presentation
    prs = Presentation(str(path))
    slides: list[str] = []
    for idx, slide in enumerate(prs.slides, 1):
        texts = []
        for shape in slide.shapes:
            if getattr(shape, "has_text_frame", False):
                t = shape.text_frame.text.strip()
                if t:
                    texts.append(t)
        notes = ""
        if getattr(slide, "has_notes_slide", False):
            notes = slide.notes_slide.notes_text_frame.text.strip()
        body = "\n".join(texts)
        if notes:
            body += "\n[NOTES]\n" + notes
        slides.append(f"===== SLIDE {idx} =====\n{body}")
    return slides, {"slides": len(prs.slides)}


def extract_text_file(path: Path) -> tuple[list[str], dict]:
    text = path.read_text(encoding="utf-8", errors="replace")
    return [clean_text(text)], {}


def extract_one(path: Path) -> tuple[list[str], dict, str]:
    ext = path.suffix.lower()
    if ext == ".pdf":
        pages, meta = extract_pdf(path)
        kind = "pdf"
    elif ext == ".docx":
        pages, meta = extract_docx(path)
        kind = "docx"
    elif ext == ".pptx":
        pages, meta = extract_pptx(path)
        kind = "pptx"
    else:
        pages, meta = extract_text_file(path)
        kind = "text"
    return pages, meta, kind


def main() -> int:
    ap = argparse.ArgumentParser(description="Extract course materials for review authoring")
    ap.add_argument("root", help="source directory")
    ap.add_argument("-o", "--output", help="output directory (default: <root>/_extract)")
    ap.add_argument("--extensions", default=".pdf,.docx,.pptx,.txt,.md,.csv",
                    help="comma-separated extensions to include")
    ap.add_argument("--max-files", type=int, default=500)
    args = ap.parse_args()

    root = Path(args.root).resolve()
    if not root.is_dir():
        ap.error(f"root not found: {root}")
    out_dir = Path(args.output).resolve() if args.output else root / "_extract"
    out_dir.mkdir(parents=True, exist_ok=True)
    exts = {e.strip().lower() if e.strip().startswith(".") else "." + e.strip().lower()
            for e in args.extensions.split(",") if e.strip()}

    files = sorted(p for p in root.rglob("*") if p.is_file() and p.suffix.lower() in exts)
    if len(files) > args.max_files:
        print(f"warning: {len(files)} files found; only first {args.max_files} processed")
        files = files[:args.max_files]
    manifest = []
    print(f"{'file':<60} {'kind':<5} {'units':>5} {'chars':>8}  flags")
    for path in files:
        rel = path.relative_to(root)
        name = str(rel).replace(os.sep, "__")
        try:
            pages, meta, kind = extract_one(path)
            flags = quality_flags(pages, kind, str(rel))
            text = "\n".join(
                p if kind != "pdf" else f"\n===== PAGE {i + 1} =====\n{p}"
                for i, p in enumerate(pages)
            )
            (out_dir / (name + ".txt")).write_text(text, encoding="utf-8")
            units = meta.get("pages", meta.get("slides", meta.get("paragraphs", "")))
            chars = sum(len(p.strip()) for p in pages)
            manifest.append({
                "source": str(rel),
                "output": name + ".txt",
                "kind": kind,
                "units": units,
                "chars": chars,
                "flags": flags,
                "meta": meta,
            })
            print(f"{str(rel):<60} {kind:<5} {str(units):>5} {chars:>8}  {', '.join(flags)}")
        except Exception as exc:
            manifest.append({"source": str(rel), "kind": path.suffix.lower(), "error": str(exc)})
            print(f"{str(rel):<60} ERROR: {exc}")

    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nwrote {len(manifest)} entries to {out_dir / 'manifest.json'}")
    flagged = [m for m in manifest if m.get("flags")]
    if flagged:
        print("flagged files requiring visual/OCR review:")
        for m in flagged:
            print(f"  {m['source']} -> {', '.join(m['flags'])}")
    return 0 if any("error" not in m for m in manifest) else 1


if __name__ == "__main__":
    raise SystemExit(main())
