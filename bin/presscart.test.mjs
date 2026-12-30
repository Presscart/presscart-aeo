import test from 'node:test';
import assert from 'node:assert/strict';
import {
  EXIT_HUMAN_ACTION_REQUIRED,
  EXIT_OK,
  EXIT_USAGE,
  PRESSCART_MCP_URL,
  PRESSCART_NDA_URL,
  runCli,
} from './presscart.mjs';

test('presscart mcp add returns 1-line install command for claude and cursor deeplink', async () => {
  const claude = await runCli(['mcp', 'add', '--client', 'claude', '--json']);
  assert.equal(claude.exitCode, EXIT_OK);
  const parsed = JSON.parse(claude.output);
  assert.equal(parsed.command, `claude mcp add --transport http presscart ${PRESSCART_MCP_URL}`);

  const cursor = await runCli(['mcp', 'add', '--client', 'cursor', '--json']);
  assert.equal(cursor.exitCode, EXIT_OK);
  assert.match(JSON.parse(cursor.output).deeplink, /^cursor:\/\/anysphere\.cursor-deeplink\/mcp\/install/);
});

test('presscart check validates domain and returns structured JSON for agents', async () => {
  const invalid = await runCli(['check', 'not a domain', '--json']);
  assert.equal(invalid.exitCode, EXIT_USAGE);

  const ok = await runCli(['check', 'https://stripe.com', '--json'], {
    fetch: async () =>
      new Response(JSON.stringify({ score: 67, grade: 'C' }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }),
  });
  assert.equal(ok.exitCode, EXIT_OK);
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
