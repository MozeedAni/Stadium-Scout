"""Team colour theme: the app's green accents (buttons, links, sliders,
borders) take on the colours of the team the visitor supports.

Colours come only from clubs.py, never from the visitor's text. The page is
dark, so a team colour is checked for contrast first: near-white, black and
grey colours are skipped in favour of the club's other colour (clubs in only
black and white get silver), and a colour that is too dark is lightened
until it reads clearly.

Teams that aren't in clubs.py can use TheSportsDB's colours instead
(theme_from_colours); those come from an outside service, so only plain
6-digit hex codes are accepted. A team with no usable colours keeps green.
"""

from __future__ import annotations

import colorsys
import re
from typing import Dict, Iterable, List, Optional, Tuple

from .clubs import find_club

RGB = Tuple[float, float, float]

PAGE = "#0b1e15"            # the darkest panel behind accent text
WHITE, BLACK = "#ffffff", "#000000"
SILVER = "#c8d0d8"           # for clubs whose colours are only black and white
MIN_ON_PAGE = 4.5            # accent text against the page (WCAG AA)
MIN_WHITE_TEXT = 3.5         # white button text on the deep accent
_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
_LOOSE_HEX = re.compile(r"^#?([0-9a-fA-F]{6})$")


def clean_hex(value: object) -> Optional[str]:
    """"#103f79" from "103F79" or "#103F79"; None for anything else."""
    found = _LOOSE_HEX.match(str(value or "").strip())
    return "#" + found.group(1).lower() if found else None


def _rgb(hex_colour: str) -> RGB:
    return tuple(int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5))


def _hex(rgb: RGB) -> str:
    return "#" + "".join(f"{round(max(0.0, min(1.0, c)) * 255):02x}" for c in rgb)


def _luminance(rgb: RGB) -> float:
    def channel(c: float) -> float:
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (channel(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    high, low = sorted((_luminance(_rgb(a)), _luminance(_rgb(b))), reverse=True)
    return (high + 0.05) / (low + 0.05)


def _mix(colour: str, other: str, amount: float) -> str:
    """`colour` moved `amount` (0-1) of the way towards `other`."""
    a, b = _rgb(colour), _rgb(other)
    return _hex(tuple(x + (y - x) * amount for x, y in zip(a, b)))


def _usable(colour: str) -> bool:
    """A real colour: not near-white, near-black or grey."""
    _, lightness, saturation = colorsys.rgb_to_hls(*_rgb(colour))
    return saturation >= 0.25 and 0.07 <= lightness <= 0.93


def _shift(colour: str, lighter: bool, ok) -> str:
    """Lighten or darken `colour` (same hue and saturation) until `ok`."""
    hue, lightness, saturation = colorsys.rgb_to_hls(*_rgb(colour))
    for step in range(41):
        level = lightness + (step / 40) * ((1.0 if lighter else 0.0) - lightness)
        candidate = _hex(colorsys.hls_to_rgb(hue, level, saturation))
        if ok(candidate):
            return candidate
    return WHITE if lighter else BLACK


def accent_colours(*colours: str) -> Dict[str, str]:
    """The four accent shades for a club's colours, in the club's order."""
    base = next((c for c in colours if _HEX.match(c) and _usable(c)), SILVER)
    accent = _shift(base, True, lambda c: contrast(c, PAGE) >= MIN_ON_PAGE)
    return {
        "accent": accent,
        "light": _mix(accent, WHITE, 0.35),
        "pale": _mix(accent, WHITE, 0.6),
        "deep": _shift(base, False, lambda c: contrast(c, WHITE) >= MIN_WHITE_TEXT),
    }


def team_theme(team: str) -> str:
    """"accent light pale deep" hex codes for the team's theme, or "" (green)."""
    club = find_club(team)
    if not club:
        return ""
    return _theme_text(accent_colours(club[3], club[4]))


def theme_from_colours(colours: Iterable[object]) -> str:
    """The theme for colours from TheSportsDB, or "" (green) if none is a
    valid hex code."""
    valid: List[str] = [c for c in (clean_hex(v) for v in colours or []) if c]
    return _theme_text(accent_colours(*valid)) if valid else ""


def _theme_text(shades: Dict[str, str]) -> str:
    return " ".join(shades[k] for k in ("accent", "light", "pale", "deep"))
