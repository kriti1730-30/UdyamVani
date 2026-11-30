"""Make the hero photo for the portal: app/pages/static/hero.png or hero.jpg -> hero.webp (< 200 KB).

    python -m app.pages.hero

The pages show static/hero.webp faded behind the Talk and progress heroes when it exists, and
the drawn ring illustration when it does not.
"""

from __future__ import annotations

import io
from pathlib import Path

from PIL import Image

STATIC = Path(__file__).with_name("static")
LIMIT = 200 * 1024
SOURCES = ("hero.png", "hero.jpg", "hero.jpeg")


def make(source: Path | None = None, target: Path | None = None) -> Path | None:
    source = source or next((STATIC / name for name in SOURCES if (STATIC / name).is_file()), None)
    if source is None:
        return None
    target = target or STATIC / "hero.webp"
    image = Image.open(source)
    image = image.convert("RGBA" if image.mode in ("RGBA", "LA", "P") else "RGB")
    width = 1600
    while True:
        copy = image.copy()
        copy.thumbnail((width, width))
        for quality in (80, 70, 60, 50, 40):
            buffer = io.BytesIO()
            copy.save(buffer, "WEBP", quality=quality, method=6)
            if buffer.tell() < LIMIT:
                target.write_bytes(buffer.getvalue())
                return target
        width = int(width * 0.8)
        if width < 320:
            target.write_bytes(buffer.getvalue())
            return target


if __name__ == "__main__":
    made = make()
    print(made if made else "no app/pages/static/hero.png or hero.jpg")
