import { execFileSync } from 'node:child_process';
import { mkdtempSync, rmSync, symlinkSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  EXIT_HUMAN_ACTION_REQUIRED,
  EXIT_OK,
  EXIT_USAGE,
  PRESSCART_MCP_URL,
  PRESSCART_NDA_URL,
  PRESSCART_PUBLIC_MCP_URL,
  runCli,
} from './presscart.mjs';

test('presscart mcp add supports positional client args as well as --client flag', async () => {
  const claudePositional = await runCli(['mcp', 'add', 'claude', '--json']);
  assert.equal(claudePositional.exitCode, EXIT_OK);
  assert.equal(
    JSON.parse(claudePositional.output).command,
    `claude mcp add --transport http presscart ${PRESSCART_MCP_URL}`,
  );

  const cursor = await runCli(['mcp', 'add', '--client', 'cursor', '--json']);
  assert.equal(cursor.exitCode, EXIT_OK);
  assert.match(JSON.parse(cursor.output).deeplink, /^cursor:\/\/anysphere\.cursor-deeplink\/mcp\/install/);
});

test('presscart check blocks local hosts, routes through public MCP, and returns structured JSON', async () => {
  for (const badHost of ['not a domain', 'localhost', 'foo.localhost', '127.0.0.1']) {
    const invalid = await runCli(['check', badHost, '--json']);
    assert.equal(invalid.exitCode, EXIT_USAGE, `expected EXIT_USAGE for ${badHost}`);
  }

  let requestedUrl = '';
  const ok = await runCli(['check', 'https://stripe.com', '--json'], {
    fetch: async (url) => {
      requestedUrl = String(url);
      return new Response(JSON.stringify({ site: 'stripe.com', report: { score: 67, grade: 'C' } }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      });
    },
  });
  assert.equal(ok.exitCode, EXIT_OK);
  assert.ok(requestedUrl.startsWith(`${PRESSCART_PUBLIC_MCP_URL}?tool=check_agent_readiness`));
  const parsed = JSON.parse(ok.output);
  assert.equal(parsed.site, 'stripe.com');
  assert.equal(parsed.report.score, 67);
});

test('presscart nda exits with code 3 (human_action_required) and direct marketplace URL', async () => {
  const res = await runCli(['nda', '--json']);
  assert.equal(res.exitCode, EXIT_HUMAN_ACTION_REQUIRED);
  const parsed = JSON.parse(res.output);
  assert.equal(parsed.nda_url, PRESSCART_NDA_URL);
  assert.equal(parsed.action_required, 'accept_client_nda');
});

test('bin/presscart.mjs executes cleanly when invoked through a symlink (npx / npm link)', () => {
  const dir = mkdtempSync(join(tmpdir(), 'presscart-cli-symlink-'));
  const linkPath = join(dir, 'presscart');
  try {
    symlinkSync(fileURLToPath(new URL('./presscart.mjs', import.meta.url)), linkPath);
    const stdout = execFileSync(process.execPath, [linkPath, '--help', '--json'], {
      encoding: 'utf8',
    });
    const parsed = JSON.parse(stdout);
    assert.equal(parsed.name, 'presscart');
    assert.equal(parsed.exit_codes['3'], 'human_action_required');
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});
