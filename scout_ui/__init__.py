"""Stadium Scout interface kit.

This package is the presentation layer only: the HTML shell (sidebar, header,
footer, extra panels), the stylesheet, the browser script, the artwork and
the chat renderer. It knows nothing about the agent, so the agent's logic and
its human-approval gate stay in the main application file.

    style.css   every colour, size and layout rule
    app.js      menu switching and the buttons drawn inside chat bubbles
    art.py      SVG artwork (football, icons, wireframe stadium, skyline)
    markup.py   static HTML for the sidebar, header, footer and panels
    chat.py     chat transcript + proposal card rendering
    banner.py   random stadium photo for the banner
"""

from __future__ import annotations

import inspect
import re
from pathlib import Path
from typing import Any, Dict, Tuple

import gradio as gr

from . import art
from .banner import PLACEHOLDER_HTML as BANNER_PLACEHOLDER_HTML
from .banner import list_images, random_banner_html
from .chat import (
    last_assistant_index, render_chat, render_markdown, render_online, stamp_proposal,
)
from .clubs import correct_team
from .markup import FEATURED_STADIUMS, FOOTER_HTML, HEADER_HTML, SIDEBAR_HTML, views_html
from .theme import team_theme, theme_from_colours

__all__ = [
    "BANNER_PLACEHOLDER_HTML", "BOOT_JS", "CSS", "correct_team", "FEATURED_STADIUMS", "FOOTER_HTML",
    "HEAD", "HEADER_HTML", "PLAN_MESSAGE_JS", "SIDEBAR_HTML", "html", "last_assistant_index",
    "list_images",
    "page_options", "random_banner_html", "render_chat", "render_markdown",
    "render_online", "stamp_proposal", "team_theme", "theme_from_colours", "views_html",
]

_HERE = Path(__file__).resolve().parent

# Fonts used by the design (falls back to system fonts when offline).
HEAD = (
    '<link rel="preconnect" href="https://fonts.googleapis.com">'
    '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
    '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?'
    'family=Roboto:ital,wght@0,400;0,500;0,700;1,400;1,700;1,800&display=swap">'
    '<meta name="theme-color" content="#01150c">'
)

_UNIT = re.compile(r"(?<![\w.#-])(-?(?:\d+\.?\d*|\.\d+))u\b")


def _load_css() -> str:
    """Read style.css and expand its `u` shorthand.

    The stylesheet is written in mockup pixels: `21u` means "21 px in the
    1672 x 941 design". Each `Nu` becomes `calc(N * var(--u))`, and --u scales
    with the browser window, so the page keeps the mockup's proportions.
    """
    css = (_HERE / "style.css").read_text(encoding="utf-8")
    css = _UNIT.sub(r"calc(\1 * var(--u))", css)
    assets = (
        ":root{"
        f"--ss-ball:url('{art.data_uri(art.soccer_ball())}');"
        f"--ss-icon-send:url('{art.data_uri(art.ICON_SEND)}');"
        "}\n"
    )
    return assets + css


CSS = _load_css()

# Runs once in the browser when the page has loaded.
BOOT_JS = "() => {\n" + (_HERE / "app.js").read_text(encoding="utf-8") + "\n}"

# Runs in the browser just before the Plan form's request is sent: swaps in
# the message composed by the form as the first input (the other two inputs
# are session state, which Gradio fills in on the server).
PLAN_MESSAGE_JS = (
    "(_message, chat, session) => { const message = window.ssPlanMessage || ''; "
    "window.ssPlanMessage = ''; return [message, chat, session]; }"
)


def _accepts(function: Any, name: str) -> bool:
    return name in inspect.signature(function).parameters


def html(value: str = "", **options: Any) -> gr.HTML:
    """A bare gr.HTML block (no frame, padding or default styling).

    Adds the `ss-host` class that the stylesheet uses to hide Gradio's own
    wrappers, and only passes the options this Gradio version understands.
    """
    classes = options.pop("elem_classes", None) or []
    if isinstance(classes, str):
        classes = [classes]
    settings: Dict[str, Any] = {
        "container": False,
        "padding": False,
        "apply_default_css": False,
        "show_label": False,
        "elem_classes": ["ss-host", *classes],
    }
    settings.update(options)
    supported = {key: item for key, item in settings.items() if _accepts(gr.HTML.__init__, key)}
    return gr.HTML(value, **supported)


def page_options(theme: Any = None) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Split the page-level options into (gr.Blocks kwargs, launch kwargs).

    Gradio 5 takes the theme, CSS and <head> tags on gr.Blocks(...); Gradio 6
    moved them to launch(). Asking the installed version keeps both working.
    """
    options = {"theme": theme, "css": CSS, "head": HEAD}
    blocks_kwargs = {key: item for key, item in options.items()
                     if _accepts(gr.Blocks.__init__, key)}
    launch_kwargs = {key: item for key, item in options.items()
                     if key not in blocks_kwargs and _accepts(gr.Blocks.launch, key)}
    return blocks_kwargs, launch_kwargs
