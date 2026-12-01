#!/usr/bin/env python3
"""Draw the three files in sample-documents/.

    cd backend && uv run --with pillow python scripts/make_sample_documents.py

The files are already in the repo, so there is no need to run this. It is kept
to show where they came from. Pillow is only used here, so it is asked for on the
command line and is not one of the project's dependencies.

Each file is a plain card with a few words on it. It is not a copy of any real
document and has no personal details on it. The API never looks inside a file.
It goes by the file name alone, so these three are named for the result they get.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

FOLDER = Path(__file__).resolve().parents[2] / "sample-documents"

SIZE = (1200, 760)
PAPER = (236, 233, 226)
INK = (40, 40, 48)

# The size of each line of words and how far down the card its middle sits.
TITLE = (112, 290)
NAME = (76, 430)
NOTE = (30, 640)


def card(name: str) -> Image.Image:
    image = Image.new("RGB", SIZE, PAPER)
    draw = ImageDraw.Draw(image)
    lines = [
        ("Sample document", TITLE),
        (name, NAME),
        ("Invented for this exercise. Not a real document.", NOTE),
    ]
    for words, (size, middle) in lines:
        font = ImageFont.load_default(size=size)
        draw.text((SIZE[0] / 2, middle), words, font=font, fill=INK, anchor="mm")
    return image


def main() -> None:
    FOLDER.mkdir(exist_ok=True)
    for name in ("clear", "blurry", "expired"):
        image = card(name)
        if name == "blurry":
            # Enough to see at a glance, and little enough that the words can be made out.
            image = image.filter(ImageFilter.GaussianBlur(radius=4))
        path = FOLDER / f"{name}.png"
        image.save(path, optimize=True)
        print(f"Wrote {path} ({path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
