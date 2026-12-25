# -*- coding: utf-8 -*-
"""Build standalone review HTML from Markdown.

Usage:
  python build_html.py <md-file-or-directory> [--theme auto]
      [--output <file-or-directory>] [--title ...] [--subtitle ...]
      [--brand ...] [--source-note ...] [--footer ...]

The Markdown subset is implemented by markdown_html_core.py:
headings, paragraphs, blockquotes, lists, pipe tables, fenced code,
display math ($$...$$), inline math ($...$), bold, code spans, links,
standalone images (![alt](relative/path)), and animation placeholders
(<!-- ANIM:key -->) resolved from <md-dir>/animations/<key>.html.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import markdown_html_core as core  # noqa: E402

THEMES = {
    "generic": {
        "accent": "#475569",
        "accent_dark": "#1e293b",
        "accent_light": "#f1f5f9",
        "brand": "COURSE REVIEW",
        "kicker": "期末复习资料",
        "subtitle": "知识点 · 题型 · 易错点 · 自测",
        "source_note": "资料范围：按课程资料整理",
        "footer": "本资料由 exam-review-builder Skill 整理 · 建议打印前在浏览器中检查一次排版",
    },
    "mechanics": {
        "accent": "#2563eb",
        "accent_dark": "#1e3a8a",
        "accent_light": "#eff6ff",
        "brand": "MECHANICS",
        "kicker": "期末复习资料",
        "subtitle": "质点运动学 · 动力学 · 非惯性系 · 守恒定律 · 质点系 · 刚体 · 振动",
        "source_note": "资料范围：力学课程资料",
        "footer": "本资料由 exam-review-builder Skill 整理 · 公式由 MathJax 在线渲染（需联网）",
    },
    "calculus": {
        "accent": "#059669",
        "accent_dark": "#064e3b",
        "accent_light": "#ecfdf5",
        "brand": "CALCULUS",
        "kicker": "期末复习资料",
        "subtitle": "极限与连续 · 导数与中值定理 · 积分与反常积分 · 定积分应用 · 空间解析几何",
        "source_note": "资料范围：微积分课程资料",
        "footer": "本资料由 exam-review-builder Skill 整理 · 公式由 MathJax 在线渲染（需联网）",
    },
    "linear-algebra": {
        "accent": "#7c3aed",
        "accent_dark": "#4c1d95",
        "accent_light": "#f5f3ff",
        "brand": "LINEAR ALGEBRA",
        "kicker": "期末复习资料",
        "subtitle": "行列式与矩阵 · 线性方程组 · 线性空间 · 特征值与相似 · 内积与正交 · 二次型与正定",
        "source_note": "资料范围：线性代数课程资料",
        "footer": "本资料由 exam-review-builder Skill 整理 · 公式由 MathJax 在线渲染（需联网）",
    },
    "python": {
        "accent": "#3776ab",
        "accent_dark": "#1e4e6f",
        "accent_light": "#eaf4fb",
        "brand": "PYTHON",
        "kicker": "期末复习资料",
        "subtitle": "基础语法 · 序列与容器 · 函数与算法 · 文件 I/O · 面向对象",
        "source_note": "资料范围：Python 课程练习与资料",
        "footer": "本资料由 exam-review-builder Skill 整理 · 代码示例建议亲手运行一遍",
    },
}

AUTO_HINTS = [
    ("mechanics", ("力学", "mechanics", "物理", "physics")),
    ("calculus", ("微积分", "calculus", "高等数学")),
    ("linear-algebra", ("线性代数", "linear algebra", "线代")),
    ("python", ("python", "py", "程序设计")),
]


def pick_theme(md_path: Path, requested: str) -> str:
    if requested != "auto":
        return requested
    name = md_path.name.lower()
    for theme, words in AUTO_HINTS:
        if any(w.lower() in name for w in words):
            return theme
    return "generic"


def build_one(md_path: Path, theme_name: str, output_path: Path | None = None,
              overrides: dict | None = None, title_override: str | None = None) -> Path:
    text = md_path.read_text(encoding="utf-8")
    lines = text.splitlines()
    title = md_path.stem
    if lines and lines[0].startswith("# "):
        title = lines[0][2:].strip()
        lines = lines[1:]
    while lines and not lines[0].strip():
        lines = lines[1:]
    if title_override:
        title = title_override

    base_dir = md_path.resolve().parent
    # markdown_html_core resolves figures and animations through these module globals.
    core.BASE = base_dir
    core.OUT = base_dir
    core.ANIMATIONS = base_dir / "animations"

    renderer = core.Renderer(lines)
    content = renderer.render()

    theme = dict(THEMES.get(theme_name, THEMES["generic"]))
    if overrides:
        theme.update({k: v for k, v in overrides.items() if v is not None})
    side_title = title.replace("《", "").replace("》", "").strip()
    side_title = side_title[:28]
    source_note = theme["source_note"].replace("—", "–")
    html_doc = core.TEMPLATE.format(
        title=core.esc(title),
        desc=core.esc(theme["subtitle"]),
        content=content,
        side_title=core.esc(side_title),
        brand=theme["brand"],
        kicker=theme["kicker"],
        subtitle=theme["subtitle"],
        source_note=source_note,
        footer=theme["footer"],
        accent=theme["accent"],
        accent_dark=theme["accent_dark"],
        accent_light=theme["accent_light"],
    )
    out = output_path or md_path.with_suffix(".html")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html_doc, encoding="utf-8")
    print(f"built {out} ({len(html_doc):,} chars)")
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="Markdown → standalone review HTML")
    parser.add_argument("input", help="one .md file or a directory containing .md files")
    parser.add_argument("--theme", default="auto",
                        choices=["auto", *THEMES.keys()],
                        help="theme; auto picks a subject theme from the filename")
    parser.add_argument("--output", help="output .html file (file input) or output directory (directory input)")
    parser.add_argument("--title", help="override page title")
    parser.add_argument("--subtitle", help="override hero subtitle / meta description")
    parser.add_argument("--brand", help="override sidebar brand line")
    parser.add_argument("--kicker", help="override hero kicker line")
    parser.add_argument("--source-note", help="override sidebar source note")
    parser.add_argument("--footer", help="override footer")
    args = parser.parse_args()

    src = Path(args.input).resolve()
    overrides = {
        "subtitle": args.subtitle,
        "brand": args.brand,
        "kicker": args.kicker,
        "source_note": args.source_note,
        "footer": args.footer,
    }
    if src.is_file():
        if src.suffix.lower() != ".md":
            parser.error("file input must be .md")
        out = Path(args.output).resolve() if args.output else None
        if out is not None and out.is_dir():
            out = out / (src.stem + ".html")
        build_one(src, pick_theme(src, args.theme), out, overrides, args.title)
        return 0
    if not src.is_dir():
        parser.error(f"input not found: {src}")
    out_dir = Path(args.output).resolve() if args.output else None
    md_files = sorted(p for p in src.glob("*.md") if p.is_file())
    if not md_files:
        print(f"no .md files in {src}")
        return 1
    for md in md_files:
        out = (out_dir / (md.stem + ".html")) if out_dir else None
        build_one(md, pick_theme(md, args.theme), out, overrides, args.title)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
