from decimal import Decimal

import pytest

from app.services.deposit import parse_amount
from test_sessions import client, create, settings


@pytest.mark.parametrize(("utterance", "amount"), [
    ("Mujhe paanch hazaar rupaye jama karne hain.", "5000"),
    ("500 not 5000", "500"),
    ("Not 500, 5000", "5000"),
    ("5000 nahi 500", "500"),
    ("Five thousand rupees", "5000"),
    ("Paanch hazaar rupaye", "5000"),
    ("Paanch hazaar", "5000"),
    ("500 nahi 5000", "5000"),
    ("Do hazaar paanch sau", "2500"),
    ("मुझे पाँच हज़ार रुपये जमा करने हैं।", "5000"),
    ("₹1,23,456.05", "123456.05"),
    ("Amount paanch hazaar nahi, chhe hazaar hai.", "6000"),
])
def test_amount(utterance, amount):
    assert parse_amount(utterance) == Decimal(amount)


@pytest.mark.parametrize("utterance", [
    "not 500 5000", "500 not 600 or 700", "500 or 5000", "maybe 500", "5 hazaar 6 hazaar", "100,00", "0",
    "-500", "500.001", "10000000", "5-6 thousand", "5 000", "50000000000000000000000000",
])
def test_unsafe_amounts(utterance):
    assert parse_amount(utterance) is None


def test_deposit_flow(client):
    session, headers = create(client)
    base = f"/api/sessions/{session['session_id']}"

    def message(text):
        response = client.post(f"{base}/message", headers=headers, json={"message": text})
        assert response.status_code == 200
        return response.json()

    def action(**data):
        return client.post(f"{base}/action", headers=headers, json=data)

    assert session["missing_fields"] == ["amount", "account_holder", "account_number"]
    assert message("Mujhe paanch hazaar rupaye jama karne hain")["fields"]["amount"] == "5000.00"
    assert message("Asha Demo")["current_step"] == "account_number"
    assert message("1234567890")["fields"]["account_number"] is None
    assert message("9999001234")["fields"]["account_number"] == "••••1234"
    assert "9999001234" not in client.get(base, headers=headers).text
    assert client.get(f"{base}/review", headers=headers).json()["account_number"] == "9999001234"
    assert message("Amount paanch hazaar nahi, chhe hazaar hai.")["fields"]["amount"] == "6000.00"
    assert message("500 or 5000")["state"] == "COLLECTING"
    assert action(action="CONFIRM").status_code == 409
    review = action(action="CORRECT", field="amount", value="6000").json()
    assert review["requires_confirmation"]
    assert action(action="CONFIRM", review_revision=review["review_revision"]).json()["state"] == "COMPLETED"
    assert action(action="CORRECT", field="amount", value="9000").status_code == 409


def test_named_fields_and_confidential_input(client, settings, caplog):
    session, headers = create(client)
    base = f"/api/sessions/{session['session_id']}"
    warning = client.post(f"{base}/message", headers=headers, json={"message": "My OTP is 762914"})
    assert "OTP" in warning.json()["assistant_message"]
    assert "762914" not in warning.text
    assert "762914" not in caplog.text
    assert b"762914" not in settings.database_path.read_bytes()
    assert client.post(f"{base}/action", headers=headers, json={"action": "REPEAT", "value": "42"}).status_code == 422
    assert client.post(f"{base}/message", headers=headers, json={"message": "name: <script>alert(1)</script>"}).json()["fields"]["account_holder"] is None
