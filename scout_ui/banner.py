"""Random stadium banner.

Picks a photo from the project's Images folder each time the page loads and
prepares it for the wide banner strip: the photo is scaled down, cropped to
the band with the most going on (so the strip shows the stadium rather than
empty sky), and embedded in the page as a data URI. Embedding means no file
paths are exposed and the banner also works through a public share link.
"""

from __future__ import annotations

import base64
import io
import random
import threading
from pathlib import Path
from typing import Dict, List, Optional, Tuple

try:
    from PIL import Image, ImageFilter, ImageOps, features
except ImportError:  # Pillow ships with Gradio; stay usable without it.
    Image = None

EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".avif"}
TARGET_WIDTH = 2000        # pixels; sharp on high-density screens
STRIP_RATIO = 5.0          # width : height of the strip that is kept
RAW_LIMIT = 1_500_000      # bytes; largest file embedded as-is without Pillow

_cache: Dict[Tuple[str, float], str] = {}
_lock = threading.Lock()
_last_pick: Optional[Path] = None

PLACEHOLDER_HTML = '<div class="ss-banner ss-banner--empty ss-root" aria-hidden="true"></div>'


def list_images(folder: Path) -> List[Path]:
    """Image files directly inside `folder`, in a stable order."""
    folder = Path(folder)
    if not folder.is_dir():
        return []
    return sorted(
        path for path in folder.iterdir()
        if path.is_file() and path.suffix.lower() in EXTENSIONS
        and not path.name.startswith(".")
    )


def _focus_top(image: "Image.Image", strip_height: int) -> int:
    """Top edge of the horizontal strip with the most detail and light."""
    probe_width = 160
    probe_height = max(3, round(image.height * probe_width / image.width))
    probe = image.convert("L").resize((probe_width, probe_height), Image.BILINEAR)
    edges = probe.filter(ImageFilter.FIND_EDGES)
    # One value per row: squeeze each row to a single pixel with a box filter.
    detail = list(edges.resize((1, probe_height), Image.BOX).getdata())
    light = list(probe.resize((1, probe_height), Image.BOX).getdata())
    detail[0] = detail[-1] = 0   # the edge filter leaves the border rows untouched

    middle = (probe_height - 1) / 2
    scores = [
        (detail[row] + 0.3 * light[row]) * (1 - 0.3 * abs(row - middle) / max(middle, 1))
        for row in range(probe_height)
    ]
    window = max(1, min(probe_height, round(strip_height * probe_height / image.height)))
    best_row, best_score = 0, float("-inf")
    running = sum(scores[:window])
    for row in range(probe_height - window + 1):
        if row:
            running += scores[row + window - 1] - scores[row - 1]
        if running > best_score:
            best_row, best_score = row, running
    top = round(best_row * image.height / probe_height)
    return max(0, min(image.height - strip_height, top))


def _encode(path: Path) -> str:
    """Return the photo at `path` as a banner-sized data URI."""
    if Image is None:
        data = path.read_bytes()
        if len(data) > RAW_LIMIT:
            raise ValueError("image is too large to embed without Pillow")
        kind = {"jpg": "jpeg"}.get(path.suffix.lower().lstrip("."), path.suffix.lower().lstrip("."))
        return f"data:image/{kind};base64,{base64.b64encode(data).decode('ascii')}"

    with Image.open(path) as source:
        source.draft("RGB", (TARGET_WIDTH, TARGET_WIDTH))   # faster JPEG decoding
        image = ImageOps.exif_transpose(source).convert("RGB")

    if image.width > TARGET_WIDTH:
        height = round(image.height * TARGET_WIDTH / image.width)
        image = image.resize((TARGET_WIDTH, height), Image.LANCZOS)
    strip_height = min(image.height, round(image.width / STRIP_RATIO))
    if strip_height < image.height:
        top = _focus_top(image, strip_height)
        image = image.crop((0, top, image.width, top + strip_height))

    buffer = io.BytesIO()
    if features.check("webp"):
        image.save(buffer, "WEBP", quality=82, method=4)
        kind = "webp"
    else:
        image.save(buffer, "JPEG", quality=84, optimize=True, progressive=True)
        kind = "jpeg"
    return f"data:image/{kind};base64,{base64.b64encode(buffer.getvalue()).decode('ascii')}"


def banner_data_uri(path: Path) -> str:
    """Cached version of `_encode` (re-encodes if the file changes)."""
    path = Path(path)
    key = (str(path), path.stat().st_mtime)
    with _lock:
        cached = _cache.get(key)
    if cached is None:
        cached = _encode(path)
        with _lock:
            _cache[key] = cached
    return cached


def random_banner_html(folder: Path) -> str:
    """HTML for a randomly chosen stadium banner (a plain panel if none load)."""
    global _last_pick
    candidates = list_images(folder)
    random.shuffle(candidates)
    # Avoid showing the same photo twice in a row when there is a choice.
    if len(candidates) > 1 and candidates[0] == _last_pick:
        candidates.append(candidates.pop(0))
    for path in candidates:
        try:
            source = banner_data_uri(path)
        except Exception as exc:  # unreadable or unsupported file: try the next one
            print(f"[Banner warning] Could not use {path.name}: {exc}")
            continue
        _last_pick = path
        return (
            '<div class="ss-banner ss-root">'
            f'<img class="ss-banner__img" src="{source}" alt="Football stadium" '
            'decoding="async" draggable="false"></div>'
        )
    return PLACEHOLDER_HTML
