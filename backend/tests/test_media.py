"""Local media checks. Tests never download weights or send samples."""

import wave
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from app import media

SAMPLE = Path(__file__).resolve().parents[2] / "evaluation/images/I01.png"


def wav(seconds=1, silence=False):
    """Make an 8 kHz signal in memory to exercise conversion to 16 kHz."""
    output = BytesIO()
    with wave.open(output, "wb") as stream:
        stream.setparams((1, 2, 8000, 0, "NONE", ""))
        sample = b"\x00\x00" if silence else b"\x00\x08"
        stream.writeframes(sample * 8000 * seconds)
    return output.getvalue()


@pytest.mark.parametrize("data, kind", [
    (b"", "image/png"),
    (b"bad image", "image/jpeg"),
    (SAMPLE.read_bytes(), "image/webp"),
    (b"not audio", "audio/webm;codecs=opus"),
    (b"unsupported", "text/html"),
])
def test_invalid_uploads(data, kind):
    with pytest.raises(ValueError):
        media.extract_text(data, kind)


def test_missing_weights_are_not_downloaded(tmp_path, monkeypatch):
    monkeypatch.setattr(media, "MODELS", tmp_path)
    with pytest.raises(RuntimeError, match="python -m app.media"):
        media.extract_text(SAMPLE.read_bytes(), "image/png")
    assert not list(tmp_path.iterdir())


@pytest.mark.skipif(not (media.MODELS / "ocr/fra.traineddata").exists(), reason="Run python -m app.media")
def test_real_ocr_and_blank_image():
    text = media.extract_text(SAMPLE.read_bytes(), "image/png")
    assert "Cappuccino" in text and "4,500 DT" in text
    blank = BytesIO()
    Image.new("RGB", (250, 250), "white").save(blank, "PNG")
    with pytest.raises(ValueError, match="Aucun texte"):
        media.extract_text(blank.getvalue(), "image/png")


def test_silence_and_duration_limit():
    with pytest.raises(ValueError, match="audible"):
        media.extract_text(wav(silence=True), "audio/wav")
    with pytest.raises(ValueError, match="60 secondes"):
        media.extract_text(wav(61), "audio/wav")


def test_decode_and_join_voice_segments(monkeypatch):
    def transcribe(samples, **options):
        assert samples.shape == (16_000,)
        assert options["vad_filter"] is True
        parts = [SimpleNamespace(text=" Café "), SimpleNamespace(text=" à trois dinars. ")]
        return parts, SimpleNamespace(language="fr")

    monkeypatch.setattr(media, "_speech_model", lambda: SimpleNamespace(transcribe=transcribe))
    assert media.extract_text(wav(), "audio/wav") == "Café à trois dinars."


def test_unsupported_detected_language_stops_generation(monkeypatch):
    def transcribe(samples, **options):
        return [], SimpleNamespace(language="ja")

    monkeypatch.setattr(media, "_speech_model", lambda: SimpleNamespace(transcribe=transcribe))
    with pytest.raises(ValueError, match="Langue mal reconnue"):
        media.extract_text(wav(), "audio/wav")
