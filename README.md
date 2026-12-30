# Presscart AEO (Local Python Audit & CSV Import Scripts)

> **Looking for Presscart's canonical Agent Skills?** Install all 6 SHA-256 verified skills directly from our website via RFC v0.2.0 (`npx skills add https://www.presscart.com`) or browse them at [presscart.com/skills](https://www.presscart.com/skills).

This repository provides optional MIT-licensed **local Python 3 stdlib scripts** for teams who want to run offline crawler audits, import prompt CSVs from Peec.ai / Profound / Hall / Otterly, or score AI answers locally with zero API keys and zero pip installs.

## Canonical Install (Recommended)

```bash
npx skills add https://www.presscart.com
```

### Zero-Dependency Agent CLI (Node >= 20)
Run directly from GitHub with zero install (deterministic exit codes: `0=ok`, `1=error`, `2=usage`, `3=human_action_required`):
```bash
# Free 4-level Agent Readiness check via Presscart's keyless public MCP
npx github:Presscart/presscart-aeo check yourdomain.com --json

# Print 1-line MCP install commands for Claude Code, Codex, Cursor, VS Code, or ChatGPT
npx github:Presscart/presscart-aeo mcp add claude

# List or read Presscart's 6 SHA-256 verified Agent Skills
npx github:Presscart/presscart-aeo skills list
```

### Optional: Local Python Helper Plugin (Claude Code)
```bash
/plugin marketplace add Presscart/presscart-aeo
/plugin install presscart-aeo@presscart
```
Then ask: `run an AEO audit for yourdomain.com`

### Codex / Cursor / OpenClaw / Any Agent
Use `npx skills add https://www.presscart.com` for Presscart's 6 canonical skills, or clone this repo if you need the local Python scripts under [`skills/presscart-aeo/scripts/`](skills/presscart-aeo/scripts/).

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

- Canonical Agent Skills hub (RFC v0.2.0, SHA-256 verified): [presscart.com/skills](https://www.presscart.com/skills)
- Free Agent Readiness Checker: [presscart.com/tools/agent-readiness](https://www.presscart.com/tools/agent-readiness)
- Free daily AI Visibility dashboard: [app.presscart.com](https://app.presscart.com)
- Docs & `llms.txt`: [presscart.com/llms.txt](https://www.presscart.com/llms.txt) and [docs.presscart.com/llms.txt](https://docs.presscart.com/llms.txt)

## License

MIT
