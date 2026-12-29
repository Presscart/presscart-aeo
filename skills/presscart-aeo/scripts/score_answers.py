#!/usr/bin/env python3
"""Deterministic AEO / GEO answer scorer (stdlib-only Python 3).

Reads:
  - <folder>/brand.json
  - <folder>/answers/<engine>/<prompt_id>.md

Separates:
  - Unbranded discovery prompts (p*) vs. branded accuracy prompts (b*)
  - AI Assistants (chatgpt, claude, perplexity, gemini, copilot) vs. Google AI (google_ai_mode, google_ai_overview)

Computes:
  - Mention rate, recommendation rate, own-domain citation rate
  - Competitor share of voice (with `not_confused_with` disambiguation)
  - Ranked third-party cited gap domains (sources AI cites when your brand is absent)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter, defaultdict
from typing import Any
from urllib.parse import urlparse

GOOGLE_AI_ENGINES = {"google", "google_ai_mode", "google_ai_overview", "ai_mode", "ai_overviews"}
URL_RE = re.compile(r"https?://[^\s)\]>\"'`]+", re.I)
RECOMMEND_RE = re.compile(
    r"(?i)\b(best overall|top pick|we recommend|i recommend|our top recommendation|#1|number one|standout choice)\b"
)


def bare_domain(raw: str) -> str:
    cleaned = (raw or "").strip().lower()
    if "://" in cleaned:
        host = urlparse(cleaned).netloc
    else:
        host = cleaned.split("/")[0]
    return host.split(":")[0].removeprefix("www.")


def extract_urls(text: str) -> list[str]:
    urls = []
    for match in URL_RE.findall(text):
        cleaned = match.rstrip(".,;:!?\"'")
        if cleaned:
            urls.append(cleaned)
    return urls


def sentence_split(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]


def build_name_regex(names: list[str]) -> re.Pattern[str] | None:
    filtered = [n.strip() for n in names if n and n.strip()]
    if not filtered:
        return None
    escaped = sorted((re.escape(n) for n in set(filtered)), key=len, reverse=True)
    return re.compile(r"(?<![A-Za-z0-9-])(?:" + "|".join(escaped) + r")(?![A-Za-z0-9-])", re.I)


def matches_not_confused(sentence: str, exclusions: list[dict[str, Any]]) -> bool:
    s_lower = sentence.lower()
    for item in exclusions:
        domain = bare_domain(item.get("domain", ""))
        if domain and domain in s_lower:
            return True
        terms = [t.lower() for t in (item.get("terms") or []) if t]
        if terms and any(term in s_lower for term in terms):
            return True
    return False


def detect_brand(
    text: str,
    *,
    names: list[str],
    domain: str,
    exclusions: list[dict[str, Any]] | None = None,
) -> dict[str, bool]:
    exclusions = exclusions or []
    name_re = build_name_regex(names)
    urls = extract_urls(text)
    cited = bool(domain and any(bare_domain(u) == domain or bare_domain(u).endswith(f".{domain}") for u in urls))

    mentioned = False
    recommended = False
    first_ranked_re = re.compile(r"^\s*(?:1\.|1\)|-\s*\*\*|#1\b)")

    for sentence in sentence_split(text):
        if name_re and name_re.search(sentence):
            if matches_not_confused(sentence, exclusions):
                continue
            mentioned = True
            if RECOMMEND_RE.search(sentence) or first_ranked_re.search(sentence):
                recommended = True

    if cited and not mentioned:
        mentioned = True

    return {"mentioned": mentioned, "cited": cited, "recommended": recommended}


def surface_group(engine: str) -> str:
    return "google_ai" if engine.lower() in GOOGLE_AI_ENGINES else "assistants"


def score_folder(folder: str) -> dict[str, Any]:
    brand_path = os.path.join(folder, "brand.json")
    with open(brand_path, encoding="utf-8") as fh:
        brand = json.load(fh)

    brand_name = brand["brand"]
    brand_domain = bare_domain(brand.get("domain", ""))
    brand_names = [brand_name] + list(brand.get("aliases") or [])
    exclusions = list(brand.get("not_confused_with") or [])

    competitors: dict[str, dict[str, Any]] = {}
    for comp_name, raw_val in (brand.get("competitors") or {}).items():
        val = raw_val if isinstance(raw_val, dict) else {"domain": str(raw_val)}
        competitors[comp_name] = {
            "domain": bare_domain(val.get("domain", "")),
            "names": [comp_name] + list(val.get("aliases") or []),
        }

    answers_root = os.path.join(folder, "answers")
    records: list[dict[str, Any]] = []
    if os.path.isdir(answers_root):
        for engine in sorted(os.listdir(answers_root)):
            eng_dir = os.path.join(answers_root, engine)
            if not os.path.isdir(eng_dir):
                continue
            for fname in sorted(os.listdir(eng_dir)):
                if not fname.endswith(".md"):
                    continue
                prompt_id = fname[:-3]
                is_branded = prompt_id.lower().startswith("b")
                with open(os.path.join(eng_dir, fname), encoding="utf-8") as fh:
                    text = fh.read()
                brand_hit = detect_brand(text, names=brand_names, domain=brand_domain, exclusions=exclusions)
                comp_hits = {
                    cname: detect_brand(text, names=cinfo["names"], domain=cinfo["domain"])
                    for cname, cinfo in competitors.items()
                }
                urls = extract_urls(text)
                cited_domains = sorted({bare_domain(u) for u in urls if bare_domain(u)})
                records.append(
                    {
                        "engine": engine,
                        "surface": surface_group(engine),
                        "prompt_id": prompt_id,
                        "is_branded": is_branded,
                        "brand": brand_hit,
                        "competitors": comp_hits,
                        "cited_domains": cited_domains,
                        "urls": urls,
                    }
                )

    unbranded = [r for r in records if not r["is_branded"]]
    branded = [r for r in records if r["is_branded"]]

    def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
        total = len(rows)
        mentions = sum(1 for r in rows if r["brand"]["mentioned"])
        citations = sum(1 for r in rows if r["brand"]["cited"])
        recs = sum(1 for r in rows if r["brand"]["recommended"])
        return {
            "answers": total,
            "mentions": mentions,
            "mention_rate_pct": round((mentions / total) * 100, 1) if total else 0.0,
            "own_citations": citations,
            "own_citation_rate_pct": round((citations / total) * 100, 1) if total else 0.0,
            "recommendations": recs,
            "recommendation_rate_pct": round((recs / total) * 100, 1) if total else 0.0,
        }

    by_surface = {
        "assistants": summarize([r for r in unbranded if r["surface"] == "assistants"]),
        "google_ai": summarize([r for r in unbranded if r["surface"] == "google_ai"]),
    }

    by_engine: dict[str, Any] = {}
    engines_seen = sorted({r["engine"] for r in unbranded})
    for engine in engines_seen:
        by_engine[engine] = summarize([r for r in unbranded if r["engine"] == engine])

    comp_summary: dict[str, Any] = {}
    for cname in competitors:
        c_mentions = sum(1 for r in unbranded if r["competitors"][cname]["mentioned"])
        c_recs = sum(1 for r in unbranded if r["competitors"][cname]["recommended"])
        comp_summary[cname] = {
            "mentions": c_mentions,
            "mention_rate_pct": round((c_mentions / len(unbranded)) * 100, 1) if unbranded else 0.0,
            "recommendations": c_recs,
        }

    comp_domains = {c["domain"] for c in competitors.values() if c["domain"]}
    gap_domain_counts: Counter[str] = Counter()
    gap_domain_prompts: dict[str, set[str]] = defaultdict(set)
    gap_domain_engines: dict[str, set[str]] = defaultdict(set)

    for row in unbranded:
        if row["brand"]["mentioned"]:
            continue
        for dom in row["cited_domains"]:
            if not dom or dom == brand_domain or dom in comp_domains:
                continue
            gap_domain_counts[dom] += 1
            gap_domain_prompts[dom].add(row["prompt_id"])
            gap_domain_engines[dom].add(row["engine"])

    citation_gaps = [
        {
            "domain": dom,
            "citation_count": count,
            "prompt_count": len(gap_domain_prompts[dom]),
            "engines": sorted(gap_domain_engines[dom]),
        }
        for dom, count in gap_domain_counts.most_common(30)
    ]

    return {
        "brand": brand_name,
        "domain": brand_domain,
        "unbranded_summary": {
            "assistants": by_surface["assistants"],
            "google_ai": by_surface["google_ai"],
            "by_engine": by_engine,
        },
        "branded_summary": summarize(branded),
        "competitors": comp_summary,
        "top_third_party_citation_gaps": citation_gaps,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Score AEO answers and rank third-party citation gaps.")
    ap.add_argument("folder", help="Path to the aeo/ audit directory")
    ap.add_argument("--out", help="Optional JSON output path")
    args = ap.parse_args()

    result = score_folder(args.folder)
    encoded = json.dumps(result, indent=2)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(encoded + "\n")
    else:
        print(encoded)
    return 0


if __name__ == "__main__":
    sys.exit(main())
