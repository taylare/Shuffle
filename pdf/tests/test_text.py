import pymupdf
from conftest import open_pdf


def invoice():
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_text((72, 100), "Invoice for Valerie", fontname="tibo", fontsize=18, color=(0.8, 0, 0))
    page.insert_text((72, 124), "Due 1 March", fontsize=12)
    page.insert_text((400, 124), "$120.00", fontsize=12)
    return pdf.tobytes()


def test_replaces_one_line_and_keeps_its_neighbours(client):
    document = client.post("/documents", content=invoice()).json()
    url = f"/documents/{document['id']}/pages/0/lines"
    lines = client.get(url).json()
    assert [line["text"] for line in lines] == ["Invoice for Valerie", "Due 1 March", "$120.00"]

    client.put(url, json={"line": 0, "text": "Invoice for Joseph"})

    data = client.post(f"/documents/{document['id']}/export", json={"pages": [{"page": 0}]}).content
    words = open_pdf(data)[0].get_text()
    assert "Joseph" in words and "Valerie" not in words
    assert "Due 1 March" in words and "$120.00" in words
    title = next(s for b in open_pdf(data)[0].get_text("dict")["blocks"] for l in b["lines"] for s in l["spans"]
                 if "Joseph" in s["text"])
    assert round(title["size"]) == 18 and title["color"] == 0xCC0000


def test_long_wording_is_shrunk_to_fit(client):
    document = client.post("/documents", content=invoice()).json()
    url = f"/documents/{document['id']}/pages/0/lines"

    client.put(url, json={"line": 1, "text": "Due on the first Monday of March unless we agree on another date in writing"})

    edited = next(line for line in client.get(url).json() if line["text"].startswith("Due on"))
    assert edited["left"] + edited["width"] < 400 / 595 + 0.01
