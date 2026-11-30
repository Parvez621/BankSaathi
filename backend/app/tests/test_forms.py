from decimal import Decimal
from io import BytesIO

from pypdf import PdfReader

from app.services.deposit_pdf import amount_words
from test_sessions import client, create, settings


def test_confirmed_deposit_pdf_and_isolation(client):
    opening = client.post("/api/sessions", json={
        "language": "hi", "message": "Mujhe paanch hazaar rupaye jama karne hain.",
    })
    assert opening.status_code == 201
    session = opening.json()
    assert session["workflow_id"] == "deposit-slip-demo"
    assert session["fields"]["amount"] == "5000.00"
    headers = {"Authorization": f"Bearer {session['session_token']}"}
    _, foreign = create(client)
    base = f"/api/sessions/{session['session_id']}"
    pdf_url = f"/api/forms/{session['session_id']}/generate"
    assert client.post(pdf_url, headers=headers).status_code == 409
    for text in (
        "My name is Asha Demo",
        "खाता नंबर ९ ९ ९ ९ ० ० १ २ ३ ४।",
        "Amount paanch hazaar nahi, chhe hazaar hai.",
    ):
        result = client.post(f"{base}/message", headers=headers, json={"message": text})
        assert result.status_code == 200
    assert result.json()["requires_confirmation"]
    assert client.post(pdf_url, headers=headers).status_code == 409
    assert client.post(f"{base}/action", headers=headers, json={"action": "CONFIRM", "review_revision": result.json()["review_revision"]}).status_code == 200
    assert client.get(base, headers=foreign).status_code == 404
    assert client.post(pdf_url).status_code == 401
    assert client.post(pdf_url, headers=foreign).status_code == 404
    assert client.get(f"{base}/review", headers=foreign).status_code == 404
    assert client.post(pdf_url, headers=headers, json={"amount": "8000"}).status_code == 422
    assert client.post("/api/forms/%2e%2e%2fexample/generate", headers=headers).status_code == 404

    response = client.post(pdf_url, headers=headers)
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"] == 'attachment; filename="banksaathi-deposit-slip.pdf"'
    assert response.headers["cache-control"] == "no-store"
    reader = PdfReader(BytesIO(response.content))
    assert len(reader.pages) == 1
    assert reader.get_fields() is None
    text = reader.pages[0].extract_text()
    for expected in ("Asha Demo", "9999001234", "INR 6,000.00", "Six thousand rupees only", "Illustrative prototype"):
        assert expected in text
    assert "5,000" not in text


def test_amount_words_use_indian_units_and_paise():
    assert amount_words(Decimal("100001.05")) == "One lakh and one rupees and five paise only"
