from test_sessions import client, create, settings


def test_passbook_navigation_and_assistance(client):
    response = client.post("/api/sessions", json={
        "language": "en", "message": "Passbook update karni hai.",
    })
    assert response.status_code == 201
    session = response.json()
    assert session["current_step"] == "intro"
    assert session["simulation"] is True
    assert "fictional" in session["assistant_message"]
    headers = {"Authorization": f"Bearer {session['session_token']}"}
    base = f"/api/sessions/{session['session_id']}"

    def action(name):
        return client.post(f"{base}/action", headers=headers, json={"action": name})

    assert action("BACK").status_code == 409
    assert action("CONFIRM").status_code == 409
    assert action("NEXT").json()["current_step"] == "practice"
    instruction = action("MACHINE_ERROR").json()
    assert instruction["current_step"] == "staff_help"
    assert "bank staff" in instruction["assistant_message"]
    assert action("REPEAT").json() == instruction
    assert client.get(base, headers=headers).json() == instruction
    assert action("NEXT").status_code == 409
    assert action("BACK").json()["current_step"] == "practice"
    assert action("BACK").json()["current_step"] == "intro"
    for step, command in (("practice", "Aage"), ("result", "आगे बढ़ो")):
        result = client.post(f"{base}/message", headers=headers, json={"message": command})
        assert result.json()["current_step"] == step
    assert action("NEXT").json()["state"] == "COMPLETED"
    assert action("MACHINE_ERROR").status_code == 409
    assert client.post(f"/api/forms/{session['session_id']}/generate", headers=headers).status_code == 409


def test_passbook_cancel_after_error(client):
    session, headers = create(client, workflow_id="passbook-update-demo")
    base = f"/api/sessions/{session['session_id']}"
    assert client.post(f"{base}/message", headers=headers, json={"message": "मशीन खराब है।"}).json()["current_step"] == "staff_help"
    assert client.post(f"{base}/message", headers=headers, json={"message": "Cancel karo"}).json()["state"] == "CANCELLED"
