"""Static HTML for the Stadium Scout shell: sidebar, header, footer and the
Plan / Explore / About panels. Nothing here changes while the app runs."""

from __future__ import annotations

import html
import json
from typing import Dict, Iterable

from . import art
from .clubs import random_choices

# The menu, in the order shown in the sidebar: (view id, label, icon).
NAV_ITEMS = (
    ("discover", "Discover", art.ICON_DISCOVER),
    ("plan", "Plan", art.ICON_PLAN),
    ("explore", "Explore", art.ICON_EXPLORE),
    ("about", "About", art.ICON_ABOUT),
)

# Quick picks on the Explore panel. `stadium` is what gets sent to the map
# search, so it includes the city to keep geocoding unambiguous.
FEATURED_STADIUMS = (
    {"name": "Emirates Stadium", "team": "Arsenal FC", "city": "London",
     "stadium": "Emirates Stadium, London"},
    {"name": "Wembley Stadium", "team": "England", "city": "London",
     "stadium": "Wembley Stadium, London"},
    {"name": "Old Trafford", "team": "Manchester United", "city": "Manchester",
     "stadium": "Old Trafford, Manchester"},
    {"name": "Anfield", "team": "Liverpool FC", "city": "Liverpool",
     "stadium": "Anfield, Liverpool"},
    {"name": "Camp Nou", "team": "FC Barcelona", "city": "Barcelona",
     "stadium": "Camp Nou, Barcelona"},
    {"name": "Santiago Bernabéu", "team": "Real Madrid", "city": "Madrid",
     "stadium": "Santiago Bernabéu Stadium, Madrid"},
    {"name": "Allianz Arena", "team": "FC Bayern Munich", "city": "Munich",
     "stadium": "Allianz Arena, Munich"},
    {"name": "Mercedes-Benz Stadium", "team": "Atlanta United FC", "city": "Atlanta",
     "stadium": "Mercedes-Benz Stadium, Atlanta"},
)


def _nav_html() -> str:
    items = []
    for index, (view, label, icon) in enumerate(NAV_ITEMS):
        # Discover is the view shown first.
        css_class = "ss-nav__item is-active" if index == 0 else "ss-nav__item"
        current = ' aria-current="page"' if index == 0 else ""
        items.append(
            f'<button type="button" class="{css_class}" data-ss-nav="{view}"{current}>'
            f'<span class="ss-nav__icon">{icon}</span>'
            f'<span class="ss-nav__label">{label}</span></button>'
        )
    return f'<nav class="ss-nav" aria-label="Sections">{"".join(items)}</nav>'


SIDEBAR_HTML = (
    '<div class="ss-sidebar ss-root">'
    '<div class="ss-sidebar__art" aria-hidden="true">'
    f'<div class="ss-sidebar__backdrop">{art.sidebar_backdrop()}</div>'
    f'<div class="ss-sidebar__stadium">{art.stadium_wireframe()}</div>'
    "</div>"
    f"{_nav_html()}"
    '<div class="ss-sidebar__spacer"></div>'
    '<div class="ss-promo">'
    f'<div class="ss-promo__scene" aria-hidden="true">{art.promo_scene()}</div>'
    '<svg class="ss-promo__trail" viewBox="0 0 216 235" aria-hidden="true" focusable="false">'
    '<path d="M112 160Q152 140 172 73" fill="none" stroke="#9cf0c4" stroke-opacity=".42" '
    'stroke-width="1.3" stroke-linecap="round" stroke-dasharray=".1 6"/></svg>'
    f'<span class="ss-promo__plane" aria-hidden="true">{art.ICON_PLANE}</span>'
    '<p class="ss-promo__text">Football.<br>Travel.<br>Discover.</p>'
    "</div>"
    "</div>"
)

HEADER_HTML = (
    '<div class="ss-header ss-root">'
    f"{art.header_frame()}"
    '<div class="ss-brand">'
    '<span class="ss-brand__logo" aria-hidden="true"></span>'
    '<div class="ss-brand__text">'
    '<h1 class="ss-brand__title">Stadium Scout</h1>'
    '<p class="ss-brand__tagline">Your Football Travel Companion</p>'
    "</div></div></div>"
)

FOOTER_HTML = (
    '<div class="ss-footer ss-root">'
    '<span class="ss-footer__ball" aria-hidden="true"></span>'
    "<span>Stadium Scout · Human approval required for searches</span>"
    "</div>"
)


def _stadium_cards(stadiums: Iterable[Dict[str, str]]) -> str:
    cards = []
    for stadium in stadiums:
        name = html.escape(stadium["name"])
        team = html.escape(stadium["team"])
        city = html.escape(stadium["city"])
        cards.append(
            '<button type="button" class="ss-card" data-ss-action="pick-stadium" '
            f'data-stadium="{html.escape(stadium["stadium"], quote=True)}" '
            f'data-team="{html.escape(stadium["team"], quote=True)}">'
            f'<span class="ss-card__icon">{art.ICON_STADIUM}</span>'
            f'<span class="ss-card__name">{name}</span>'
            f'<span class="ss-card__meta">{team} · {city}</span>'
            "</button>"
        )
    return "".join(cards)


def _random_button(action: str, label: str) -> str:
    """A small "Random" button beside a Plan form label (Premier League, La Liga,
    Serie A and Bundesliga clubs; see clubs.py)."""
    return (f'<button type="button" class="ss-field__random" data-ss-action="{action}" '
            f'aria-label="{label}" title="{label}">{art.ICON_DICE}Random</button>')


def views_html(
    *,
    max_turns: int,
    max_tool_calls: int,
    max_radius: int,
    default_radius: int,
    stadiums: Iterable[Dict[str, str]] = FEATURED_STADIUMS,
) -> str:
    """The Plan, Explore and About panels (only one is visible at a time)."""
    unit = "mile" if default_radius == 1 else "miles"
    plan = (
        '<section class="ss-view ss-view--plan" aria-labelledby="ss-plan-title">'
        '<h2 class="ss-view__title" id="ss-plan-title">Plan your matchday</h2>'
        '<p class="ss-view__lede">Tell the scout where you are headed, or look up your '
        "team's fixtures and plan around a real match. You will see the exact Google Maps "
        "search and approve it before anything runs.</p>"
        '<form class="ss-form" id="ss-plan-form" novalidate '
        f'data-random="{html.escape(json.dumps(random_choices()), quote=True)}">'
        '<div class="ss-field"><span class="ss-field__label">'
        '<label for="ss-plan-stadium">Stadium</label>'
        + _random_button("random-stadium", "Pick a random stadium")
        + "</span>"
        '<input class="ss-input" id="ss-plan-stadium" name="stadium" type="text" maxlength="80" '
        'autocomplete="off" placeholder="Emirates Stadium, London"></div>'
        '<div class="ss-field"><span class="ss-field__label">'
        '<label for="ss-plan-team">Team you support</label>'
        + _random_button("random-team", "Pick a random team")
        + "</span>"
        '<input class="ss-input" id="ss-plan-team" name="team" type="text" maxlength="60" '
        'autocomplete="off" placeholder="Arsenal FC"></div>'
        '<label class="ss-field"><span class="ss-field__label">Visit date (optional)</span>'
        '<input class="ss-input" name="visit_date" type="date"></label>'
        '<label class="ss-field"><span class="ss-field__label">Arrival time (optional)</span>'
        '<input class="ss-input" name="visit_time" type="time"></label>'
        '<label class="ss-field ss-field--wide"><span class="ss-field__label">Search radius'
        f'<output class="ss-field__value" id="ss-plan-radius-out">{default_radius} {unit}'
        "</output></span>"
        '<input class="ss-range" id="ss-plan-radius" name="radius" type="range" min="1" '
        f'max="{max_radius}" step="1" value="{default_radius}"></label>'
        '<div class="ss-form__actions">'
        f'<button type="submit" class="ss-btn ss-btn--approve">{art.ICON_SEARCH}'
        "Prepare search</button>"
        '<button type="button" class="ss-btn ss-btn--ghost" data-ss-action="team-fixtures">'
        f"{art.ICON_PLAN}Show this team's fixtures</button>"
        '<p class="ss-form__hint" role="alert"></p>'
        "</div></form></section>"
    )
    explore = (
        '<section class="ss-view ss-view--explore" aria-labelledby="ss-explore-title">'
        '<h2 class="ss-view__title" id="ss-explore-title">Explore famous grounds</h2>'
        '<p class="ss-view__lede">Pick a stadium to start a plan. You can change the team '
        "and radius before anything is searched.</p>"
        f'<div class="ss-grid">{_stadium_cards(stadiums)}</div>'
        "</section>"
    )
    about = (
        '<section class="ss-view ss-view--about" aria-labelledby="ss-about-title">'
        '<h2 class="ss-view__title" id="ss-about-title">About Stadium Scout</h2>'
        '<p class="ss-view__lede">Discover food, attractions, and useful places around '
        "your favourite football stadiums.</p>"
        '<div class="ss-about">'
        '<ol class="ss-steps">'
        "<li><strong>You ask.</strong> Share the stadium you are visiting and the team "
        "you support, or ask for a team's fixtures (<em>Schedule: Arsenal</em>) and pick a "
        "match.</li>"
        "<li><strong>It researches.</strong> A read-only web search gathers stadium and "
        "team context.</li>"
        "<li><strong>You approve.</strong> The exact Google Maps search is shown first. "
        "Nothing is searched until you press Approve.</li>"
        "</ol>"
        '<div class="ss-about__notes">'
        '<div class="ss-note"><h3>Privacy &amp; safety</h3>'
        "<p>This demo uses read-only public web, map and match-schedule searches "
        "(game checks from API-Football, with TheSportsDB for dates further ahead). It does not make "
        "reservations, purchases, payments, or contact businesses. Each browser session "
        "has separate in-memory conversation history. Do not enter private or sensitive "
        "information.</p></div>"
        '<div class="ss-note"><h3>Session limits</h3>'
        f"<p>Each session allows up to {max_turns} turns and {max_tool_calls} tool calls, "
        f"with a search radius of 1 to {max_radius} miles.</p>"
        '<button type="button" class="ss-btn ss-btn--ghost" data-ss-action="new-session">'
        f"{art.ICON_REFRESH}Start a new session</button></div>"
        "</div></div></section>"
    )
    return f'<div class="ss-views ss-root">{plan}{explore}{about}</div>'
