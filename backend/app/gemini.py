"""Optional Gemini adapter. The caller validates the proposal against the source."""

import base64
import json
import os
import re
from pathlib import Path

import httpx

from .models import Draft, Model, Offer, Posts, Shop

DEFAULT_MODEL = "gemini-3.1-flash-lite"
PROMPT = Path(__file__).parent / "prompts" / "gemini-v1.txt"


class GeminiResult(Model):
    transcript: str
    offer: Offer
    posts: Posts


def _usage(metadata: dict, mime: str | None) -> dict:
    """Standard 3.1 Flash-Lite equivalent in USD, including thinking tokens."""
    inputs = int(metadata.get("promptTokenCount", 0))
    outputs = int(metadata.get("candidatesTokenCount", 0)) + int(metadata.get("thoughtsTokenCount", 0))
    audio = 0
    if mime and mime.startswith("audio/"):
        parts = metadata.get("promptTokensDetails", [])
        audio = sum(int(p["tokenCount"]) for p in parts if p.get("modality") == "AUDIO") if parts else inputs
    cost = ((inputs - audio) * 0.25 + audio * 0.50 + outputs * 1.50) / 1_000_000
    return {"input_tokens": inputs, "output_tokens": outputs, "cost_usd": round(cost, 9)}


def generate(
    shop: Shop, text: str, media: bytes | None = None, mime: str | None = None,
) -> tuple[str, Draft, dict]:
    key = os.getenv("GEMINI_API_KEY", "").strip()
    model = os.getenv("GEMINI_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL
    if not key or not re.fullmatch(r"[a-zA-Z0-9_.-]+", model):
        raise RuntimeError("Vérifiez GEMINI_API_KEY et GEMINI_MODEL.")

    source = {"shop": shop.model_dump(), "text": text}
    parts = [{"text": json.dumps(source, ensure_ascii=False)}]
    if media is not None:
        if not media or not mime or not mime.startswith(("image/", "audio/")):
            raise RuntimeError("Média vide ou format non pris en charge.")
        encoded = base64.b64encode(media).decode("ascii")
        parts.append({"inlineData": {"mimeType": mime, "data": encoded}})

    payload = {
        "systemInstruction": {"parts": [{"text": PROMPT.read_text(encoding="utf-8")}]},
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "responseJsonSchema": GeminiResult.model_json_schema(),
            "maxOutputTokens": 2500,
        },
    }
    try:
        response = httpx.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            headers={"x-goog-api-key": key}, json=payload, timeout=25,
        )
        response.raise_for_status()
        data = response.json()
        content = data["candidates"][0]["content"]["parts"]
        raw = "".join(p.get("text", "") for p in content if not p.get("thought"))
        result = GeminiResult.model_validate_json(raw)
        usage = _usage(data.get("usageMetadata", {}), mime)
    except httpx.HTTPError:
        raise RuntimeError("Gemini indisponible. Vérifiez la connexion, la clé et le quota.") from None
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        raise RuntimeError("Réponse Gemini illisible ou incomplète.") from None

    # Text supplied by the merchant is authoritative, even if Gemini rewrites it.
    original = text
    if media is not None:
        if not result.transcript:
            raise RuntimeError("Aucun texte reconnu dans le média.")
        original = "\n".join(filter(None, [text.strip(), result.transcript]))
    return original, Draft(offer=result.offer, posts=result.posts), usage
