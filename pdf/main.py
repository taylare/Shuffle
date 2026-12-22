"""The PDF service. Only the Node app talks to it."""
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

import documents
import operations
import text
from documents import DocumentError

MAX_UPLOAD = 20 * 1024 * 1024

# Every route is async on purpose: the PDF library must only be used by one request at a time
app = FastAPI()


class PageChoice(BaseModel):
    page: int = Field(ge=0)
    rotate: Literal[0, 90, 180, 270] = 0


class Export(BaseModel):
    pages: list[PageChoice] = Field(min_length=1, max_length=documents.MAX_PAGES)
    watermark: str = Field(default="", max_length=40)
    page_numbers: bool = False
    compression: Literal["light", "medium", "strong"] | None = None


class Picture(BaseModel):
    image: str = Field(max_length=2_000_000)
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)
    width: float = Field(gt=0.02, le=1)


class NewText(BaseModel):
    line: int = Field(ge=0)
    text: str = Field(max_length=500)


@app.exception_handler(DocumentError)
async def explain(request, error):
    return JSONResponse({"error": str(error)}, status_code=error.status)


async def upload_body(request):
    data = await request.body()
    if not data or len(data) > MAX_UPLOAD:
        raise DocumentError("Files must be under 20 MB.", 413)
    return data


def describe(document_id):
    """The page sizes the browser needs to lay the document out."""
    with documents.open_latest(document_id) as pdf:
        pages = [{"width": page.rect.width, "height": page.rect.height} for page in pdf]
    folder = documents.folder_for(document_id)
    latest = documents.versions(folder)
    return {"id": document_id, "pages": pages, "version": int(latest[-1].stem), "canUndo": len(latest) > 1,
            "bytes": latest[-1].stat().st_size}


def check_page(pdf, number):
    if not 0 <= number < pdf.page_count:
        raise DocumentError("That page does not exist.", 404)


@app.post("/documents")
async def new_document(request: Request):
    with operations.read_upload(await upload_body(request)) as pdf:
        return describe(documents.create(pdf))


@app.post("/documents/{document_id}/files")
async def add_file(document_id: str, request: Request):
    """Merge: the new file's pages go on the end."""
    data = await upload_body(request)
    with documents.open_latest(document_id) as pdf, operations.read_upload(data) as extra:
        pdf.insert_pdf(extra)
        documents.save_version(document_id, pdf)
    return describe(document_id)


@app.get("/documents/{document_id}/pages/{number}.png")
async def page_picture(document_id: str, number: int, width: int = 240):
    with documents.open_latest(document_id) as pdf:
        check_page(pdf, number)
        return Response(operations.render_page(pdf, number, max(80, min(width, 1400))), media_type="image/png")


@app.post("/documents/{document_id}/pages/{number}/picture")
async def place_picture(document_id: str, number: int, picture: Picture):
    with documents.open_latest(document_id) as pdf:
        check_page(pdf, number)
        operations.add_picture(pdf, number, picture.image, picture.x, picture.y, picture.width)
        documents.save_version(document_id, pdf)
    return describe(document_id)


@app.get("/documents/{document_id}/pages/{number}/lines")
async def page_lines(document_id: str, number: int):
    with documents.open_latest(document_id) as pdf:
        check_page(pdf, number)
        return text.list_lines(pdf[number])


@app.put("/documents/{document_id}/pages/{number}/lines")
async def edit_line(document_id: str, number: int, change: NewText):
    with documents.open_latest(document_id) as pdf:
        check_page(pdf, number)
        text.replace_line(pdf, pdf[number], change.line, change.text)
        documents.save_version(document_id, pdf)
    return describe(document_id)


@app.post("/documents/{document_id}/undo")
async def undo(document_id: str):
    documents.undo(document_id)
    return describe(document_id)


@app.post("/documents/{document_id}/export")
async def export(document_id: str, choices: Export):
    with documents.open_latest(document_id) as pdf:
        data = operations.build_export(
            pdf, [page.model_dump() for page in choices.pages], choices.watermark.strip(),
            choices.page_numbers, choices.compression,
        )
    return Response(data, media_type="application/pdf")


@app.delete("/documents/{document_id}")
async def forget(document_id: str):
    documents.delete(document_id)
    return {"deleted": True}
