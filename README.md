# Shuffle

A PDF editor that runs in the browser, on your own server.

- Drag pages to reorder them, turn them, remove them, or download just the ticked ones
- Merge several PDFs, and turn JPG or PNG photos into pages
- Change the wording of a line, keeping its size and colour
- Draw a signature and place it on a page
- Add a watermark or page numbers, and compress the finished file

## How it works

- `pdf/`: Python (FastAPI and PyMuPDF) does all the work on the documents.
- `web/`: Node (Express) serves the editor and passes requests to the Python service.

A working copy of each document is kept in a temporary folder, with a few steps of undo.
It is deleted after an hour without use, or straight away with "Delete and start over".
There are no accounts: each document has a long random id.

## What text editing can and cannot do

Editing works one line at a time. Longer wording is shrunk to fit rather than pushing other text down.
The document's own font is reused when the file holds every letter needed, otherwise a close built-in one is used.
Scanned pages are pictures, so their words cannot be edited.

## Run it locally

In one terminal:

```bash
cd pdf && python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt && uvicorn main:app --port 8400
```

And in another:

```bash
cd web && npm install && npm start
```

Open http://127.0.0.1:3400

## Tests

```bash
cd pdf && pytest
cd web && npm test
```

## Licence

AGPL-3.0, because it is built on PyMuPDF. See [LICENSE](LICENSE).
