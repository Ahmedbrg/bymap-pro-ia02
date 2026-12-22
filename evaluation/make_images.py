"""Recreate the eight synthetic French signs. No external photos or network."""

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
PALETTES = [
    ("#fff7e8", "#753004"), ("#fff0e7", "#a12d14"),
    ("#f8eeff", "#582e84"), ("#e8f2ff", "#074394"),
    ("#e6f8ef", "#115545"), ("#fff9d3", "#873914"),
    ("#edf0ff", "#2535a7"), ("#ffedf2", "#a4193f"),
]


def font(size, bold):
    # Use the installed font, do not distribute a font file.
    names = ("arialbd.ttf", "DejaVuSans-Bold.ttf") if bold else ("arial.ttf", "DejaVuSans.ttf")
    for name in names:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    raise RuntimeError("Install Arial or DejaVu Sans to regenerate the samples.")


def sign(text, paper, ink, centered):
    lines = text.splitlines()
    width = 1024
    height = 405 + 90 * (len(lines) - 2)
    image = Image.new("RGB", (width, height), paper)
    draw = ImageDraw.Draw(image)
    x, anchor = (width // 2, "mm") if centered else (68, "lm")
    if centered:
        draw.rectangle((0, 0, width, 18), fill=ink)
        draw.rectangle((0, height - 18, width, height), fill=ink)
    else:
        draw.rectangle((0, 0, 18, height), fill=ink)
    for index, line in enumerate(lines):
        size = [70, 108, 46, 42][index]
        y = [100, 246, 382, 465][index]
        face = font(size, index < 2)
        while draw.textlength(line, font=face) > width - 136:
            size -= 2
            face = font(size, index < 2)
        color = ink if index == 1 else "#1a1e29"
        draw.text((x, y), line, font=face, fill=color, anchor=anchor)
    return image


if __name__ == "__main__":
    cases = json.loads((ROOT / "images.json").read_text(encoding="utf-8"))
    (ROOT / "images").mkdir(exist_ok=True)
    for i, case in enumerate(cases):
        poster = sign(case["transcript"], *PALETTES[i], centered=i % 2 == 0)
        poster.save(ROOT / case["image"])
