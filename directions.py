"""Google Maps directions links for the itinerary table.

Each table row that goes somewhere new gets a "Directions" link from the
previous stop to that stop. The links are plain Google Maps URLs built from
names and addresses the app already has: no API request is made, so they
cost nothing. Google Maps works out the route, travel time and transit
options when the visitor opens one.

A row's stop is the Google Maps place it names, or the stadium when it
mentions the stadium or the kick-off. Rows that name neither (a "let the
crowds thin out" row, say) keep the previous stop and get no link.
"""

from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Optional
from urllib.parse import urlencode

DIRECTIONS_URL = "https://www.google.com/maps/dir/"
LINK_LABEL = "Directions"

_TABLE_ROW = re.compile(r"^\s*\|.*\|\s*$")
_TABLE_RULE = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(?:\|\s*:?-{2,}:?\s*)*\|?\s*$")
_AT_STADIUM = re.compile(r"\bstadium\b|\bkick[- ]?off\b|\bfinal whistle\b|\bground\b", re.IGNORECASE)


def _norm(text: str) -> str:
    return " " + re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip() + " "


def directions_url(origin: Optional[Dict[str, str]], destination: Dict[str, str]) -> str:
    """A Google Maps directions link. With no origin, Maps starts from the
    visitor's current location."""
    params = {"api": "1"}
    if origin:
        params["origin"] = origin["query"]
        if origin.get("place_id"):
            params["origin_place_id"] = origin["place_id"]
    params["destination"] = destination["query"]
    if destination.get("place_id"):
        params["destination_place_id"] = destination["place_id"]
    return DIRECTIONS_URL + "?" + urlencode(params)


def _stops(places: Iterable[Dict[str, Any]]) -> List[tuple]:
    """(normalised name, stop) for each Maps place, longest name first, so
    "The Crown & Anchor" wins over "The Crown"."""
    found = []
    for place in places:
        name = _norm(place.get("name", ""))
        if len(name.strip()) < 4:
            continue
        address = place.get("address", "")
        found.append((name, {
            "key": place.get("place_id") or name,
            "query": f"{place['name']}, {address}" if address else place["name"],
            "place_id": place.get("place_id") or "",
        }))
    found.sort(key=lambda item: -len(item[0]))
    return found


def add_directions(reply: str, places: Iterable[Dict[str, Any]], stadium: str) -> str:
    """Add a Directions link to the last cell of each itinerary table row that
    moves to a new stop. Text outside tables is left alone."""
    known = _stops(places)
    stadium_stop = {"key": "stadium", "query": stadium, "place_id": ""} if stadium else None
    lines = (reply or "").split("\n")
    previous: Optional[Dict[str, str]] = None
    for index, line in enumerate(lines):
        if not _TABLE_ROW.match(line) or _TABLE_RULE.match(line):
            continue
        following = lines[index + 1] if index + 1 < len(lines) else ""
        if _TABLE_RULE.match(following):            # the header row
            continue
        text = _norm(line)
        stop = next((s for name, s in known if name in text), None)
        if stop is None and stadium_stop and _AT_STADIUM.search(line):
            stop = stadium_stop
        if stop is None or (previous and stop["key"] == previous["key"]):
            continue
        link = f"[{LINK_LABEL}]({directions_url(previous, stop)})"
        body = line.rstrip()
        lines[index] = body[:-1].rstrip() + f" · {link} |"
        previous = stop
    return "\n".join(lines)
