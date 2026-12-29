# Presscart AEO (Free, Open-Source AEO / GEO Audit Skill)

Audit how ChatGPT, Google AI Mode, Perplexity, Gemini, and Claude see your brand, check AI crawler access, import existing prompt lists from Peec.ai / Profound / Hall / Otterly, and find the exact third-party publications AI cites instead of you.

**100% free and MIT licensed.** Runs locally in Claude Code, Codex, Cursor, or OpenClaw using Python 3 stdlib only (zero API keys, zero pip installs).

## Install in 10 Seconds

### Claude Code
```bash
/plugin marketplace add Presscart/presscart-aeo
/plugin install presscart-aeo@presscart
```
Then ask: `run an AEO audit for yourdomain.com`

### Codex / Cursor / OpenClaw / Any Agent
Clone this repo and point your agent at [`skills/presscart-aeo/SKILL.md`](skills/presscart-aeo/SKILL.md).

## What It Checks Locally ($0, Zero Keys)

| Script / Step | What It Does |
| --- | --- |
| `site_check.py <domain>` | Checks `robots.txt` for 9 AI crawlers (`GPTBot`, `OAI-SearchBot`, `ChatGPT-User`, `ClaudeBot`, `Claude-SearchBot`, `PerplexityBot`, `Google-Extended`, `Applebot-Extended`, `CCBot`), runs live bot UA probes to catch CDN/WAF 403 blocks, validates `/llms.txt`, checks JSON-LD schema, canonicals, `noindex`, JS-rendering shell risk, and `/sitemap.xml`. |
| `import_prompts.py <export.csv>` | 1-click migrator for Peec.ai, Profound, Hall, Otterly, or spreadsheet CSVs. Deduplicates prompts, splits branded vs. unbranded buyer prompts, and generates `aeo/prompts.md` + `aeo/presscart-import.json`. |
| `score_answers.py aeo/` | Deterministic scorer that separates **AI Assistants** from **Google AI surfaces**, handles `aliases` and `not_confused_with` disambiguation, computes competitor share of voice, and ranks third-party cited gap domains. |
| Ranked fix list (`aeo/report.md`) | Produces an evidence-backed fix plan across technical blockers, owned-site pages, and third-party cited sources. |

### Run Standalone From Terminal
```bash
# 1. Technical & AI crawler audit
python3 skills/presscart-aeo/scripts/site_check.py yourdomain.com --out aeo/site-check.json

# 2. Import prompts from Peec / Profound / Hall / Otterly CSV
python3 skills/presscart-aeo/scripts/import_prompts.py prompts.csv --out-dir aeo

# 3. Score collected answers
python3 skills/presscart-aeo/scripts/score_answers.py aeo --out aeo/results.json

# 4. Run unit tests
python3 -I skills/presscart-aeo/scripts/tests/test_scripts.py
```

## Optional: Skip Manual Copy-Pasting With Presscart Free Daily Tracking + MCP

Everything above works completely standalone. If you want automated daily tracking on **ChatGPT and Google AI Mode for $0** (5 prompts daily, no trial, no credit card) and direct matching from third-party citation gaps to 1,700+ editorial publications:

```bash
claude mcp add --transport http presscart https://mcp.presscart.com/mcp
```

- Free daily AI Visibility dashboard: [app.presscart.com](https://app.presscart.com)
- Public unauthenticated Docs MCP: `https://docs.presscart.com/api/mcp`
- `llms.txt`: `https://docs.presscart.com/llms.txt`

## License

MIT
