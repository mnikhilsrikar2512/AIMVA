import json

from app.site_talk import phone_in

from .test_sites_leads import make_site


def test_phone_in_finds_spoken_and_typed_numbers():
    assert phone_in("call me on 98123 45678 please") == "9812345678"
    assert phone_in("+91-98123-45678") == "+919812345678"
    assert phone_in("I want 2 rooms for 3 days") == ""


def test_number_in_talk_chat_becomes_a_lead(auth_client, client):
    s = make_site(auth_client)
    auth_client.post(f"/api/sites/{s['id']}/deploy", json={"target": "aimva"})
    hist = [{"who": "me", "text": "Is the site visit free?"}, {"who": "ai", "text": "Yes it is."}]
    r = client.post(f"/api/public/talk/{s['slug']}", content=json.dumps({"text": "my number is 98123 45678", "history": hist}))
    assert r.status_code == 200 and "reach you" in r.json()["answer"]
    leads = auth_client.get("/api/leads").json()
    assert len(leads) == 1 and leads[0]["phone"] == "9812345678" and leads[0]["source"] == "website"
    assert "site visit free" in leads[0]["message"]
    client.post(f"/api/public/talk/{s['slug']}", content=json.dumps({"text": "again 98123 45678"}))
    assert len(auth_client.get("/api/leads").json()) == 1  # same number: merged, not duplicated
