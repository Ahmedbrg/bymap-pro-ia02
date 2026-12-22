"""Local OCR and voice recognition. Only the setup command downloads models."""

from functools import lru_cache
from hashlib import sha256
from io import BytesIO
from itertools import chain
from pathlib import Path
from urllib.request import urlopen

MODELS = Path(__file__).resolve().parents[1] / ".models"
OCR = "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/87416418657359cb625c412a48b6e1d6d41c29bd/"
VOICE = "https://huggingface.co/Systran/faster-whisper-tiny/resolve/d90ca5fe260221311c53c58e660288d3deb8d356/"
WEIGHTS = {
    "ocr/fra.traineddata": "ced037562e8c80c13122dece28dd477d399af80911a28791a66a63ac1e3445ca",
    "ocr/ara.traineddata": "e3206d3dc87fd50c24a0fb9f01838615911d25168f4e64415244b67d2bb3e729",
    "tiny/config.json": "a73a28cdfe1c43ccc7202fa333d1f89c202477271407ae9a7f19afa52039cac8",
    "tiny/tokenizer.json": "fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab",
    "tiny/vocabulary.txt": "34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913",
    "tiny/model.bin": "dcb76c6586fc06cbdac6dd21f14cfd129cc4cdd9dce19bf4ffa62e59cbe6e6d1",
}

IMAGE_TYPES = {"image/jpeg": "JPEG", "image/png": "PNG", "image/webp": "WEBP"}
AUDIO_TYPES = {
    "audio/webm": "webm", "video/webm": "webm", "audio/ogg": "ogg",
    "audio/wav": "wav", "audio/x-wav": "wav", "audio/wave": "wav",
    "audio/mp4": "mp4", "audio/m4a": "mp4", "audio/x-m4a": "mp4",
    "audio/mpeg": "mp3", "audio/mp3": "mp3", "audio/aac": "aac",
    "audio/flac": "flac", "audio/x-flac": "flac",
}
SAMPLE_RATE = 16_000
MAX_SECONDS = 60


def setup_models() -> None:
    """Download pinned files once and verify them before use."""
    for relative, digest in WEIGHTS.items():
        path = MODELS / relative
        if path.is_file() and sha256(path.read_bytes()).hexdigest() == digest:
            continue
        print(f"Téléchargement de {relative}…", flush=True)
        base = OCR if path.parent.name == "ocr" else VOICE
        with urlopen(base + path.name, timeout=120) as response:
            data = response.read()
        if sha256(data).hexdigest() != digest:
            raise RuntimeError(f"Échec du contrôle SHA-256 pour {relative}")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    print("Modèles OCR et vocaux prêts.")


def _model_dir(name: str) -> Path:
    for file in WEIGHTS:
        if file.startswith(name + "/") and not (MODELS / file).is_file():
            raise RuntimeError("Modèle manquant. Lancez python -m app.media depuis backend.")
    return MODELS / name


def _read_image(data: bytes, image_format: str) -> str:
    from PIL import Image, ImageOps
    from tesserocr import PSM, PyTessBaseAPI

    try:
        with Image.open(BytesIO(data), formats=[image_format]) as image:
            if image.width * image.height > 16_000_000:
                raise ValueError("Image trop grande (16 mégapixels maximum).")
            image.thumbnail((2400, 2400))
            pixels = ImageOps.exif_transpose(image).convert("L")
    except (OSError, SyntaxError, Image.DecompressionBombError) as error:
        raise ValueError("Image illisible ou format incorrect.") from error

    # A sign may place the product, price and dates in separate regions.
    with PyTessBaseAPI(path=str(_model_dir("ocr")), lang="fra+ara", psm=PSM.SPARSE_TEXT) as ocr:
        ocr.SetImage(pixels)
        return ocr.GetUTF8Text()


def _decode_audio(data: bytes, audio_format: str):
    import av
    import numpy as np

    # Decode the first audio stream in memory. Stop on actual duration even
    # when a browser recording contains no reliable duration metadata.
    chunks = []
    samples = 0
    try:
        with av.open(BytesIO(data), format=audio_format, options={"protocol_whitelist": ""}) as audio:
            if not audio.streams.audio:
                raise ValueError("Aucune piste audio dans ce fichier.")
            converter = av.AudioResampler(format="flt", layout="mono", rate=SAMPLE_RATE)
            # A final None flushes the resampler's buffered samples.
            for frame in chain(audio.decode(audio=0), [None]):
                for part in converter.resample(frame):
                    samples += part.samples
                    if samples > MAX_SECONDS * SAMPLE_RATE:
                        raise ValueError("La note vocale doit durer 60 secondes maximum.")
                    chunks.append(part.to_ndarray()[0])
    except (av.FFmpegError, EOFError, OSError) as error:
        raise ValueError("Audio illisible ou format incorrect.") from error
    if not chunks:
        raise ValueError("La note vocale est vide.")
    signal = np.concatenate(chunks)
    if not np.isfinite(signal).all() or np.max(np.abs(signal)) < 0.001:
        raise ValueError("Aucune voix audible. Réessayez plus près du micro.")
    return signal


@lru_cache(maxsize=1)
def _speech_model():
    from faster_whisper import WhisperModel

    return WhisperModel(
        str(_model_dir("tiny")), device="cpu", compute_type="int8",
        cpu_threads=3, local_files_only=True,
    )


def extract_text(data: bytes, mime: str) -> str:
    """Return a transcript to feed into the same checks as a typed request."""
    kind = mime.partition(";")[0].strip().lower()
    if not data:
        raise ValueError("Le fichier est vide.")
    try:
        if kind in IMAGE_TYPES:
            text = _read_image(data, IMAGE_TYPES[kind])
        elif kind in AUDIO_TYPES:
            signal = _decode_audio(data, AUDIO_TYPES[kind])
            segments, info = _speech_model().transcribe(
                signal, beam_size=3, vad_filter=True, condition_on_previous_text=False
            )
            # A confident but unrelated language is common on very short clips.
            if info.language not in {"fr", "ar", "en"}:
                raise ValueError("Langue mal reconnue. Réessayez en articulant ou saisissez le texte.")
            text = " ".join(segment.text.strip() for segment in segments)
        else:
            raise ValueError("Format de photo ou de note vocale non pris en charge.")
    except ImportError as error:
        raise RuntimeError("Installez les dépendances photo et vocales du backend.") from error
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not any(char.isalnum() for char in text):
        raise ValueError("Aucun texte détecté. Réessayez ou saisissez votre offre.")
    return "\n".join(lines)


if __name__ == "__main__":
    setup_models()
