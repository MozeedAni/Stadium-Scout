"""Inline SVG artwork for the Stadium Scout interface.

Everything here is drawn as vector art (no image files), so it stays sharp at
any size. Icons use `currentColor`, which lets the stylesheet recolour them.
"""

from __future__ import annotations

import base64
import math
from typing import Iterable, Tuple

Point = Tuple[float, float]


def data_uri(svg: str) -> str:
    """Encode an SVG string for use inside a CSS `url(...)`."""
    encoded = base64.b64encode(svg.encode("utf-8")).decode("ascii")
    return f"data:image/svg+xml;base64,{encoded}"


def _points(points: Iterable[Point]) -> str:
    return " ".join(f"{x:.1f},{y:.1f}" for x, y in points)


def _path(points: Iterable[Point], close: bool = False) -> str:
    body = " L".join(f"{x:.1f} {y:.1f}" for x, y in points)
    return f"M{body}{' Z' if close else ''}"


# ---------------------------------------------------------------------------
# Football (logo, assistant avatar, footer mark)
# ---------------------------------------------------------------------------

def soccer_ball() -> str:
    """A classic black-and-white football, lit from the top-left."""
    centre = (52.0, 52.5)   # the middle patch sits a little off-centre for depth
    spin = -14.0            # degrees

    def at(radius: float, degrees: float) -> Point:
        angle = math.radians(degrees + spin)
        return (centre[0] + radius * math.cos(angle),
                centre[1] + radius * math.sin(angle))

    spokes = [-90 + 72 * k for k in range(5)]
    patches = [[at(15, a) for a in spokes]]
    seams = []
    for a in spokes:
        patches.append([
            at(31, a), at(40, a - 16.5), at(62, a - 12),
            at(62, a + 12), at(40, a + 16.5),
        ])
        seams.append((at(15, a), at(31, a)))
        seams.append((at(40, a + 16.5), at(40, a + 72 - 16.5)))

    polygons = "".join(f'<polygon points="{_points(p)}"/>' for p in patches)
    lines = "".join(
        f'<line x1="{a[0]:.1f}" y1="{a[1]:.1f}" x2="{b[0]:.1f}" y2="{b[1]:.1f}"/>'
        for a, b in seams
    )
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="3 3 94 94">'
        "<defs>"
        '<radialGradient id="a" cx="36%" cy="30%" r="78%">'
        '<stop offset="0" stop-color="#ffffff"/>'
        '<stop offset=".6" stop-color="#f3f5f4"/>'
        '<stop offset="1" stop-color="#b9c1bc"/></radialGradient>'
        '<radialGradient id="b" cx="34%" cy="28%" r="80%">'
        '<stop offset=".55" stop-color="#000" stop-opacity="0"/>'
        '<stop offset="1" stop-color="#000" stop-opacity=".3"/></radialGradient>'
        '<clipPath id="c"><circle cx="50" cy="50" r="46"/></clipPath>'
        "</defs>"
        '<circle cx="50" cy="50" r="46" fill="url(#a)"/>'
        '<g clip-path="url(#c)">'
        '<g fill="#0b0f0d" stroke="#0b0f0d" stroke-width="1.6" '
        f'stroke-linejoin="round">{polygons}</g>'
        f'<g stroke="#111715" stroke-width="1.7" stroke-linecap="round">{lines}</g>'
        "</g>"
        '<circle cx="50" cy="50" r="46" fill="url(#b)"/>'
        '<circle cx="50" cy="50" r="46" fill="none" stroke="#070b09" stroke-width="1.6"/>'
        "</svg>"
    )


# ---------------------------------------------------------------------------
# Icons
# ---------------------------------------------------------------------------

def _icon(view_box: str, body: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{view_box}" '
        f'aria-hidden="true" focusable="false">{body}</svg>'
    )


ICON_DISCOVER = _icon(
    "0 0 34 34",
    '<path fill="currentColor" fill-rule="evenodd" d="M15 1.2a13.8 13.8 0 1 0 0 27.6'
    "a13.8 13.8 0 0 0 0-27.6Zm0 8.6a5.2 5.2 0 1 1 0 10.4a5.2 5.2 0 0 1 0-10.4Z\"/>"
    '<path d="M24.2 24.2l6 6.2" fill="none" stroke="currentColor" stroke-width="5.8"/>',
)

ICON_PLAN = _icon(
    "0 0 34 34",
    '<path fill="currentColor" fill-rule="evenodd" d="M8.4 2.4h17.2c.9 0 1.6.7 1.6 1.6v3'
    "H29a3 3 0 0 1 3 3v18.6a3 3 0 0 1-3 3H5a3 3 0 0 1-3-3V10a3 3 0 0 1 3-3h1.8V4"
    "c0-.9.7-1.6 1.6-1.6ZM6.2 12.2v15h2.6v-12.4h18.4v-2.6H6.2Zm7.6 6.6v7.4h4.2"
    'v-7.4h-4.2Zm8.4 0v7.4h3.4v-7.4h-3.4Z"/>',
)

ICON_EXPLORE = _icon(
    "0 0 34 34",
    '<path fill="currentColor" fill-rule="evenodd" d="M17 1.4a15.6 15.6 0 1 0 0 31.2'
    "a15.6 15.6 0 0 0 0-31.2Zm.2 6.6l6.2 8.6l-5 6.4v4.6h-2.6V23l-5.2-6.4"
    'l6.6-8.6Z"/>',
)

ICON_ABOUT = _icon(
    "0 0 34 34",
    '<path fill="currentColor" fill-rule="evenodd" d="M17 1.8a8.7 8.7 0 1 0 0 17.4'
    "a8.7 8.7 0 0 0 0-17.4Zm0 4.3a4.4 4.4 0 1 1 0 8.8a4.4 4.4 0 0 1 0-8.8Z\"/>"
    '<path fill="currentColor" fill-rule="evenodd" d="M9.8 20.3c-4.6 1.5-7.4 4.6-7.6 9.3'
    "c0 1.2.9 2.2 2.2 2.2h25.2c1.3 0 2.2-1 2.2-2.2c-.2-4.7-3-7.8-7.6-9.3"
    'L17 24.7l-7.2-4.4Zm7.2 5.3l1.5 1.6l-.8 4.4h-1.4l-.8-4.4l1.5-1.6Z"/>',
)

ICON_USER = _icon(
    "0 0 32 32",
    '<circle cx="16" cy="8.5" r="7.7" fill="currentColor"/>'
    '<path fill="currentColor" d="M1.8 29.6c0-6.6 6-10.8 14.2-10.8s14.2 4.2 14.2 10.8'
    'c0 .95-.75 1.7-1.7 1.7H3.5c-.95 0-1.7-.75-1.7-1.7Z"/>',
)

ICON_CHECK = _icon(
    "0 0 24 24",
    '<path d="M3.6 12.9l5.9 5.6L20.6 5.9" fill="none" stroke="currentColor" '
    'stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"/>',
)

ICON_CROSS = _icon(
    "0 0 24 24",
    '<path d="M5 5l14 14M19 5L5 19" fill="none" stroke="currentColor" stroke-width="4"/>',
)

ICON_DOWNLOAD = _icon(
    "0 0 24 24",
    '<path d="M12 3v12m-5-5l5 5l5-5M4 19.5h16" fill="none" stroke="currentColor" '
    'stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>',
)

ICON_SEND = _icon(
    "0 0 24 24",
    '<path fill="currentColor" d="M1.8 10.9L22.2 2.2l-4.4 19.2l-6.5-5.6l6.3-9.4'
    'L7.9 13.5l-6.1-2.6Zm6.9 4.2l2.5 2.1l-2.8 3.6l.3-5.7Z"/>',
)

ICON_PLANE = _icon(
    "0 0 24 24",
    '<path fill="currentColor" d="M12 1.2c1 0 1.75 1.2 1.75 2.8v4.9l8.05 5v2.3'
    "l-8.05-2.5v4.7l2.45 1.8v1.8L12 20.9l-4.2 1.1v-1.8l2.45-1.8v-4.7L2.2 16.2"
    'v-2.3l8.05-5V4c0-1.6.75-2.8 1.75-2.8Z"/>',
)

ICON_PIN = _icon(
    "0 0 24 24",
    '<path fill="currentColor" fill-rule="evenodd" d="M12 1.8a7.6 7.6 0 0 0-7.6 7.6'
    'c0 5.5 6.3 12 6.9 12.6a1 1 0 0 0 1.4 0c.6-.6 6.9-7.1 6.9-12.6A7.6 7.6 0 0 0 12 1.8Z'
    'm0 4.6a3 3 0 1 1 0 6a3 3 0 0 1 0-6Z"/>',
)

ICON_SEARCH = _icon(
    "0 0 24 24",
    '<circle cx="10.5" cy="10.5" r="6.6" fill="none" stroke="currentColor" stroke-width="2.8"/>'
    '<path d="M15.6 15.6l5.4 5.4" fill="none" stroke="currentColor" stroke-width="2.8" '
    'stroke-linecap="round"/>',
)

ICON_REFRESH = _icon(
    "0 0 24 24",
    '<path d="M19.5 12a7.5 7.5 0 1 1-2.2-5.3" fill="none" stroke="currentColor" '
    'stroke-width="2.4" stroke-linecap="round"/>'
    '<path d="M19.8 3.6v4.6h-4.6" fill="none" stroke="currentColor" stroke-width="2.4" '
    'stroke-linecap="round" stroke-linejoin="round"/>',
)

ICON_DICE = _icon(
    "0 0 24 24",
    '<rect x="3.5" y="3.5" width="17" height="17" rx="4" fill="none" stroke="currentColor" '
    'stroke-width="2.2"/>'
    '<circle cx="8.5" cy="8.5" r="1.6" fill="currentColor"/>'
    '<circle cx="12" cy="12" r="1.6" fill="currentColor"/>'
    '<circle cx="15.5" cy="15.5" r="1.6" fill="currentColor"/>',
)

ICON_STADIUM = _icon(
    "0 0 40 40",
    '<g fill="none" stroke="currentColor" stroke-width="2.4" stroke-linejoin="round">'
    '<ellipse cx="20" cy="15" rx="17" ry="8"/>'
    '<ellipse cx="20" cy="14.4" rx="9.4" ry="3.6"/>'
    '<path d="M3 15v9.5c0 4.4 7.6 8 17 8s17-3.6 17-8V15"/>'
    '<path d="M11.5 22v9M20 23v9.5M28.5 22v9" stroke-width="2"/>'
    "</g>",
)


# ---------------------------------------------------------------------------
# Sidebar: wireframe stadium
# ---------------------------------------------------------------------------

def stadium_wireframe() -> str:
    """White line drawing of a stadium bowl, as shown at the top of the sidebar."""
    tilt = math.radians(3.2)
    rim = 4.6   # thickness of the roof edge

    def ring(cx: float, cy: float, rx: float, ry: float,
             degrees: float, power: float) -> Point:
        # A superellipse (rounded rectangle-ish oval), tilted slightly.
        t = math.radians(degrees)
        c, s = math.cos(t), math.sin(t)
        x = rx * math.copysign(abs(c) ** power, c)
        y = ry * math.copysign(abs(s) ** power, s)
        return (cx + x * math.cos(tilt) - y * math.sin(tilt),
                cy + x * math.sin(tilt) + y * math.cos(tilt))

    def roof(d: float) -> Point:
        return ring(106, 45, 92, 30, d, 0.78)

    def bowl(d: float) -> Point:
        return ring(108, 42.5, 64, 19, d, 0.66)

    def pitch(d: float) -> Point:
        return ring(109, 47, 38, 9.5, d, 0.5)

    def wall(d: float) -> float:
        # Facade height under the roof edge: tallest at the front.
        return 12 + 20 * max(0.0, math.sin(math.radians(d))) ** 0.85

    def facade(d: float, fraction: float) -> Point:
        x, y = roof(d)
        return x, y + rim + wall(d) * fraction

    front = list(range(-6, 187, 3))
    full = list(range(0, 360, 4))

    roof_edge = _path([roof(d) for d in full], close=True)
    opening = _path([bowl(d) for d in full], close=True)
    roof_low = _path([facade(d, 0) for d in front])
    base = _path([facade(d, 1) for d in front])
    skin = _path([facade(d, 0) for d in front]
                 + [facade(d, 1) for d in reversed(front)], close=True)
    bands = "".join(
        f'<path d="{_path([facade(d, f) for d in front])}"/>' for f in (0.36, 0.69)
    )
    ribs = "".join(
        f'<path d="{_path([roof(d), bowl(d)])}"/>' for d in range(0, 360, 15)
    )
    posts = "".join(
        f'<path d="{_path([facade(d, 0), facade(d, 1)])}"/>'
        for d in range(-6, 187, 12)
    )
    gate_outline = [facade(118, 1.07), facade(118, 0.4), facade(148, 0.4), facade(148, 1.07)]
    gate = _path(gate_outline)
    gate_fill = _path(gate_outline, close=True)
    gate_bars = "".join(
        f'<path d="{_path([facade(d, 0.4), facade(d, 1.05)])}"/>' for d in (128, 138)
    )
    inner_wall = _path([(x, y + 6) for x, y in (bowl(d) for d in range(184, 357, 4))])
    pitch_line = _path([pitch(d) for d in full], close=True)

    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 212 116" '
        'aria-hidden="true" focusable="false">'
        f'<defs><clipPath id="ss-wire-opening"><path d="{opening}"/></clipPath></defs>'
        f'<path d="{skin}" fill="#02170d" fill-opacity=".72"/>'
        f'<path d="{roof_edge} {opening}" fill="#02170d" fill-opacity=".6" fill-rule="evenodd"/>'
        f'<path d="{opening}" fill="#0b4a2c" fill-opacity=".5"/>'
        '<g clip-path="url(#ss-wire-opening)" fill="none" stroke="#7fe3ad" '
        'stroke-width="1.3" stroke-opacity=".5">'
        f'<path d="{inner_wall}"/><path d="{pitch_line}"/></g>'
        '<g fill="none" stroke="#f4f8f5" stroke-width="2.1" stroke-linecap="round" '
        'stroke-linejoin="round">'
        f'<g stroke-width="1.5">{ribs}{bands}{posts}</g>'
        f'<path d="{gate_fill}" fill="#052416" stroke="none"/>'
        f'<g stroke-width="1.5">{gate_bars}</g><path d="{gate}"/>'
        f'<path d="{base}"/><path d="{roof_low}"/>'
        f'<path d="{roof_edge}" stroke-width="2.2"/><path d="{opening}" stroke-width="2.2"/>'
        "</g></svg>"
    )


# ---------------------------------------------------------------------------
# Sidebar: faint skyline and crowd behind the wireframe stadium
# ---------------------------------------------------------------------------

def sidebar_backdrop() -> str:
    """Soft city skyline and cheering fans, plus the corner-flag frame line."""
    ground = 226
    # (x, width, height, has_spire)
    skyline = [
        (2, 18, 64, 0), (24, 13, 96, 1), (40, 20, 78, 0), (62, 11, 124, 1),
        (76, 22, 90, 0), (101, 15, 70, 0), (118, 19, 104, 0), (139, 12, 132, 1),
        (154, 24, 84, 0), (180, 15, 110, 1), (197, 19, 74, 0), (218, 22, 96, 0),
    ]
    towers = []
    for x, width, height, spire in skyline:
        top = ground - height
        towers.append(f'<rect x="{x}" y="{top}" width="{width}" height="{height}"/>')
        if spire:
            mid = x + width / 2
            towers.append(
                f'<polygon points="{x},{top} {mid:.1f},{top - 22} {x + width},{top}"/>'
            )

    # (x, y of head, scale, arms raised)
    crowd = [
        (-2, 204, 1.15, 0), (34, 184, 1.1, 1), (76, 198, 1.25, 0),
        (116, 180, 1.05, 1), (156, 196, 1.2, 1), (198, 186, 1.1, 0),
        (236, 204, 1.15, 1),
    ]
    fans = []
    for x, y, s, arms in crowd:
        fans.append(f'<circle cx="{x}" cy="{y}" r="{9.5 * s:.1f}"/>')
        fans.append(
            f'<path d="M{x - 17 * s:.1f} 340V{y + 36 * s:.1f}'
            f'Q{x - 17 * s:.1f} {y + 13 * s:.1f} {x} {y + 12 * s:.1f}'
            f'Q{x + 17 * s:.1f} {y + 13 * s:.1f} {x + 17 * s:.1f} {y + 36 * s:.1f}V340Z"/>'
        )
        if arms:
            fans.append(
                f'<path d="M{x - 14 * s:.1f} {y + 20 * s:.1f}L{x - 25 * s:.1f} {y - 16 * s:.1f}'
                f'M{x + 14 * s:.1f} {y + 20 * s:.1f}L{x + 25 * s:.1f} {y - 16 * s:.1f}" '
                f'fill="none" stroke="#0d6a3d" stroke-width="{7 * s:.1f}" '
                'stroke-linecap="round"/>'
            )

    # A ragged tree line in front of the towers.
    treeline = "".join(
        f'<polygon points="{x - w},{ground} {x},{ground - h} {x + w},{ground}"/>'
        for x, w, h in ((10, 11, 46), (33, 9, 60), (52, 12, 40), (70, 8, 66), (92, 11, 48),
                        (112, 9, 58), (131, 12, 42), (150, 8, 64), (170, 11, 50),
                        (190, 9, 62), (210, 12, 44), (230, 9, 56))
    )

    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 340" '
        'preserveAspectRatio="xMidYMin slice" aria-hidden="true" focusable="false">'
        "<defs>"
        '<radialGradient id="ss-bd-haze" cx="50%" cy="48%" r="60%">'
        '<stop offset="0" stop-color="#0f7a45" stop-opacity=".34"/>'
        '<stop offset=".6" stop-color="#0a5c35" stop-opacity=".12"/>'
        '<stop offset="1" stop-color="#0a5c35" stop-opacity="0"/></radialGradient>'
        '<linearGradient id="ss-bd-fade" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0" stop-color="#fff" stop-opacity="0"/>'
        '<stop offset=".28" stop-color="#fff" stop-opacity=".9"/>'
        '<stop offset=".7" stop-color="#fff" stop-opacity=".75"/>'
        '<stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>'
        '<mask id="ss-bd-mask"><rect width="240" height="340" fill="url(#ss-bd-fade)"/></mask>'
        '<filter id="ss-bd-soft" x="-10%" y="-10%" width="120%" height="120%">'
        '<feGaussianBlur stdDeviation="1.1"/></filter>'
        '<filter id="ss-bd-glow" x="-30%" y="-80%" width="160%" height="260%">'
        '<feGaussianBlur stdDeviation="2.2"/></filter>'
        "</defs>"
        '<rect width="240" height="340" fill="url(#ss-bd-haze)"/>'
        '<g mask="url(#ss-bd-mask)" filter="url(#ss-bd-soft)">'
        # Dark silhouettes against the haze, then the crowd in a lighter green.
        f'<g fill="#010f08" fill-opacity=".62">{"".join(towers)}{treeline}</g>'
        f'<g fill="#0d6a3d" fill-opacity=".24" stroke-opacity=".24">'
        f'{"".join(fans)}</g>'
        "</g>"
        # Corner-flag flourish that starts the header's frame line.
        '<g fill="none" stroke-linecap="round" stroke-linejoin="round">'
        '<g stroke="#35d07f" stroke-width="3.4" stroke-opacity=".45" filter="url(#ss-bd-glow)">'
        '<path d="M146 60L118 54L111 66L143 71"/></g>'
        '<path d="M146 60L118 54L111 66L143 71M111 66L106 71" stroke="#34cf7c" stroke-width="2"/>'
        '<path d="M150 61L178 67" stroke="#27a866" stroke-width="1.7" stroke-dasharray="9 5"/>'
        '<path d="M147 71.6L177 78" stroke="#27a866" stroke-width="1.7" '
        'stroke-dasharray="12 5 2 5 2 60"/>'
        '<path d="M181 67.6L218 77Q233 81 240.5 89.5" stroke="#1c7a4c" stroke-width="1.4"/>'
        "</g></svg>"
    )


# ---------------------------------------------------------------------------
# Sidebar: promo card scene
# ---------------------------------------------------------------------------

def promo_scene() -> str:
    """Night skyline with a floodlit stadium for the "Football. Travel. Discover." card."""
    ground = 124
    # (x, width, top, peak) - peak > 0 adds a pointed roof that many units tall
    back = [(96, 21, 74, 0), (123, 17, 61, 0), (180, 17, 64, 0)]
    front = [
        (2, 12, 100, 0), (16, 12, 82, 6), (30, 8, 98, 0), (41, 12, 84, 8),
        (166, 12, 79, 4), (201, 10, 88, 3),
    ]

    def blocks(rows) -> str:
        parts = []
        for x, width, top, peak in rows:
            parts.append(
                f'<rect x="{x}" y="{top}" width="{width}" height="{ground - top}"/>'
            )
            if peak:
                parts.append(
                    f'<polygon points="{x},{top} {x + width / 2:.1f},{top - peak} '
                    f'{x + width},{top}"/>'
                )
        return "".join(parts)

    # Ground-floor lights either side of the main entrance.
    windows = "".join(
        f'<rect x="{x}" y="117.5" width="{w}" height="6.5" rx=".5"/>'
        for x, w in ((63, 4), (69, 5), (76, 5), (83, 6), (91, 5),
                     (120, 5), (127, 6), (135, 5), (142, 5), (149, 4))
    )
    # The facade's tiers follow the curve of the roof edge.
    tiers = "".join(
        f'<path d="M58 {100 + i * 6}A50 6 0 0 0 158 {100 + i * 6}"/>' for i in range(3)
    )
    trees = "".join(
        f'<ellipse cx="{x}" cy="{ground - 2}" rx="{rx}" ry="{ry}"/>'
        for x, rx, ry in ((8, 9, 5), (24, 8, 6), (40, 9, 5), (52, 6, 4), (166, 7, 5),
                          (180, 9, 6), (196, 8, 5), (210, 8, 6))
    )
    sparks = "".join(
        f'<circle cx="{x}" cy="{y}" r="{r}"/>'
        for x, y, r in ((26, 64, .9), (150, 16, .8), (122, 40, .7), (70, 52, .7), (196, 44, .8))
    )

    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 216 150" '
        'preserveAspectRatio="xMidYMax slice" aria-hidden="true" focusable="false">'
        "<defs>"
        '<radialGradient id="ss-pr-glow" cx="36%" cy="72%" r="70%">'
        '<stop offset="0" stop-color="#3bea8d" stop-opacity="1"/>'
        '<stop offset=".34" stop-color="#1bab5c" stop-opacity=".78"/>'
        '<stop offset="1" stop-color="#0a5c33" stop-opacity="0"/></radialGradient>'
        '<linearGradient id="ss-pr-tower" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0" stop-color="#083221"/><stop offset="1" stop-color="#0c5a37"/>'
        "</linearGradient>"
        '<linearGradient id="ss-pr-near" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0" stop-color="#062a1b"/><stop offset="1" stop-color="#0a4a2e"/>'
        "</linearGradient>"
        '<linearGradient id="ss-pr-bowl" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0" stop-color="#2b4237"/><stop offset="1" stop-color="#15241d"/>'
        "</linearGradient>"
        '<radialGradient id="ss-pr-door" cx="50%" cy="100%" r="90%">'
        '<stop offset="0" stop-color="#fff6d8" stop-opacity=".75"/>'
        '<stop offset="1" stop-color="#fff6d8" stop-opacity="0"/></radialGradient>'
        "</defs>"
        '<rect width="216" height="150" fill="url(#ss-pr-glow)"/>'
        f'<g fill="#bff5d6" fill-opacity=".55">{sparks}</g>'
        f'<g fill="url(#ss-pr-tower)">{blocks(back)}'
        # The tall tower with its spire.
        '<rect x="152" y="40" width="14" height="84"/>'
        '<polygon points="152,40 159,29 166,40"/>'
        '<rect x="158.5" y="19" width="1" height="12"/>'
        '<rect x="103" y="66" width="1" height="8"/><rect x="110" y="68" width="1" height="6"/>'
        "</g>"
        '<polygon points="156.6,33 159,28.4 161.4,33" fill="#dff7ea" fill-opacity=".8"/>'
        f'<g fill="url(#ss-pr-near)">{blocks(front)}</g>'
        f'<g fill="#052417">{trees}</g>'
        # Stadium.
        '<ellipse cx="108" cy="124" rx="62" ry="13" fill="url(#ss-pr-door)"/>'
        # Facade (a drum seen from slightly above), then the roof ring on top.
        '<path d="M58 94A50 6 0 0 0 158 94V124H58Z" fill="url(#ss-pr-bowl)"/>'
        f'<g fill="none" stroke="#3d564a" stroke-width=".9">{tiers}</g>'
        '<path d="M60 103A48 5.8 0 0 0 156 103M60 109A48 5.8 0 0 0 156 109" fill="none" '
        'stroke="#f6ecd0" stroke-opacity=".42" stroke-width="1.2" stroke-dasharray="1.6 4.4"/>'
        '<ellipse cx="108" cy="94" rx="50" ry="6" fill="#22362d" stroke="#c2d3c9" '
        'stroke-width="1.3"/>'
        '<ellipse cx="108" cy="93.7" rx="39" ry="3.5" fill="#0b2a1c"/>'
        f'<g fill="#f6ecd0" fill-opacity=".92">{windows}</g>'
        '<rect x="99" y="112" width="18" height="12" rx=".8" fill="#fff9e3"/>'
        '<rect x="106.6" y="117" width="2.8" height="7" fill="#1c2a23"/>'
        # Ground.
        '<rect y="124" width="216" height="26" fill="#03170e"/>'
        '<rect y="124" width="216" height="1" fill="#1d6b45" fill-opacity=".7"/>'
        '<ellipse cx="108" cy="126" rx="70" ry="5" fill="#2bd67b" fill-opacity=".1"/>'
        "</svg>"
    )


# ---------------------------------------------------------------------------
# Header: glowing frame line that sweeps up over the banner
# ---------------------------------------------------------------------------

# Drawn in mockup pixels, measured from the left edge of the main column.
_SWEEP = (
    "M-12 88C-6 92-2 102-.5 112C.5 122 4 135.5 22 135.5H430"
    "C520 135.5 585 133 650 117.5C720 101 800 80 930 73.5"
    "C1090 66 1280 80 1422 102.5"
)


def header_frame() -> str:
    return (
        '<svg class="ss-header__frame" xmlns="http://www.w3.org/2000/svg" '
        'viewBox="-12 0 1434 137" preserveAspectRatio="none" aria-hidden="true" '
        'focusable="false">'
        "<defs>"
        '<linearGradient id="ss-sweep-line" gradientUnits="userSpaceOnUse" '
        'x1="-12" y1="0" x2="1422" y2="0">'
        '<stop offset="0" stop-color="#14503a"/>'
        '<stop offset=".28" stop-color="#1f7049"/>'
        '<stop offset=".5" stop-color="#58b687"/>'
        '<stop offset=".8" stop-color="#62c392"/>'
        '<stop offset="1" stop-color="#3f9367"/></linearGradient>'
        '<linearGradient id="ss-sweep-fade" gradientUnits="userSpaceOnUse" '
        'x1="-12" y1="0" x2="1422" y2="0">'
        '<stop offset="0" stop-color="#fff" stop-opacity="0"/>'
        '<stop offset=".34" stop-color="#fff" stop-opacity=".25"/>'
        '<stop offset=".52" stop-color="#fff" stop-opacity="1"/>'
        '<stop offset=".85" stop-color="#fff" stop-opacity=".8"/>'
        '<stop offset="1" stop-color="#fff" stop-opacity=".45"/></linearGradient>'
        '<mask id="ss-sweep-mask" maskUnits="userSpaceOnUse" x="-12" y="-60" '
        'width="1434" height="260">'
        '<rect x="-12" y="-60" width="1434" height="260" fill="url(#ss-sweep-fade)"/></mask>'
        f'<clipPath id="ss-sweep-above"><path d="{_SWEEP}V-40H-12Z"/></clipPath>'
        '<filter id="ss-sweep-haze" x="-5%" y="-120%" width="110%" height="340%">'
        '<feGaussianBlur stdDeviation="16 11"/></filter>'
        '<filter id="ss-sweep-glow" x="-5%" y="-60%" width="110%" height="220%">'
        '<feGaussianBlur stdDeviation="3 2.4"/></filter>'
        "</defs>"
        '<g clip-path="url(#ss-sweep-above)" mask="url(#ss-sweep-mask)">'
        f'<path d="{_SWEEP}" fill="none" stroke="#18a85c" stroke-width="40" '
        'stroke-opacity=".4" filter="url(#ss-sweep-haze)"/></g>'
        f'<path d="{_SWEEP}" fill="none" stroke="#3ddc84" stroke-width="5" '
        'stroke-opacity=".38" filter="url(#ss-sweep-glow)" mask="url(#ss-sweep-mask)"/>'
        f'<path d="{_SWEEP}" fill="none" stroke="url(#ss-sweep-line)" stroke-width="2" '
        'vector-effect="non-scaling-stroke"/>'
        "</svg>"
    )
