"""Exercise the real HTTP routes with a fresh SQLite database and no AI service."""

import json

import pytest
from fastapi.testclient import TestClient

from app.main import app


SHOP = {"name": "Café du Parc 17", "category": "Café", "city": "Sousse"}
OFFER = "Café à 4 DT du 04/01/2027 au 08/01/2027, sur place uniquement"
FORM = {"shop": json.dumps(SHOP), "engine": "rules", "text": OFFER}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.sqlite3"))
    monkeypatch.setenv("ENGINE", "rules")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with TestClient(app) as api:
        yield api


def generate(client, **changes):
    response = client.post("/api/generate", data={**FORM, **changes})
    assert response.status_code == 200, response.text
    return response.json()


def submission(record):
    return {
        "revision": record["revision"],
        "offer": record["draft"]["offer"],
        "posts": record["draft"]["posts"],
    }


def test_evaluation_does_not_touch_history(client):
    assert client.get("/api/health").json()["engine"] == "rules"
    existing = generate(client)
    result = generate(client, persist="false", text="Promo sur les cahiers")
    assert result["id"] is None
    assert result["engine"] == "rules"
    assert result["draft"]["offer"]["price"] is None
    assert {"price", "conditions", "start_date", "end_date"} <= set(result["draft"]["missing"])
    assert client.get("/api/offers").json() == [existing]


def test_edit_recompose_and_approve_preserve_both_versions(client):
    original = generate(client)
    assert original["approved_at"] is None
    assert original["generated"] == original["draft"]
    assert original["draft"]["offer"]["price"] == 4
    path = f"/api/offers/{original['id']}"
    updated = {**original["draft"]["offer"], "price": 5.5}
    composed = client.post("/api/compose", json={"shop": SHOP, "offer": updated}).json()
    assert set(composed["posts"]) == {"fr", "ar", "derja"}
    assert all("5.5" in text for text in composed["posts"].values())
    assert not composed["warnings"]

    edit = {"revision": original["revision"], "offer": updated, "posts": composed["posts"]}
    saved = client.put(path, json=edit).json()
    assert saved["revision"] == original["revision"] + 1
    assert saved["approved_at"] is None

    # A second tab cannot overwrite or approve the stale version.
    stale = {**submission(original), "acknowledge": True}
    assert client.put(path, json=stale).status_code == 409
    assert client.post(path + "/approve", json=stale).status_code == 409

    approval = {**submission(saved), "acknowledge": True}
    response = client.post(path + "/approve", json=approval)
    assert response.status_code == 200, response.text
    approved = response.json()
    assert approved["approved_at"]
    assert approved["generated"] == original["draft"]
    assert approved["draft"] == composed

    # Even the latest revision is now locked.
    latest = {**submission(approved), "acknowledge": True}
    assert client.put(path, json=latest).status_code == 409
    assert client.post(path + "/approve", json=latest).status_code == 409
    assert client.get("/api/offers").json() == [approved]


def test_recheck_every_language_and_require_explicit_consent(client):
    record = generate(client)
    path = f"/api/offers/{record['id']}/approve"
    assert client.post(path, json=submission(record)).status_code == 422
    body = {**submission(record), "acknowledge": True}
    claims = {"fr": "Le moins cher de Tunisie", "ar": "أرخص قهوة في تونس", "derja": "بـ 33 DT"}
    for lang, claim in claims.items():
        posts = {**body["posts"], lang: body["posts"][lang] + " " + claim}
        assert client.post(path, json={**body, "posts": posts}).status_code == 422
    assert client.get("/api/offers").json() == [record]


def test_misleading_source_and_missing_dates_stay_in_review(client):
    record = generate(client, text="Café gratuit à partir de 30 DT d'achat")
    assert record["draft"]["misleading"] is True
    assert record["draft"]["warnings"]
    assert record["draft"]["offer"]["price"] is None
    request = {**submission(record), "acknowledge": True}
    response = client.post(f"/api/offers/{record['id']}/approve", json=request)
    assert response.status_code == 422
    assert client.get("/api/offers").json() == [record]


@pytest.mark.parametrize("change", [
    pytest.param({"price": -1}, id="negative-price"),
    pytest.param({"price": 1.1234}, id="fractional-millime"),
    pytest.param({"price": None}, id="no-price-or-discount"),
    pytest.param({"title": ""}, id="empty-title"),
    pytest.param({"title": "Café à 8 DT"}, id="wrong-title-price"),
    pytest.param({"title": "Café le 01/01/2028"}, id="wrong-title-date"),
    pytest.param({"products": []}, id="no-products"),
    pytest.param({"end_date": "2027-02-30"}, id="invalid-calendar-day"),
    pytest.param({"end_date": "2027-01-01"}, id="reversed-date-range"),
])
def test_invalid_offer_cannot_be_approved(client, change):
    record = generate(client)
    body = {**submission(record), "acknowledge": True}
    body["offer"] = {**body["offer"], **change}
    assert client.post(f"/api/offers/{record['id']}/approve", json=body).status_code == 422
    assert client.get("/api/offers").json() == [record]


def test_invalid_form_or_media_never_creates_a_record(client):
    for change in ({"shop": "invalid"}, {"shop": "{}"}, {"text": "  "}, {"engine": "unknown"}):
        response = client.post("/api/generate", data={**FORM, **change})
        assert response.status_code == 422
    for mime, status in [("text/plain", 415), ("image/png", 400)]:
        files = {"file": ("bad.png", b"not a picture", mime)}
        assert client.post("/api/generate", data=FORM, files=files).status_code == status
    assert client.get("/api/offers").json() == []
