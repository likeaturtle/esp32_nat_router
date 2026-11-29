#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build the ESP32 NAT Router product manual (docx).

Two-pass build:
  pass 1: python3 build_manual.py                 -> build/manual_pass1.docx
  convert pass 1 to PDF (DSH office_convert tool)
  python3 pdf_outline.py pass1.pdf > build/pages.json
  pass 2: python3 build_manual.py --pages build/pages.json
          -> ESP32_NAT_Router_产品说明书.docx  (final, cached TOC page numbers)
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import docx_kit  # noqa: E402
from docx_kit import Manual  # noqa: E402

CHAPTER_MODULES = [
    "content_ch1",
    "content_ch2",
    "content_ch3",
    "content_ch4",
    "content_ch5",
    "content_ch6",
    "content_ch7",
    "content_appendix",
]

OUT_NAME = "MetaMate_Router_产品说明书_V1.0.docx"


def normalise(title: str) -> str:
    return " ".join(title.split())


def build(pages: dict | None = None, out: str | None = None) -> Path:
    import content_front
    import importlib

    m = Manual(toc_pages=pages)
    content_front.cover(m)
    m.start_body_section(header_title="MetaMate Router 产品说明书",
                         header_right="2026.11（V1.0）")
    content_front.front_matter(m)
    marker = m.toc_block()

    for name in CHAPTER_MODULES:
        try:
            mod = importlib.import_module(name)
        except ModuleNotFoundError:
            print(f"  (skip missing module {name})", file=sys.stderr)
            continue
        mod.build(m)

    m.build_toc(marker)

    out_path = Path(out) if out else HERE / "build" / "manual.docx"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    m.save(str(out_path))
    print(f"wrote {out_path}  ({len(m.outline)} headings)")
    return out_path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages", default=None,
                    help="JSON list from pdf_outline.py with resolved pages")
    ap.add_argument("--out", default=None)
    ap.add_argument("--pass1", action="store_true",
                    help="write build/manual_pass1.docx (placeholder TOC pages)")
    args = ap.parse_args()

    pages = None
    if args.pages:
        raw = json.loads(Path(args.pages).read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            pages = raw
        else:
            # list of {"title":..,"page":..} from pdf_outline.py
            pages = {}
            for item in raw:
                if item.get("page"):
                    pages[normalise(item["title"])] = item["page"] - 1
            # also keep normalised lookup for titles built with two spaces
            pages = {normalise(k): v for k, v in pages.items()}
        # normalise keys in Manual lookups
        docx_kit.TOC_LOOKUP = pages

    out = args.out or (str(HERE / "build" / "manual_pass1.docx")
                       if args.pass1 or not args.pages
                       else str(HERE / OUT_NAME))
    build(pages=pages, out=out)


if __name__ == "__main__":
    main()
