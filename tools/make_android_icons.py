"""Generate Android launcher icons from the web icon assets.

Requires Pillow. The generated PNGs are checked in under android/app/src/main/res.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
WEB_ICONS = ROOT / "web" / "icons"
RES = ROOT / "android" / "app" / "src" / "main" / "res"
DENSITIES = {
    "mdpi": 48,
    "hdpi": 72,
    "xhdpi": 96,
    "xxhdpi": 144,
    "xxxhdpi": 192,
}


def make_round(image: Image.Image, size: int) -> Image.Image:
    square = image.resize((size, size), Image.LANCZOS).convert("RGBA")
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size - 1, size - 1), fill=255)
    result = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    result.paste(square, (0, 0), mask)
    return result


def main() -> None:
    standard = Image.open(WEB_ICONS / "icon-512.png").convert("RGBA")
    maskable = Image.open(WEB_ICONS / "icon-maskable-512.png").convert("RGBA")
    for density, size in DENSITIES.items():
        target = RES / f"mipmap-{density}"
        target.mkdir(parents=True, exist_ok=True)
        standard.resize((size, size), Image.LANCZOS).save(
            target / "ic_launcher.png", optimize=True
        )
        make_round(maskable, size).save(
            target / "ic_launcher_round.png", optimize=True
        )
    print(f"Wrote Android launcher icons to {RES}")


if __name__ == "__main__":
    main()
