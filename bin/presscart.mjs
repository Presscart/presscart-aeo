#!/usr/bin/env node
/**
 * Presscart Agent-Native CLI (zero dependencies, Node >= 20).
 *
 * Deterministic exit codes (PostHog CLI convention):
 *   0 = success
 *   1 = runtime or network error
 *   2 = invalid usage / arguments
 *   3 = human browser action required (OAuth login, 10s client NDA, or credit funding)
 */

import { realpathSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

export const EXIT_OK = 0;
export const EXIT_ERROR = 1;
export const EXIT_USAGE = 2;
export const EXIT_HUMAN_ACTION_REQUIRED = 3;

export const PRESSCART_MCP_URL = 'https://mcp.presscart.com/mcp';
export const PRESSCART_PUBLIC_MCP_URL = 'https://www.presscart.com/api/public/mcp';
export const PRESSCART_DOCS_MCP_URL = 'https://docs.presscart.com/api/mcp';
export const PRESSCART_SKILLS_INDEX_URL =
  'https://www.presscart.com/.well-known/agent-skills/index.json';
export const PRESSCART_READINESS_API_URL =
  'https://api.trylectern.com/public/agent-readiness';
export const PRESSCART_NDA_URL = 'https://app.presscart.com/marketplace';
export const PRESSCART_REGISTER_URL = 'https://app.presscart.com/register';

const DOMAIN_PATTERN = /^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$/i;
const BLOCKED_HOSTS = new Set(['localhost', 'localhost.localdomain', '127.0.0.1', '0.0.0.0', '::1']);
const BLOCKED_SUFFIXES = ['.localhost', '.local', '.internal', '.test', '.invalid', '.example'];

export function normalizeDomain(raw) {
  if (typeof raw !== 'string') return null;
  const trimmed = raw.trim();
  if (!trimmed || trimmed.length > 253) return null;
  const candidate = /^https?:\/\//i.test(trimmed) ? trimmed : `https://${trimmed}`;
  try {
    const parsed = new URL(candidate);
    if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') return null;
    const host = parsed.hostname.toLowerCase().replace(/\.$/, '');
    if (!host || BLOCKED_HOSTS.has(host) || BLOCKED_SUFFIXES.some((s) => host.endsWith(s))) {
      return null;
    }
    if (/^\d{1,3}(?:\.\d{1,3}){3}$/.test(host) || host.includes(':')) {
      return null;
    }
    return DOMAIN_PATTERN.test(host) ? host : null;
  } catch {
    return null;
  }
}

export function getMcpInstallInstructions(client = 'all') {
  const normalized = String(client || 'all').trim().toLowerCase();
  const cursorB64 = Buffer.from(JSON.stringify({ url: PRESSCART_MCP_URL }), 'utf8').toString(
    'base64',
  );
  const all = {
    claude: {
      client: 'claude',
      command: `claude mcp add --transport http presscart ${PRESSCART_MCP_URL}`,
      docs_url: 'https://www.presscart.com/claude',
    },
    codex: {
      client: 'codex',
      command: `codex mcp add presscart --url ${PRESSCART_MCP_URL}`,
      docs_url: 'https://www.presscart.com/codex',
    },
    cursor: {
      client: 'cursor',
      deeplink: `cursor://anysphere.cursor-deeplink/mcp/install?name=presscart&config=${encodeURIComponent(cursorB64)}`,
      mcp_url: PRESSCART_MCP_URL,
      docs_url: 'https://www.presscart.com/cursor',
    },
    vscode: {
      client: 'vscode',
      deeplink: `vscode:mcp/install?${encodeURIComponent(JSON.stringify({ name: 'presscart', type: 'http', url: PRESSCART_MCP_URL }))}`,
      mcp_url: PRESSCART_MCP_URL,
      docs_url: 'https://www.presscart.com/mcp',
    },
    chatgpt: {
      client: 'chatgpt',
      mcp_url: PRESSCART_MCP_URL,
      note: 'Settings > Connectors > Add MCP server > paste the URL and sign in with OAuth.',
      docs_url: 'https://www.presscart.com/chatgpt',
    },
  };

  if (normalized === 'all') {
    return {
      authenticated_mcp: PRESSCART_MCP_URL,
      keyless_public_mcp: PRESSCART_PUBLIC_MCP_URL,
      docs_mcp: PRESSCART_DOCS_MCP_URL,
      skills_install: 'npx skills add https://www.presscart.com',
      clients: all,
    };
  }

  if (!Object.hasOwn(all, normalized)) {
    return null;
  }

  return {
    authenticated_mcp: PRESSCART_MCP_URL,
    keyless_public_mcp: PRESSCART_PUBLIC_MCP_URL,
    skills_install: 'npx skills add https://www.presscart.com',
    ...all[normalized],
  };
}

export async function runCli(argv, deps = {}) {
  const fetchImpl = deps.fetch ?? globalThis.fetch;
  const isTTY = deps.isTTY ?? Boolean(process.stdout.isTTY);
  const args = [...argv];

  const jsonFlag = args.includes('--json') || args.includes('-o=json');
  const textFlag = args.includes('--text') || args.includes('-o=text');
  const filtered = args.filter(
    (arg) => arg !== '--json' && arg !== '--text' && arg !== '-o=json' && arg !== '-o=text',
  );
  const wantsJson = jsonFlag || (!textFlag && !isTTY);

  const [cmd, sub, ...rest] = filtered;
  const out = (payload, humanLines) => ({
    output: wantsJson ? JSON.stringify(payload, null, 2) : humanLines.join('\n'),
  });

  if (!cmd || cmd === '--help' || cmd === '-h' || cmd === 'help') {
    const payload = {
      name: 'presscart',
      exit_codes: {
        0: 'success',
        1: 'runtime_error',
        2: 'usage_error',
        3: 'human_action_required',
      },
      commands: [
        'presscart check <domain> [--json]',
        'presscart mcp add [claude|codex|cursor|vscode|chatgpt|all]',
        'presscart skills list',
        'presscart skills read <skill-name>',
        'presscart nda',
      ],
      endpoints: {
        keyless_public_mcp: PRESSCART_PUBLIC_MCP_URL,
        authenticated_mcp: PRESSCART_MCP_URL,
        docs_mcp: PRESSCART_DOCS_MCP_URL,
        skills_index: PRESSCART_SKILLS_INDEX_URL,
      },
    };
    return {
      exitCode: EXIT_OK,
      ...out(payload, [
        'Presscart Agent CLI (exit codes: 0=ok, 1=error, 2=usage, 3=human_action_required)',
        '',
        'Commands:',
        '  presscart check <domain>                Run free 4-level Agent Readiness audit',
        '  presscart mcp add [client]              Print 1-line MCP install command or deeplink',
        '  presscart skills list                   List 6 SHA-256 verified Presscart Agent Skills',
        '  presscart skills read <name>            Print raw SKILL.md markdown for a skill',
        '  presscart nda                           Emit direct NDA unlock URL (exits with code 3)',
      ]),
    };
  }

  if (cmd === 'check') {
    const domain = normalizeDomain(sub);
    if (!domain) {
      return {
        exitCode: EXIT_USAGE,
        ...out(
          { error: 'INVALID_DOMAIN', message: 'Usage: presscart check <domain>' },
          ['Usage: presscart check <domain> (for example: presscart check stripe.com)'],
        ),
      };
    }

    try {
      const res = await fetchImpl(
        `${PRESSCART_PUBLIC_MCP_URL}?tool=check_agent_readiness&site=${encodeURIComponent(domain)}`,
        {
          headers: {
            Accept: 'application/json',
            'User-Agent': 'PresscartCLI/1.2 (+https://github.com/Presscart/presscart-aeo)',
          },
        },
      );
      if (!res.ok) {
        return {
          exitCode: EXIT_ERROR,
          ...out(
            { error: 'UPSTREAM_ERROR', status: res.status, site: domain },
            [`Agent readiness check failed with HTTP ${res.status} for ${domain}`],
          ),
        };
      }
      const data = await res.json();
      const report = data && typeof data === 'object' && 'report' in data ? data.report : data;
      const payload = {
        site: domain,
        report,
        next_step: `Track 5 daily buyer prompts free ($0/mo): ${PRESSCART_REGISTER_URL}?domain=${encodeURIComponent(domain)}`,
      };
      return {
        exitCode: EXIT_OK,
        ...out(payload, [
          `Site: ${domain}`,
          `Score: ${report.score ?? 'n/a'} (Grade: ${report.grade ?? 'n/a'})`,
          `Free 5x2 AI Visibility: ${PRESSCART_REGISTER_URL}?domain=${encodeURIComponent(domain)}`,
        ]),
      };
    } catch (err) {
      return {
        exitCode: EXIT_ERROR,
        ...out(
          { error: 'NETWORK_ERROR', message: err instanceof Error ? err.message : String(err) },
          [`Network error checking ${domain}: ${err instanceof Error ? err.message : String(err)}`],
        ),
      };
    }
  }

  if (cmd === 'mcp' && sub === 'add') {
    let client = 'all';
    for (let i = 0; i < rest.length; i += 1) {
      if (rest[i] === '--client' && rest[i + 1]) {
        client = rest[i + 1];
        i += 1;
      } else if (rest[i].startsWith('--client=')) {
        client = rest[i].slice('--client='.length);
      } else if (!rest[i].startsWith('-') && client === 'all') {
        client = rest[i];
      }
    }
    const info = getMcpInstallInstructions(client);
    if (!info) {
      return {
        exitCode: EXIT_USAGE,
        ...out(
          {
            error: 'UNKNOWN_CLIENT',
            message: 'Supported clients: claude, codex, cursor, vscode, chatgpt, all',
          },
          ['Supported clients: claude, codex, cursor, vscode, chatgpt, all'],
        ),
      };
    }
    const humanLines =
      client === 'all'
        ? [
            `Claude Code: ${info.clients.claude.command}`,
            `Codex CLI:   ${info.clients.codex.command}`,
            `Cursor URL:  ${info.clients.cursor.deeplink}`,
            `ChatGPT MCP: ${PRESSCART_MCP_URL}`,
            `Keyless MCP: ${PRESSCART_PUBLIC_MCP_URL}`,
            `Agent Skills: ${info.skills_install}`,
          ]
        : [
            `Client: ${client}`,
            ...(info.command ? [`Command: ${info.command}`] : []),
            ...(info.deeplink ? [`Deeplink: ${info.deeplink}`] : []),
            ...(info.mcp_url ? [`MCP URL: ${info.mcp_url}`] : []),
            `Agent Skills: ${info.skills_install}`,
          ];
    return { exitCode: EXIT_OK, ...out(info, humanLines) };
  }

  if (cmd === 'skills' && (sub === 'list' || !sub)) {
    try {
      const res = await fetchImpl(PRESSCART_SKILLS_INDEX_URL, {
        headers: { Accept: 'application/json' },
      });
      if (!res.ok) {
        return {
          exitCode: EXIT_ERROR,
          ...out(
            { error: 'UPSTREAM_ERROR', status: res.status },
            [`Failed to fetch skills index (HTTP ${res.status})`],
          ),
        };
      }
      const index = await res.json();
      const skills = Array.isArray(index.skills) ? index.skills : [];
      return {
        exitCode: EXIT_OK,
        ...out(index, [
          'Install all skills: npx skills add https://www.presscart.com',
          ...skills.map((s) => `- ${s.name}: ${s.description ?? ''}`),
        ]),
      };
    } catch (err) {
      return {
        exitCode: EXIT_ERROR,
        ...out(
          { error: 'NETWORK_ERROR', message: err instanceof Error ? err.message : String(err) },
          [`Failed to fetch skills index: ${err instanceof Error ? err.message : String(err)}`],
        ),
      };
    }
  }

  if (cmd === 'skills' && sub === 'read') {
    const skillName = rest[0]?.trim();
    if (!skillName || !/^[a-z0-9-]+$/i.test(skillName)) {
      return {
        exitCode: EXIT_USAGE,
        ...out(
          { error: 'INVALID_SKILL', message: 'Usage: presscart skills read <skill-name>' },
          ['Usage: presscart skills read <skill-name>'],
        ),
      };
    }
    const url = `https://www.presscart.com/.well-known/agent-skills/${encodeURIComponent(skillName)}/SKILL.md`;
    try {
      const res = await fetchImpl(url, { headers: { Accept: 'text/markdown, text/plain' } });
      if (!res.ok) {
        return {
          exitCode: EXIT_ERROR,
          ...out(
            { error: 'SKILL_NOT_FOUND', skill: skillName, status: res.status },
            [`Skill '${skillName}' not found (HTTP ${res.status})`],
          ),
        };
      }
      const markdown = await res.text();
      return {
        exitCode: EXIT_OK,
        ...out({ skill: skillName, url, markdown }, [markdown]),
      };
    } catch (err) {
      return {
        exitCode: EXIT_ERROR,
        ...out(
          { error: 'NETWORK_ERROR', message: err instanceof Error ? err.message : String(err) },
          [`Failed to read skill '${skillName}': ${err instanceof Error ? err.message : String(err)}`],
        ),
      };
    }
  }

  if (cmd === 'nda') {
    const payload = {
      action_required: 'accept_client_nda',
      exit_code: EXIT_HUMAN_ACTION_REQUIRED,
      nda_url: PRESSCART_NDA_URL,
      message:
        'A human must sign the 10-second wholesale media-list NDA in Presscart before MCP/API catalog tools unlock. Open nda_url, accept the NDA, then retry.',
    };
    return {
      exitCode: EXIT_HUMAN_ACTION_REQUIRED,
      ...out(payload, [
        'Human action required (exit code 3): sign the 10-second wholesale media-list NDA.',
        `Open: ${PRESSCART_NDA_URL}`,
      ]),
    };
  }

  return {
    exitCode: EXIT_USAGE,
    ...out(
      { error: 'UNKNOWN_COMMAND', command: cmd, hint: 'Run presscart --help' },
      [`Unknown command '${cmd}'. Run 'presscart --help'.`],
    ),
  };
}

export function isDirectExecution(metaUrl = import.meta.url, argvPath = process.argv[1]) {
  if (!argvPath) return false;
  try {
    return realpathSync(fileURLToPath(metaUrl)) === realpathSync(argvPath);
  } catch {
    return false;
  }
}

if (isDirectExecution()) {
  const result = await runCli(process.argv.slice(2));
  process.stdout.write(`${result.output}\n`);
  process.exit(result.exitCode);
}
