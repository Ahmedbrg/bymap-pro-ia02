"""API locale. Une génération est toujours un brouillon, jamais une publication."""
import os
from contextlib import asynccontextmanager
from io import BytesIO
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from fastapi import FastAPI, Form, HTTPException, UploadFile
from fastapi.staticfiles import StaticFiles
from PIL import Image
from pydantic import BaseModel, ValidationError

from . import gemini, local, storage
from .media import AUDIO_TYPES, IMAGE_TYPES, extract_text
from .models import Offer, Posts, Shop
from .offers import build_draft, compose, review

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")
MAX_BYTES = 8 * 1024 * 1024
Engine = Literal["auto", "rules", "local", "gemini"]


@asynccontextmanager
async def lifespan(app: FastAPI):
    storage.init()
    yield
    local.close()


app = FastAPI(title="ByMap Pro · Prototype", lifespan=lifespan)


def choose_engine(requested: str):
    engine = os.getenv("ENGINE", "auto") if requested == "auto" else requested
    if engine == "auto":
        if os.getenv("GEMINI_API_KEY", "").strip():
            return "gemini"
        return "local" if local.available() else "rules"
    if engine not in ("rules", "local", "gemini"):
        raise HTTPException(503, "Vérifiez ENGINE dans le fichier .env.")
    return engine


@app.get("/api/health")
def health():
    return {"engine": choose_engine("auto"), "local": local.available(),
            "gemini": bool(os.getenv("GEMINI_API_KEY", "").strip())}


def read_media(file: UploadFile):
    mime = (file.content_type or "").split(";")[0].lower()
    if mime not in IMAGE_TYPES and mime not in AUDIO_TYPES:
        raise HTTPException(415, "Choisissez une photo JPG, PNG, WebP ou un fichier audio.")
    data = file.file.read(MAX_BYTES + 1)
    if not data or len(data) > MAX_BYTES:
        raise HTTPException(413, "Le fichier doit faire entre 1 octet et 8 Mo.")
    if mime in IMAGE_TYPES:
        try:
            with Image.open(BytesIO(data)) as img:
                if img.format not in ("JPEG", "PNG", "WEBP") or img.width * img.height > 16_000_000:
                    raise ValueError()
                img.verify()
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
            raise HTTPException(400, "Photo illisible ou trop grande (16 mégapixels maximum).")
    return data, "audio/webm" if mime == "video/webm" else mime


@app.post("/api/generate")
def generate(shop: str = Form(..., max_length=2000), text: str = Form("", max_length=2400),
             engine: Engine = Form("auto"), persist: bool = Form(True),
             file: UploadFile | None = None):
    try:
        profile = Shop.model_validate_json(shop)
    except ValidationError:
        raise HTTPException(422, "Renseignez le nom du commerce, sa catégorie et sa ville.")
    source = text.strip()
    if not file and not source:
        raise HTTPException(422, "Ajoutez une description, une photo ou un message vocal.")
    media, mime = read_media(file) if file else (None, None)
    engine = choose_engine(engine)
    usage = {"input_tokens": 0, "output_tokens": 0, "cost_usd": 0}
    candidate = None
    try:
        if engine == "gemini":
            source, candidate, usage = gemini.generate(profile, source, media, mime)
        else:
            if media:
                transcript = extract_text(media, mime)
                source = "\n".join(filter(None, [source, transcript]))
            if engine == "local":
                candidate, usage = local.generate(profile, source)
        draft = build_draft(profile, source, candidate)
    except ValidationError:
        raise HTTPException(422, "Les informations extraites sont ambiguës. Précisez votre offre.")
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    except RuntimeError as exc:
        raise HTTPException(503, str(exc))
    proposal = {"shop": profile.model_dump(), "source_text": source,
                "source_type": "text" if not mime else ("photo" if mime in IMAGE_TYPES else "voice"),
                "engine": engine, "usage": usage, "draft": draft.model_dump()}
    if persist:
        return storage.create(proposal)
    return {**proposal, "id": None}


class Composition(BaseModel):
    shop: Shop
    offer: Offer
    posts: Posts | None = None


class Changes(BaseModel):
    revision: int
    offer: Offer
    posts: Posts
    acknowledge: bool = False


@app.post("/api/compose")
def recompose(data: Composition):
    return review(data.shop, data.offer, data.posts or compose(data.shop, data.offer))


@app.get("/api/offers")
def history():
    return storage.history()


def update(key: str, changes: Changes, approve: bool):
    current = storage.get(key)
    if not current:
        raise HTTPException(404, "Brouillon introuvable.")
    shop = Shop.model_validate(current["shop"])
    checked = review(shop, changes.offer, changes.posts)
    if approve:
        offer = checked.offer
        if not changes.acknowledge:
            raise HTTPException(422, "Confirmez votre accord avant de valider.")
        if not offer.title or not offer.products or (offer.price is None and not offer.discount):
            raise HTTPException(422, "Vérifiez le titre, les produits et le prix ou la remise.")
        if not offer.start_date or not offer.end_date or offer.end_date < offer.start_date:
            raise HTTPException(422, "Vérifiez les dates de début et de fin.")
        if checked.warnings or checked.misleading:
            raise HTTPException(422, " ".join(checked.warnings) or "Vérifiez le texte de l’offre.")
    saved = storage.save(key, changes.revision, checked, approve)
    if not saved:
        raise HTTPException(409, "Cette offre a déjà été modifiée ou approuvée. Rouvrez-la dans Mes offres.")
    return saved


@app.put("/api/offers/{key}")
def save(key: str, changes: Changes):
    return update(key, changes, False)


@app.post("/api/offers/{key}/approve")
def approve(key: str, changes: Changes):
    return update(key, changes, True)


dist = ROOT / "frontend/dist"
if dist.is_dir():
    app.mount("/", StaticFiles(directory=dist, html=True), name="ui")
