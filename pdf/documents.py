"""Holds each person's working PDF for a short while, with a few steps of undo."""
import shutil
import tempfile
import time
import uuid
from pathlib import Path

import pymupdf

# Limits that keep a small server comfortable
MAX_PAGES = 200
MAX_BYTES = 40 * 1024 * 1024
MAX_DOCUMENTS = 100
MAX_UNDO = 10
LIFETIME_SECONDS = 60 * 60

ROOT = Path(tempfile.gettempdir()) / "shuffle-documents"


class DocumentError(Exception):
    """A problem that is safe to explain to the person using the app."""

    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def remove_expired():
    """Delete anything nobody has touched for an hour."""
    ROOT.mkdir(parents=True, exist_ok=True)
    cutoff = time.time() - LIFETIME_SECONDS
    for folder in ROOT.iterdir():
        if folder.stat().st_mtime < cutoff:
            shutil.rmtree(folder, ignore_errors=True)


def folder_for(document_id):
    # Only ids this service made are accepted, so a request cannot point elsewhere
    if len(document_id) != 32 or not all(letter in "0123456789abcdef" for letter in document_id):
        raise DocumentError("That document is gone.", 404)
    folder = ROOT / document_id
    if not folder.is_dir():
        raise DocumentError("That document is gone. Files are deleted after an hour.", 404)
    return folder


def versions(folder):
    return sorted(folder.glob("*.pdf"), key=lambda path: int(path.stem))


def open_latest(document_id):
    folder = folder_for(document_id)
    folder.touch()
    return pymupdf.open(versions(folder)[-1])


def save_version(document_id, pdf):
    """Keep the new state, forgetting the oldest once there are too many."""
    folder = folder_for(document_id)
    if pdf.page_count > MAX_PAGES:
        raise DocumentError(f"Keep it to {MAX_PAGES} pages or fewer.")
    data = pdf.tobytes(garbage=3, deflate=True)
    if len(data) > MAX_BYTES:
        raise DocumentError("That would make the document too large.", 413)
    existing = versions(folder)
    (folder / f"{int(existing[-1].stem) + 1 if existing else 0}.pdf").write_bytes(data)
    for old in versions(folder)[:-MAX_UNDO]:
        old.unlink()


def create(pdf):
    remove_expired()
    if len(list(ROOT.iterdir())) >= MAX_DOCUMENTS:
        raise DocumentError("Too many documents are open right now. Try again shortly.", 503)
    document_id = uuid.uuid4().hex
    (ROOT / document_id).mkdir()
    try:
        save_version(document_id, pdf)
    except DocumentError:
        delete(document_id)
        raise
    return document_id


def undo(document_id):
    existing = versions(folder_for(document_id))
    if len(existing) < 2:
        raise DocumentError("There is nothing to undo.")
    existing[-1].unlink()


def delete(document_id):
    shutil.rmtree(folder_for(document_id), ignore_errors=True)
