import base64
import json

import httpx
import pytest

from app import gemini
from app.models import Shop
from app.offers import build_draft

SHOP = Shop(name="Le Jardin", category="Café", city="Sousse")


@pytest.fixture(autouse=True)
def fake_key(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-only")
    monkeypatch.delenv("GEMINI_MODEL", raising=False)


def response(data):
    request = httpx.Request("POST", "https://example.org")
    return httpx.Response(200, request=request, json=data)


def test_model_cannot_rewrite_source(monkeypatch):
    actual = "Café à 4 DT"
    generated = build_draft(SHOP, "Café à 10 DT")
    answer = {"transcript": "Café à 10 DT", "offer": generated.offer.model_dump(),
              "posts": generated.posts.model_dump()}

    def post(url, **kwargs):
        assert url.endswith("/gemini-3.1-flash-lite:generateContent")
        assert "test-only" not in url
        assert kwargs["headers"]["x-goog-api-key"] == "test-only"
        config = kwargs["json"]["generationConfig"]
        assert config["responseMimeType"] == "application/json"
        assert "offer" in config["responseJsonSchema"]["properties"]
        return response({
            "candidates": [{"content": {"parts": [{"text": json.dumps(answer)}]}}],
            "usageMetadata": {"promptTokenCount": 1000, "candidatesTokenCount": 300, "thoughtsTokenCount": 100},
        })

    monkeypatch.setattr(httpx, "post", post)
    original, candidate, usage = gemini.generate(SHOP, actual)
    assert original == actual
    assert usage == {"input_tokens": 1000, "output_tokens": 400, "cost_usd": 0.00085}
    assert build_draft(SHOP, original, candidate).offer.price == 4


def test_inline_media_transcript_and_audio_price(monkeypatch):
    monkeypatch.setenv("GEMINI_MODEL", "custom")
    transcript = "Café à 3 dinars"
    candidate = build_draft(SHOP, transcript)
    result = {"transcript": transcript, "offer": candidate.offer.model_dump(), "posts": candidate.posts.model_dump()}

    def post(url, **kwargs):
        assert url.endswith("/custom:generateContent")
        media = kwargs["json"]["contents"][0]["parts"][1]["inlineData"]
        assert media["mimeType"] == "audio/wav"
        assert base64.b64decode(media["data"]) == b"sample"
        return response({
            "candidates": [{"content": {"parts": [{"text": json.dumps(result)}]}}],
            "usageMetadata": {
                "promptTokenCount": 1000,
                "promptTokensDetails": [{"modality": "AUDIO", "tokenCount": 800}],
            },
        })

    monkeypatch.setattr(httpx, "post", post)
    original, draft, usage = gemini.generate(SHOP, "Sur place", b"sample", "audio/wav")
    assert original == "Sur place\n" + transcript
    assert draft.offer.price == 3
    assert usage["cost_usd"] == 0.00045


@pytest.mark.parametrize("reply", [{}, {"candidates": []}, {"candidates": [{"content": {"parts": []}}]}])
def test_missing_or_malformed_result(reply, monkeypatch):
    monkeypatch.setattr(httpx, "post", lambda *a, **kw: response(reply))
    with pytest.raises(RuntimeError, match="incomplète"):
        gemini.generate(SHOP, "Café")


def test_timeout_does_not_leak_provider_details(monkeypatch):
    def timeout(*args, **kwargs):
        raise httpx.ReadTimeout("test-only")

    monkeypatch.setattr(httpx, "post", timeout)
    with pytest.raises(RuntimeError) as exc:
        gemini.generate(SHOP, "Café")
    assert "test-only" not in str(exc.value)


def test_no_key_no_request(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY")
    monkeypatch.setattr(httpx, "post", lambda *a, **kw: pytest.fail("Unexpected API call"))
    with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
        gemini.generate(SHOP, "Café")
