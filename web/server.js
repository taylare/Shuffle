'use strict';

const path = require('node:path');
const express = require('express');

const PORT = Number(process.env.PORT || 3400);
const PDF_URL = process.env.PDF_URL || 'http://127.0.0.1:8400';

/** Serves the editor and passes its requests to the Python PDF service. */
function createApp({ pdfUrl = PDF_URL } = {}) {
  const app = express();
  app.use(express.static(path.join(__dirname, 'public')));
  app.get('/vendor/sortable.js', (request, response) => response.sendFile(require.resolve('sortablejs/Sortable.min.js')));

  app.use('/api', express.raw({ type: () => true, limit: '20mb' }), async (request, response) => {
    const hasBody = Buffer.isBuffer(request.body) && request.body.length > 0;
    const reply = await fetch(`${pdfUrl}${request.url}`, {
      method: request.method,
      headers: request.headers['content-type'] ? { 'Content-Type': request.headers['content-type'] } : {},
      body: hasBody ? request.body : undefined,
      signal: AbortSignal.timeout(90_000),
    });
    response.status(reply.status);
    response.type(reply.headers.get('content-type') || 'application/octet-stream');
    // People's documents should never be kept by a browser or a proxy
    response.set('Cache-Control', 'no-store');
    response.send(Buffer.from(await reply.arrayBuffer()));
  });

  // Every error leaves as JSON so the page can always show a sensible message
  app.use((error, request, response, next) => {
    if (response.headersSent) return next(error);
    const tooLarge = error.type === 'entity.too.large';
    response.status(tooLarge ? 413 : 502).json({
      error: tooLarge ? 'Files must be under 20 MB.' : 'The PDF service is not answering. Try again shortly.',
    });
  });

  return app;
}

if (require.main === module) {
  createApp().listen(PORT, '127.0.0.1', () => console.log(`Shuffle is on http://127.0.0.1:${PORT}`));
}

module.exports = { createApp };
