import io

import pymupdf
import pytest
from fastapi.testclient import TestClient

import documents
from main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(documents, "ROOT", tmp_path)
    return TestClient(app)


def make_pdf(*texts):
    """A PDF with one line of text on each page."""
    pdf = pymupdf.open()
    for text in texts:
        pdf.new_page().insert_text((72, 100), text, fontsize=16)
    return pdf.tobytes()


def open_pdf(data):
    return pymupdf.open(stream=io.BytesIO(data), filetype="pdf")
