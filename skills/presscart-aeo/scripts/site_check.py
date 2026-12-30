#!/usr/bin/env python3
"""Stdlib-only technical AEO & AI crawler readiness checker.

Checks:
  1. robots.txt rules for major AI search & training crawlers
  2. Live homepage fetch with AI bot User-Agents (catches CDN/WAF 403/429 blocks)
  3. /llms.txt presence and basic markdown spec checks
  4. Homepage HTML signals: text length (JS-shell risk), title, canonical, noindex, JSON-LD types
  5. /sitemap.xml presence and URL count

Zero third-party dependencies. Runs on Python 3.9+.
"""

from __future__ import annotations

import argparse
import json
import re
import socket
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from typing import Any

AI_BOTS = [
    ("GPTBot", "OpenAI training/search crawler"),
    ("OAI-SearchBot", "ChatGPT Search crawler"),
    ("ChatGPT-User", "ChatGPT live browsing agent"),
    ("ClaudeBot", "Anthropic crawler"),
    ("Claude-SearchBot", "Claude Search crawler"),
    ("PerplexityBot", "Perplexity crawler"),
    ("Google-Extended", "Google AI training opt-out token (does not control Google Search / AI Mode)"),
    ("Applebot-Extended", "Apple Intelligence crawler"),
    ("CCBot", "Common Crawl"),
]

PROBE_BOTS = ["OAI-SearchBot", "ClaudeBot", "PerplexityBot", "GPTBot"]
BROWSER_UA = "Mozilla/5.0 (compatible; PresscartAEO/1.0; +https://github.com/Presscart/presscart-aeo)"


def normalize_domain(raw: str) -> str:
    cleaned = (raw or "").strip().lower()
    cleaned = re.sub(r"^[a-z][a-z0-9+.-]*://", "", cleaned)
    cleaned = cleaned.split("/")[0].split("?")[0].split("#")[0]
    cleaned = cleaned.split(":")[0].removeprefix("www.")
    if not cleaned or "." not in cleaned or " " in cleaned:
        raise ValueError(f"Invalid public domain: {raw!r}")
    return cleaned


def fetch_url(url: str, *, user_agent: str = BROWSER_UA, timeout: float = 12.0, max_bytes: int = 400_000) -> dict[str, Any]:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": user_agent,
            "Accept": "text/html,text/plain,application/xml;q=0.9,*/*;q=0.8",
        },
    )
    ctx = ssl.create_default_context()
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            raw = resp.read(max_bytes)
            charset = resp.headers.get_content_charset() or "utf-8"
            text = raw.decode(charset, errors="replace")
            return {
                "ok": True,
                "status": resp.status,
                "final_url": resp.geturl(),
                "content_type": resp.headers.get("Content-Type", ""),
                "text": text,
                "error": None,
            }
    except urllib.error.HTTPError as exc:
        return {
            "ok": False,
            "status": exc.code,
            "final_url": getattr(exc, "url", url),
            "content_type": exc.headers.get("Content-Type", "") if exc.headers else "",
            "text": "",
            "error": f"HTTP {exc.code}",
        }
    except (urllib.error.URLError, socket.timeout, TimeoutError, ssl.SSLError, OSError) as exc:
        return {
            "ok": False,
            "status": None,
            "final_url": url,
            "content_type": "",
            "text": "",
            "error": str(exc),
        }


def parse_robots_rules(robots_text: str) -> dict[str, list[tuple[str, str]]]:
    """Parse User-agent groups into lowercase agent -> list of (directive, path)."""
    groups: dict[str, list[tuple[str, str]]] = {}
    current_agents: list[str] = []
    seen_rule = False

    for raw_line in robots_text.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        key, value = (part.strip() for part in line.split(":", 1))
        key_l = key.lower()
        if key_l == "user-agent":
            if seen_rule:
                current_agents = []
                seen_rule = False
            agent = value.lower()
            if agent:
                current_agents.append(agent)
                groups.setdefault(agent, [])
        elif key_l in ("allow", "disallow") and current_agents:
            seen_rule = True
            for agent in current_agents:
                groups.setdefault(agent, []).append((key_l, value))
    return groups


def evaluate_robots_for_bot(groups: dict[str, list[tuple[str, str]]], bot_name: str, path: str = "/") -> dict[str, Any]:
    bot_l = bot_name.lower()
    matched_group = bot_l if bot_l in groups else ("*" if "*" in groups else None)
    if matched_group is None:
        return {"allowed": True, "matched_group": None, "matched_rule": None}

    best_len = -1
    best_directive: str | None = None
    best_pattern: str | None = None

    for directive, pattern in groups[matched_group]:
        if not pattern:
            # Empty Disallow means allow all.
            continue
        regex_str = "^" + re.escape(pattern).replace(r"\*", ".*").replace(r"\$", "$")
        if re.match(regex_str, path):
            length = len(pattern)
            if length > best_len or (length == best_len and directive == "allow"):
                best_len = length
                best_directive = directive
                best_pattern = pattern

    if best_directive is None:
        return {"allowed": True, "matched_group": matched_group, "matched_rule": None}
    return {
        "allowed": best_directive == "allow",
        "matched_group": matched_group,
        "matched_rule": f"{best_directive}: {best_pattern}",
    }


class HomepageSignalParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.in_title = False
        self.in_script = False
        self.in_style = False
        self.in_jsonld = False
        self.title_parts: list[str] = []
        self.text_parts: list[str] = []
        self.jsonld_blobs: list[str] = []
        self._current_jsonld: list[str] = []
        self.canonical: str | None = None
        self.meta_robots: list[str] = []
        self.h1_count = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        if t == "title":
            self.in_title = True
        elif t == "h1":
            self.h1_count += 1
        elif t == "style":
            self.in_style = True
        elif t == "script":
            self.in_script = True
            if "ld+json" in attr_map.get("type", "").lower():
                self.in_jsonld = True
                self._current_jsonld = []
        elif t == "link" and "canonical" in attr_map.get("rel", "").lower().split():
            if attr_map.get("href"):
                self.canonical = attr_map["href"].strip()
        elif t == "meta" and attr_map.get("name", "").lower() in ("robots", "googlebot"):
            if attr_map.get("content"):
                self.meta_robots.append(attr_map["content"].strip().lower())

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "title":
            self.in_title = False
        elif t == "style":
            self.in_style = False
        elif t == "script":
            if self.in_jsonld:
                self.jsonld_blobs.append("".join(self._current_jsonld))
                self.in_jsonld = False
                self._current_jsonld = []
            self.in_script = False

    def handle_data(self, data: str) -> None:
        if self.in_title:
            self.title_parts.append(data)
        if self.in_jsonld:
            self._current_jsonld.append(data)
        elif not self.in_script and not self.in_style:
            stripped = data.strip()
            if stripped:
                self.text_parts.append(stripped)


def extract_jsonld_types(blobs: list[str]) -> list[str]:
    types: list[str] = []

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            raw_type = node.get("@type")
            if isinstance(raw_type, str):
                types.append(raw_type)
            elif isinstance(raw_type, list):
                for item in raw_type:
                    if isinstance(item, str):
                        types.append(item)
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    for blob in blobs:
        try:
            walk(json.loads(blob))
        except json.JSONDecodeError:
            continue
    return sorted(set(types))


def analyze_html(html: str) -> dict[str, Any]:
    parser = HomepageSignalParser()
    parser.feed(html)
    visible_text = " ".join(parser.text_parts)
    word_count = len(visible_text.split())
    noindex = any("noindex" in entry for entry in parser.meta_robots)
    jsonld_types = extract_jsonld_types(parser.jsonld_blobs)
    return {
        "title": " ".join(parser.title_parts).strip() or None,
        "h1_count": parser.h1_count,
        "visible_word_count": word_count,
        "js_rendering_risk": word_count < 80,
        "canonical": parser.canonical,
        "meta_robots": parser.meta_robots,
        "noindex": noindex,
        "jsonld_types": jsonld_types,
    }


def validate_llms_txt(resp: dict[str, Any]) -> dict[str, Any]:
    if not resp["ok"] or resp["status"] != 200:
        return {"present": False, "status": resp["status"], "issues": ["No /llms.txt file returned HTTP 200"]}
    text = resp["text"].strip()
    issues: list[str] = []
    if not text:
        issues.append("/llms.txt is empty")
    if "<html" in text[:400].lower():
        issues.append("/llms.txt returned HTML instead of plain Markdown")
    has_h1 = bool(re.search(r"^#\s+\S+", text, re.M))
    links = re.findall(r"\[[^\]]+\]\((https?://[^)]+)\)", text)
    if not has_h1:
        issues.append("Missing top-level '# Brand Name' H1 heading")
    if len(links) < 3:
        issues.append(f"Only {len(links)} markdown links found (recommend linking key docs, pricing, and product pages)")
    return {
        "present": True,
        "status": resp["status"],
        "bytes": len(text.encode("utf-8")),
        "has_h1": has_h1,
        "link_count": len(links),
        "valid": len(issues) == 0,
        "issues": issues,
    }


def evaluate_robots_response(robots_resp: dict[str, Any], path: str = "/") -> list[dict[str, Any]]:
    if not robots_resp["ok"] and robots_resp["status"] != 404:
        return [
            {
                "bot": bot_name,
                "role": role,
                "allowed": None,
                "status": "unknown",
                "matched_group": None,
                "matched_rule": None,
            }
            for bot_name, role in AI_BOTS
        ]

    if robots_resp["status"] == 404:
        return [
            {
                "bot": bot_name,
                "role": role,
                "allowed": True,
                "status": "allowed",
                "matched_group": None,
                "matched_rule": "no robots.txt (HTTP 404)",
            }
            for bot_name, role in AI_BOTS
        ]

    robots_groups = parse_robots_rules(robots_resp["text"])
    verdicts: list[dict[str, Any]] = []
    for bot_name, role in AI_BOTS:
        verdict = evaluate_robots_for_bot(robots_groups, bot_name, path)
        verdicts.append(
            {
                "bot": bot_name,
                "role": role,
                "status": "allowed" if verdict["allowed"] else "blocked",
                **verdict,
            }
        )
    return verdicts


def check_site(domain: str, *, skip_bot_probes: bool = False) -> dict[str, Any]:
    host = normalize_domain(domain)
    origin = f"https://{host}"

    robots_resp = fetch_url(f"{origin}/robots.txt")
    robots_verdicts = evaluate_robots_response(robots_resp, "/")

    bot_probes = []
    if not skip_bot_probes:
        for bot_name in PROBE_BOTS:
            probe = fetch_url(origin, user_agent=f"{bot_name}/1.0", timeout=10.0, max_bytes=32_000)
            refused = probe["status"] in (401, 403, 429, 451)
            bot_probes.append(
                {
                    "bot": bot_name,
                    "status": probe["status"],
                    "synthetic_probe_refused": refused,
                    "error": probe["error"],
                }
            )

    homepage_resp = fetch_url(origin)
    homepage_signals = analyze_html(homepage_resp["text"]) if homepage_resp["ok"] else None

    llms_resp = fetch_url(f"{origin}/llms.txt")
    llms_report = validate_llms_txt(llms_resp)

    sitemap_resp = fetch_url(f"{origin}/sitemap.xml", max_bytes=500_000)
    sitemap_urls = sitemap_resp["text"].lower().count("<loc>") if sitemap_resp["ok"] else 0

    blocked_in_robots = [r["bot"] for r in robots_verdicts if r["allowed"] is False]
    unknown_in_robots = [r["bot"] for r in robots_verdicts if r["allowed"] is None]
    refused_probes = [p["bot"] for p in bot_probes if p["synthetic_probe_refused"]]

    issues: list[dict[str, str]] = []
    if unknown_in_robots:
        issues.append(
            {
                "severity": "medium",
                "area": "robots.txt",
                "summary": f"Could not fetch /robots.txt ({robots_resp['error'] or robots_resp['status']}); crawler rules are unknown",
            }
        )
    elif blocked_in_robots:
        issues.append(
            {
                "severity": "high",
                "area": "robots.txt",
                "summary": f"robots.txt blocks {len(blocked_in_robots)} AI bots: {', '.join(blocked_in_robots)}",
            }
        )
    if refused_probes:
        issues.append(
            {
                "severity": "medium",
                "area": "synthetic_bot_probe",
                "summary": f"Synthetic UA probe returned 401/403/429/451 for {', '.join(refused_probes)}; confirm in CDN/WAF logs whether verified vendor IPs are blocked or only spoofed user-agents",
            }
        )
    if homepage_signals:
        if homepage_signals["noindex"]:
            issues.append({"severity": "high", "area": "indexing", "summary": "Homepage carries a noindex directive"})
        if homepage_signals["js_rendering_risk"]:
            issues.append(
                {
                    "severity": "high",
                    "area": "rendering",
                    "summary": f"Homepage raw HTML has only {homepage_signals['visible_word_count']} words (AI crawlers that skip JS may see an empty shell)",
                }
            )
        if not homepage_signals["jsonld_types"]:
            issues.append({"severity": "medium", "area": "schema", "summary": "No JSON-LD structured data detected on homepage"})
    if not llms_report["present"]:
        issues.append({"severity": "low", "area": "llms.txt", "summary": "No /llms.txt file found"})
    elif not llms_report["valid"]:
        issues.append({"severity": "low", "area": "llms.txt", "summary": "; ".join(llms_report["issues"])})
    if not sitemap_resp["ok"] or sitemap_urls == 0:
        issues.append({"severity": "medium", "area": "sitemap", "summary": "No readable /sitemap.xml with <loc> entries found"})

    return {
        "domain": host,
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "robots_txt": {
            "status": robots_resp["status"],
            "error": robots_resp["error"],
            "allowed_count": sum(1 for r in robots_verdicts if r["allowed"] is True),
            "blocked_count": len(blocked_in_robots),
            "unknown_count": len(unknown_in_robots),
            "total_count": len(robots_verdicts),
            "bots": robots_verdicts,
        },
        "live_bot_probes": bot_probes,
        "live_bot_probes_note": "Synthetic User-Agent probes run from your local IP; CDNs that verify crawler IPs may refuse synthetic probes even when real bots are allowed.",
        "homepage": {
            "status": homepage_resp["status"],
            "final_url": homepage_resp["final_url"],
            "signals": homepage_signals,
            "error": homepage_resp["error"],
        },
        "llms_txt": llms_report,
        "sitemap_xml": {"present": sitemap_resp["ok"] and sitemap_urls > 0, "status": sitemap_resp["status"], "url_count": sitemap_urls},
        "issues": issues,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Check AI crawler access, llms.txt, schema, and rendering readiness for a domain.")
    ap.add_argument("domain", help="Public domain to inspect (for example, acme.com)")
    ap.add_argument("--out", help="Optional JSON output path")
    ap.add_argument("--skip-bot-probes", action="store_true", help="Skip live bot User-Agent homepage probes")
    args = ap.parse_args()

    result = check_site(args.domain, skip_bot_probes=args.skip_bot_probes)
    encoded = json.dumps(result, indent=2)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(encoded + "\n")
    else:
        print(encoded)
    return 0


if __name__ == "__main__":
    sys.exit(main())
