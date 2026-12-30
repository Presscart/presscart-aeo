#!/usr/bin/env python3
"""Import prompts from Peec.ai, Profound, Hall, Otterly, or generic CSV exports.

Produces:
  - <out-dir>/prompts.md           (markdown prompt table ready for local AEO audit)
  - <out-dir>/presscart-import.json (clean JSON payload ready for Presscart AI Visibility panel setup)
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from typing import Any

PROMPT_COLUMNS = ("prompt", "query", "question", "prompt_text", "text", "search_query", "keyword")
TOPIC_COLUMNS = ("topic", "category", "cluster", "tag", "tags", "group", "persona")


def pick_column(fieldnames: list[str], candidates: tuple[str, ...]) -> str | None:
    lower_map = {name.strip().lower(): name for name in fieldnames if name}
    for cand in candidates:
        if cand in lower_map:
            return lower_map[cand]
    for name in fieldnames:
        low = name.strip().lower()
        if any(cand in low for cand in candidates):
            return name
    return None


def classify_prompt(text: str, brand_names: list[str]) -> str:
    for name in brand_names:
        cleaned = name.strip()
        if cleaned and re.search(r"(?<![A-Za-z0-9-])" + re.escape(cleaned) + r"(?![A-Za-z0-9-])", text, re.I):
            return "branded"
    return "unbranded"


def import_csv(csv_path: str, *, brand_names: list[str] | None = None, max_prompts: int = 50) -> list[dict[str, str]]:
    brand_names = brand_names or []
    rows: list[dict[str, str]] = []
    seen: set[str] = set()

    with open(csv_path, encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames:
            raise ValueError("CSV file has no header row.")
        prompt_col = pick_column(list(reader.fieldnames), PROMPT_COLUMNS)
        if not prompt_col:
            raise ValueError(
                f"Could not find a prompt column in {reader.fieldnames}. Expected one of: {', '.join(PROMPT_COLUMNS)}"
            )
        topic_col = pick_column(list(reader.fieldnames), TOPIC_COLUMNS)

        for raw_row in reader:
            text = " ".join((raw_row.get(prompt_col) or "").split())
            if len(text) < 4 or len(text) > 280:
                continue
            key = text.casefold()
            if key in seen:
                continue
            seen.add(key)
            topic = " ".join((raw_row.get(topic_col) or "").split()) if topic_col else ""
            rows.append(
                {
                    "prompt": text,
                    "prompt_text": text,
                    "prompt_type": classify_prompt(text, brand_names),
                    "topic": (topic or "General")[:80],
                }
            )
            if len(rows) >= max_prompts:
                break

    return rows


def render_prompts_markdown(prompts: list[dict[str, str]]) -> str:
    lines = ["| ID | Prompt | Type | Topic |", "| --- | --- | --- | --- |"]
    p_idx = 0
    b_idx = 0
    for item in prompts:
        if item["prompt_type"] == "branded":
            b_idx += 1
            pid = f"b{b_idx:02d}"
        else:
            p_idx += 1
            pid = f"p{p_idx:02d}"
        safe_text = item["prompt_text"].replace("|", "\\|")
        safe_topic = item["topic"].replace("|", "\\|")
        lines.append(f"| {pid} | {safe_text} | {item['prompt_type']} | {safe_topic} |")
    return "\n".join(lines) + "\n"


def build_import_payload(prompts: list[dict[str, str]], brand_meta: dict[str, Any] | None = None) -> dict[str, Any]:
    meta = brand_meta or {}
    starter_panel_5 = [{"prompt": item["prompt"]} for item in prompts if item["prompt_type"] == "unbranded"][:5]
    return {
        "brand_name": meta.get("brand"),
        "domain": meta.get("domain"),
        "competitors": list((meta.get("competitors") or {}).keys()),
        "starter_panel_5": starter_panel_5,
        "prompts": prompts,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Import Peec, Profound, Hall, Otterly, or generic CSV prompts.")
    ap.add_argument("csv_path", help="Path to exported CSV file")
    ap.add_argument("--brand-json", help="Optional path to aeo/brand.json for branded prompt classification")
    ap.add_argument("--out-dir", default="aeo", help="Output directory (default: aeo)")
    ap.add_argument("--max-prompts", type=int, default=50, help="Maximum prompts to import (default: 50)")
    args = ap.parse_args()

    brand_names: list[str] = []
    brand_meta: dict[str, Any] = {}
    if args.brand_json and os.path.exists(args.brand_json):
        with open(args.brand_json, encoding="utf-8") as fh:
            brand_meta = json.load(fh)
        if brand_meta.get("brand"):
            brand_names.append(str(brand_meta["brand"]))
        brand_names.extend(str(a) for a in (brand_meta.get("aliases") or []) if a)

    prompts = import_csv(args.csv_path, brand_names=brand_names, max_prompts=args.max_prompts)
    os.makedirs(args.out_dir, exist_ok=True)

    md_path = os.path.join(args.out_dir, "prompts.md")
    with open(md_path, "w", encoding="utf-8") as fh:
        fh.write(render_prompts_markdown(prompts))

    json_path = os.path.join(args.out_dir, "presscart-import.json")
    payload = build_import_payload(prompts, brand_meta)
    with open(json_path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)
        fh.write("\n")

    print(f"Imported {len(prompts)} prompts -> {md_path} and {json_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
