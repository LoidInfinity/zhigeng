"""Generate the PWA / favicon assets.

Requires Pillow (pip install pillow). The app itself has no third-party runtime
dependencies; this is only a one-off developer tool.
"""

from __future__ import annotations

import math
import random
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "web" / "icons"
SIZE = 2048
SCALE = SIZE / 512.0

CREAM = (248, 242, 230)
CORAL = (232, 128, 92)


def S(value: float) -> int:
    return int(round(value * SCALE))


def make_icon(maskable: bool) -> Image.Image:
    image = Image.new("RGB", (SIZE, SIZE), (23, 63, 49))
    glow = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    glow_draw = ImageDraw.Draw(glow)
    for step in range(90):
        fraction = step / 90.0
        radius = S(430 * (1 - fraction) + 80)
        cx, cy = S(340), S(190)
        alpha = 3
        glow_draw.ellipse(
            (cx - radius, cy - radius, cx + radius, cy + radius),
            fill=(86, 146, 116, alpha),
        )
    image = Image.alpha_composite(image.convert("RGBA"), glow)

    draw = ImageDraw.Draw(image, "RGBA")
    rng = random.Random(20261215)
    for _ in range(42):
        x = S(rng.uniform(30, 482))
        y = S(rng.uniform(30, 482))
        radius = S(rng.uniform(1.2, 2.6))
        draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=(248, 242, 230, 45))

    center = (S(256), S(256))
    for radius, width, alpha in ((184, 3, 52), (132, 3, 72), (82, 3, 100)):
        r = S(radius)
        draw.ellipse(
            (center[0] - r, center[1] - r, center[0] + r, center[1] + r),
            outline=CREAM + (alpha,),
            width=max(1, S(width)),
        )

    # A soft radar sweep wedge.
    sweep = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    sweep_draw = ImageDraw.Draw(sweep)
    radius = S(184)
    for start, span, alpha in ((-28, 44, 38), (-10, 18, 36)):
        points = [center]
        steps = 22
        for index in range(steps + 1):
            angle = math.radians(start + span * index / steps)
            points.append(
                (center[0] + math.cos(angle) * radius, center[1] + math.sin(angle) * radius)
            )
        sweep_draw.polygon(points, fill=CREAM + (alpha,))
    image = Image.alpha_composite(image, sweep)
    draw = ImageDraw.Draw(image, "RGBA")

    # Center beacon.
    beacon = S(27)
    draw.ellipse(
        (center[0] - beacon, center[1] - beacon, center[0] + beacon, center[1] + beacon),
        fill=CREAM + (238,),
    )
    draw.ellipse(
        (center[0] - S(10), center[1] - S(10), center[0] + S(10), center[1] + S(10)),
        fill=(31, 77, 59, 255),
    )

    # Two coral signal dots.
    for x, y, radius, alpha in ((174, 181, 15, 255), (321, 331, 9, 215)):
        cx, cy, r = S(x), S(y), S(radius)
        draw.ellipse((cx - S(radius * 2.3), cy - S(radius * 2.3), cx + S(radius * 2.3), cy + S(radius * 2.3)), fill=CORAL + (28,))
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=CORAL + (alpha,))

    image = image.convert("RGB")
    if not maskable:
        mask = Image.new("L", (SIZE, SIZE), 0)
        ImageDraw.Draw(mask).rounded_rectangle(
            (0, 0, SIZE - 1, SIZE - 1), radius=S(116), fill=255
        )
        rounded = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        rounded.paste(image, (0, 0), mask)
        image = rounded
    return image


def save(image: Image.Image, name: str, size: int) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    resized = image.resize((size, size), Image.LANCZOS)
    resized.save(OUT / name, optimize=True)


def main() -> None:
    standard = make_icon(maskable=False)
    maskable = make_icon(maskable=True)
    save(standard, "icon-512.png", 512)
    save(standard, "icon-192.png", 192)
    save(maskable, "icon-maskable-512.png", 512)
    save(standard, "favicon-32.png", 32)
    # Windows executable / shortcut icon.
    standard.save(
        OUT / "zhigeng.ico",
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print(f"Wrote icons to {OUT}")


if __name__ == "__main__":
    main()
