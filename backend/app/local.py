"""Extraction locale de fragments, sans envoyer les demandes à un fournisseur."""
import hashlib
import json
from functools import lru_cache
from importlib.util import find_spec
from pathlib import Path
from threading import Lock
from urllib.request import urlretrieve

from .models import Draft, Shop

MODEL = "qwen2.5-1.5b-instruct-q4_k_m.gguf"
WEIGHTS = Path(__file__).parents[1] / ".models" / MODEL
URL = "https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/" + MODEL
SHA256 = "6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e"
PROMPT = Path(__file__).parent / "prompts/local.txt"
lock = Lock()


def available():
    return WEIGHTS.is_file() and find_spec("llama_cpp") is not None


@lru_cache(maxsize=1)
def load():
    try:
        from llama_cpp import Llama
        return Llama(model_path=str(WEIGHTS), n_ctx=2048, n_threads=5,
                     chat_format="chatml", verbose=False, seed=42)
    except (OSError, ImportError, RuntimeError, ValueError) as exc:
        raise RuntimeError("Qwen indisponible. Vérifiez les poids et la version de llama-cpp-python.") from exc


def close():
    if load.cache_info().currsize:
        load().close()
        load.cache_clear()


def generate(shop: Shop, text: str):
    from .offers import compose, extract
    if not available():
        raise RuntimeError("Le modèle Qwen n’est pas installé.")
    schema = {
        "type": "object",
        "properties": {
            "products": {"type": "array", "items": {"type": "string"}, "maxItems": 6},
            "conditions": {"type": ["string", "null"]},
        },
        "required": ["products", "conditions"],
    }
    with lock:  # Un seul contexte llama.cpp partagé entre les requêtes locales.
        response = load().create_chat_completion(
            messages=[{"role": "system", "content": PROMPT.read_text(encoding="utf-8")},
                      {"role": "user", "content": text[:1200]}],
            temperature=0, max_tokens=160,
            response_format={"type": "json_object", "schema": schema},
        )
    try:
        spans = json.loads(response["choices"][0]["message"]["content"])
    except (ValueError, KeyError, TypeError) as exc:
        raise RuntimeError("Réponse locale incomplète. Raccourcissez le texte.") from exc
    facts = extract(text)
    products = [p.strip() for p in spans["products"] if p.strip() and len(p) <= 160
                and p.casefold() in text.casefold()]
    if products:
        facts.products = products
    condition = spans.get("conditions")
    if not facts.conditions and condition and len(condition) <= 240 and condition.casefold() in text.casefold():
        facts.conditions = condition
    counts = response["usage"]
    return Draft(offer=facts, posts=compose(shop, facts)), {
        "input_tokens": counts["prompt_tokens"], "output_tokens": counts["completion_tokens"],
        "cost_usd": 0,
    }


def download():
    WEIGHTS.parent.mkdir(parents=True, exist_ok=True)
    partial = WEIGHTS.with_suffix(".gguf.part")
    print("Téléchargement de Qwen2.5 1.5B (1,12 Go)…")
    urlretrieve(URL, partial)
    with partial.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != SHA256:
            raise RuntimeError("Somme de contrôle incorrecte.")
    partial.replace(WEIGHTS)


if __name__ == "__main__" and not WEIGHTS.exists():
    download()
