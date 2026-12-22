import io

from conftest import make_pdf, open_pdf
from PIL import Image


def upload(client, data):
    return client.post("/documents", content=data).json()


def test_merge_reorder_rotate_and_delete(client):
    document = upload(client, make_pdf("one", "two", "three"))
    merged = client.post(f"/documents/{document['id']}/files", content=make_pdf("four")).json()
    assert len(merged["pages"]) == 4

    response = client.post(
        f"/documents/{document['id']}/export",
        json={"pages": [{"page": 3}, {"page": 0, "rotate": 90}], "page_numbers": True, "watermark": "DRAFT"},
    )

    result = open_pdf(response.content)
    assert [page.get_text().split()[0] for page in result] == ["four", "one"]
    assert result[1].rotation == 90
    assert "2 of 2" in result[1].get_text()
    assert "DRAFT" in result[0].get_text()


def test_compression_makes_a_photo_smaller(client):
    photo = io.BytesIO()
    Image.effect_noise((1800, 1200), 40).convert("RGB").save(photo, "PNG")
    document = upload(client, photo.getvalue())

    export = lambda level: client.post(
        f"/documents/{document['id']}/export", json={"pages": [{"page": 0}], "compression": level}
    ).content

    assert len(export("strong")) < len(export(None)) * 0.7


def test_undo_and_delete(client):
    document = upload(client, make_pdf("one"))
    client.post(f"/documents/{document['id']}/files", content=make_pdf("two"))

    assert len(client.post(f"/documents/{document['id']}/undo").json()["pages"]) == 1
    client.delete(f"/documents/{document['id']}")
    assert client.get(f"/documents/{document['id']}/pages/0.png").status_code == 404


def test_refuses_other_files(client):
    assert client.post("/documents", content=b"hello").status_code == 415
