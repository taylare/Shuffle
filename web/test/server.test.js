'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const http = require('node:http');
const { createApp } = require('../server');

test('requests are passed to the PDF service, and its absence is explained', async (t) => {
  const seen = [];
  const service = http.createServer((request, response) => {
    seen.push(`${request.method} ${request.url}`);
    response.writeHead(200, { 'Content-Type': 'application/json' }).end('{"ok":true}');
  });
  await new Promise((resolve) => service.listen(0, resolve));
  const server = createApp({ pdfUrl: `http://127.0.0.1:${service.address().port}` }).listen(0);
  t.after(() => server.close());
  const base = `http://127.0.0.1:${server.address().port}/api`;

  const reply = await fetch(`${base}/documents`, { method: 'POST', body: '%PDF' });
  assert.deepEqual(await reply.json(), { ok: true });
  assert.equal(reply.headers.get('cache-control'), 'no-store');
  assert.deepEqual(seen, ['POST /documents']);

  await new Promise((resolve) => service.close(resolve));
  service.closeAllConnections();
  assert.equal((await fetch(`${base}/documents`, { method: 'POST' })).status, 502);
});
