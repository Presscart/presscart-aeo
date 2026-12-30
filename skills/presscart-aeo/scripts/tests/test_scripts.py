#!/usr/bin/env python3
"""Unit tests for presscart-aeo stdlib scripts (zero network calls, zero external deps)."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest

SCRIPTS_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)

import import_prompts  # noqa: E402
import score_answers  # noqa: E402
import site_check  # noqa: E402


class TestSiteCheck(unittest.TestCase):
    def test_robots_parsing_and_specificity(self) -> None:
        robots = """
        User-agent: *
        Allow: /

        User-agent: ClaudeBot
        Disallow: /

        User-agent: GPTBot
        Disallow: /private/
        Allow: /
        """
        groups = site_check.parse_robots_rules(robots)
        self.assertFalse(site_check.evaluate_robots_for_bot(groups, "ClaudeBot", "/")["allowed"])
        self.assertTrue(site_check.evaluate_robots_for_bot(groups, "GPTBot", "/")["allowed"])
        self.assertTrue(site_check.evaluate_robots_for_bot(groups, "PerplexityBot", "/")["allowed"])

    def test_html_signals_and_jsonld(self) -> None:
        html = """
        <html>
          <head>
            <title>Acme Cloud Pricing</title>
            <link rel="canonical" href="https://acme.com/" />
            <script type="application/ld+json">
              {"@context": "https://schema.org", "@graph": [{"@type": "Organization"}, {"@type": "FAQPage"}]}
            </script>
          </head>
          <body><h1>Acme Cloud</h1><p>""" + ("reliable workflow automation " * 35) + """</p></body>
        </html>
        """
        signals = site_check.analyze_html(html)
        self.assertEqual(signals["title"], "Acme Cloud Pricing")
        self.assertEqual(signals["canonical"], "https://acme.com/")
        self.assertFalse(signals["js_rendering_risk"])
        self.assertFalse(signals["noindex"])
        self.assertEqual(signals["jsonld_types"], ["FAQPage", "Organization"])

    def test_llms_txt_validator(self) -> None:
        good = site_check.validate_llms_txt(
            {
                "ok": True,
                "status": 200,
                "text": "# Acme\n\n- [Docs](https://acme.com/docs)\n- [Pricing](https://acme.com/pricing)\n- [API](https://acme.com/api)\n",
            }
        )
        self.assertTrue(good["valid"])
        self.assertEqual(good["link_count"], 3)

        html_mistake = site_check.validate_llms_txt({"ok": True, "status": 200, "text": "<html><body>404</body></html>"})
        self.assertFalse(html_mistake["valid"])

    def test_robots_fetch_failure_marks_bots_unknown_not_allowed(self) -> None:
        failed_500 = site_check.evaluate_robots_response({"ok": False, "status": 500, "text": "", "error": "HTTP 500"})
        self.assertTrue(all(item["allowed"] is None and item["status"] == "unknown" for item in failed_500))

        timeout = site_check.evaluate_robots_response({"ok": False, "status": None, "text": "", "error": "timed out"})
        self.assertTrue(all(item["allowed"] is None and item["status"] == "unknown" for item in timeout))

        missing_404 = site_check.evaluate_robots_response({"ok": False, "status": 404, "text": "", "error": "HTTP 404"})
        self.assertTrue(all(item["allowed"] is True and item["status"] == "allowed" for item in missing_404))


class TestScoreAnswers(unittest.TestCase):
    def test_surface_split_disambiguation_and_citation_gaps(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            brand = {
                "brand": "Lumen Auth",
                "aliases": ["Lumen"],
                "domain": "lumenauth.dev",
                "not_confused_with": [
                    {"name": "Lumen Technologies", "domain": "lumen.com", "terms": ["fiber", "telecom"]}
                ],
                "competitors": {"Keystone": {"domain": "keystone.io"}},
            }
            with open(os.path.join(tmp, "brand.json"), "w", encoding="utf-8") as fh:
                json.dump(brand, fh)

            for engine, fname, content in [
                (
                    "chatgpt",
                    "p01.md",
                    "1. Lumen Auth is our top pick for SaaS SSO (https://lumenauth.dev/docs). Also see https://techradar.com/sso.",
                ),
                (
                    "chatgpt",
                    "p02.md",
                    "Keystone is recommended for enterprise login (https://keystone.io). Read https://g2.com/categories/sso and https://techradar.com/sso. Note: Lumen fiber telecom (https://lumen.com) is an ISP.",
                ),
                (
                    "google_ai_mode",
                    "p01.md",
                    "Popular tools include Keystone (https://keystone.io) per https://g2.com/categories/sso.",
                ),
                (
                    "chatgpt",
                    "b01.md",
                    "Lumen Auth starts at $49/mo (https://lumenauth.dev/pricing).",
                ),
            ]:
                eng_dir = os.path.join(tmp, "answers", engine)
                os.makedirs(eng_dir, exist_ok=True)
                with open(os.path.join(eng_dir, fname), "w", encoding="utf-8") as fh:
                    fh.write(content)

            scored = score_answers.score_folder(tmp)
            assistants = scored["unbranded_summary"]["assistants"]
            google_ai = scored["unbranded_summary"]["google_ai"]

            # p02 mentions "Lumen fiber telecom", which must be excluded by not_confused_with.
            self.assertEqual(assistants["answers"], 2)
            self.assertEqual(assistants["mentions"], 1)
            self.assertEqual(assistants["recommendations"], 1)
            self.assertEqual(assistants["own_citations"], 1)
            self.assertEqual(google_ai["answers"], 1)
            self.assertEqual(google_ai["mentions"], 0)
            self.assertIsNone(scored["unbranded_summary"]["other"]["mention_rate_pct"])
            self.assertEqual(scored["branded_summary"]["assistants"]["answers"], 1)
            self.assertEqual(scored["branded_summary"]["assistants"]["own_citations"], 1)
            self.assertIsNone(scored["branded_summary"]["google_ai"]["mention_rate_pct"])

            assistant_gaps = {g["domain"]: g["citation_count"] for g in scored["top_third_party_citation_gaps"]["assistants"]}
            google_gaps = {g["domain"]: g["citation_count"] for g in scored["top_third_party_citation_gaps"]["google_ai"]}
            self.assertEqual(assistant_gaps.get("g2.com"), 1)
            self.assertEqual(assistant_gaps.get("techradar.com"), 1)
            self.assertEqual(google_gaps.get("g2.com"), 1)
            self.assertNotIn("keystone.io", assistant_gaps)
            self.assertNotIn("lumenauth.dev", assistant_gaps)
            self.assertEqual(scored["competitors"]["assistants"]["Keystone"]["mention_rate_pct"], 50.0)
            self.assertEqual(scored["competitors"]["google_ai"]["Keystone"]["mention_rate_pct"], 100.0)

    def test_citation_does_not_inflate_mention_and_unknown_engine_goes_to_other(self) -> None:
        hit = score_answers.detect_brand(
            "See [Source](https://presscart.com/docs) for SSO reference.",
            names=["Presscart"],
            domain="presscart.com",
        )
        self.assertTrue(hit["cited"])
        self.assertFalse(hit["mentioned"])
        self.assertEqual(score_answers.surface_group("perplexity"), "assistants")
        self.assertEqual(score_answers.surface_group("google_ai_overview"), "google_ai")
        self.assertEqual(score_answers.surface_group("custom_local_llm"), "other")

        with tempfile.TemporaryDirectory() as tmp:
            brand = {
                "brand": "Lumen Auth",
                "domain": "lumenauth.dev",
                "competitors": {"Keystone": {"domain": "keystone.io"}},
            }
            with open(os.path.join(tmp, "brand.json"), "w", encoding="utf-8") as fh:
                json.dump(brand, fh)
            eng_dir = os.path.join(tmp, "answers", "chatgpt")
            os.makedirs(eng_dir, exist_ok=True)
            with open(os.path.join(eng_dir, "p01.md"), "w", encoding="utf-8") as fh:
                fh.write("Docs at https://docs.lumenauth.dev/guide and https://docs.keystone.io/start and https://g2.com/sso.")
            scored = score_answers.score_folder(tmp)
            gaps = [g["domain"] for g in scored["top_third_party_citation_gaps"]["assistants"]]
            self.assertEqual(gaps, ["g2.com"])
            self.assertEqual(scored["unbranded_summary"]["assistants"]["own_citations"], 1)
            self.assertEqual(scored["unbranded_summary"]["assistants"]["mentions"], 0)


class TestImportPrompts(unittest.TestCase):
    def test_imports_and_classifies_peec_or_generic_csv(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            csv_path = os.path.join(tmp, "peec-export.csv")
            with open(csv_path, "w", encoding="utf-8") as fh:
                fh.write("Prompt,Topic\n")
                fh.write("best b2b pr marketplace,Discovery\n")
                fh.write("best b2b pr marketplace,Discovery\n")
                fh.write("Presscart pricing vs agencies,Brand\n")
                fh.write("how to get cited by ChatGPT,AEO\n")

            prompts = import_prompts.import_csv(csv_path, brand_names=["Presscart"])
            self.assertEqual(len(prompts), 3)
            self.assertEqual(prompts[0]["prompt"], "best b2b pr marketplace")
            self.assertEqual(prompts[0]["prompt_text"], "best b2b pr marketplace")
            self.assertEqual(prompts[0]["prompt_type"], "unbranded")
            self.assertEqual(prompts[1]["prompt_type"], "branded")
            payload = import_prompts.build_import_payload(prompts, {"brand": "Presscart", "domain": "presscart.com"})
            self.assertEqual(
                payload["starter_panel_5"],
                [{"prompt": "best b2b pr marketplace"}, {"prompt": "how to get cited by ChatGPT"}],
            )
            md = import_prompts.render_prompts_markdown(prompts)
            self.assertIn("| p01 | best b2b pr marketplace | unbranded | Discovery |", md)
            self.assertIn("| b01 | Presscart pricing vs agencies | branded | Brand |", md)


if __name__ == "__main__":
    unittest.main()
