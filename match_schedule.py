"""Match schedules for Stadium Scout, from TheSportsDB.

TheSportsDB has a free public API (key "123", no sign-up). This module uses
it read-only to answer "when and where does my team play?", so a trip can be
planned around a real fixture: the venue becomes the stadium for the Google
Maps search, and the kick-off time is given to the itinerary writer.

Standard library only. Try it on its own:

    python match_schedule.py "Schedule: Arsenal"
    python match_schedule.py "Event ID: 441613"
    python match_schedule.py "Match: Liverpool vs Swansea | Date: 2014-12-29"

Free-key limits: 30 requests a minute, and one "next match" per team. To get
a proper list, the team's next league fixtures are also read from the next
few league rounds. Responses are cached for 10 minutes.
"""

from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import quote, quote_plus, urlencode
from urllib.request import Request, urlopen

try:
    from zoneinfo import ZoneInfo
except ImportError:  # Python < 3.9
    ZoneInfo = None  # type: ignore

import guardrails as guard  # request throttle and key-safe logging

API_ROOT = "https://www.thesportsdb.com/api/v1/json"
MAX_FIXTURES = 5        # fixtures shown for a team
ROUNDS_AHEAD = 3        # league rounds read after the next match's round
CACHE_SECONDS = 600     # fixtures
STATIC_CACHE_SECONDS = 86400  # teams and venues rarely change
TIMEOUT_SECONDS = 12

# TheSportsDB's free key allows 30 requests a minute; stay just under it so a
# busy moment gets a clear message instead of a 429 from the server.
MAX_REQUESTS_PER_MINUTE = int(os.getenv("THESPORTSDB_REQUESTS_PER_MINUTE", "28"))
requests_per_minute = guard.RateLimiter(MAX_REQUESTS_PER_MINUTE, 60)


class ScheduleError(Exception):
    """A lookup problem worth showing to the visitor as-is."""


class TeamNotFound(ScheduleError):
    """TheSportsDB has no football team by that name (another source may)."""


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------

_cache: Dict[str, Any] = {}
_cache_lock = threading.Lock()


def _api(endpoint: str, **params: Any) -> Dict[str, Any]:
    """GET one TheSportsDB endpoint and return its JSON object (cached)."""
    key = os.getenv("THESPORTSDB_API_KEY", "").strip() or "123"
    url = f"{API_ROOT}/{quote(key)}/{endpoint}?{urlencode(params)}"
    now = time.time()
    keep = STATIC_CACHE_SECONDS if endpoint in ("searchteams.php", "lookupvenue.php") else CACHE_SECONDS
    with _cache_lock:
        hit = _cache.get(url)
        if hit and now - hit[0] < keep:
            return hit[1]

    if not requests_per_minute.allow("thesportsdb"):
        raise ScheduleError(
            "Stadium Scout is making a lot of fixture lookups right now. "
            "Please wait a minute and try again."
        )
    request = Request(url, headers={"User-Agent": "StadiumScout/1.0",
                                    "Accept": "application/json"})
    try:
        with urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            body = response.read().decode("utf-8", errors="replace")
    except HTTPError as exc:
        if exc.code == 429:
            raise ScheduleError(
                "TheSportsDB's free key allows 30 requests a minute and that limit "
                "was reached. Please wait a minute and try again."
            ) from exc
        raise ScheduleError(f"TheSportsDB returned an error (HTTP {exc.code}).") from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise ScheduleError(
            "I couldn't reach TheSportsDB just now. Check the internet connection "
            "and try again."
        ) from exc

    try:
        data = json.loads(body) if body.strip() else {}
    except ValueError as exc:
        raise ScheduleError("TheSportsDB sent a response I couldn't read.") from exc
    data = data if isinstance(data, dict) else {}
    with _cache_lock:
        _cache[url] = (now, data)
    return data


def _quietly(call: Callable[[], Dict[str, Any]]) -> Dict[str, Any]:
    """Run an optional lookup; a failure just means less detail."""
    try:
        return call()
    except ScheduleError:
        return {}


# ---------------------------------------------------------------------------
# Understanding the visitor's message
# ---------------------------------------------------------------------------

_DATE = r"(\d{4}-\d{2}-\d{2})"
_VS = r"\s+(?:vs\.?|v\.?|versus|against)\s+"
_PRONOUNS = {"they", "them", "it", "we", "us", "you", "he", "she", "my team",
             "our team", "the team", "team", "what", "who", "which"}
_SUFFIX = re.compile(r"\s+(?:a\.?f\.?c|f\.?c|c\.?f|s\.?c)\.?$", re.IGNORECASE)
# Club-type words in front of a name: "FC Barcelona", "AC Milan", "1. FC Köln",
# "SS Lazio". TheSportsDB and API-Football often list the club without them.
_PREFIX = re.compile(
    r"^(?:1\.?\s*)?(?:a\.?f\.?c|a\.?c\.?f|f\.?c|c\.?f|s\.?c|a\.?c|a\.?s|s\.?s\.?c?|u\.?s|r\.?c\.?d|"
    r"c\.?a|u\.?d|t\.?s\.?g|v\.?f\.?[bl]|f\.?s\.?v|r\.?b)\.?\s+(?=\S)", re.IGNORECASE)


# Women's, youth and reserve sides ("Brighton WFC", "Como 1907 Women", "Real Madrid B").
_NOT_FIRST_TEAM = re.compile(r"\b(?:women|womens|ladies|wfc|lfc|u\d{2}|ii|b|reserves?|youth)\b"
                             r"|-[a-z]{2}$", re.IGNORECASE)


def plain_club_name(name: str) -> str:
    """The club name without club-type words at either end:
    "FC Barcelona" -> "Barcelona", "Arsenal FC" -> "Arsenal". A name that is
    nothing but such words is returned unchanged."""
    name = (name or "").strip()
    plain = _PREFIX.sub("", _SUFFIX.sub("", name)).strip()
    return plain or name

_TEAM_PATTERNS = [
    # "Schedule: Arsenal", "Fixtures: Real Madrid"
    r"^\s*(?:schedule|fixtures?|games|matches)\s*(?:for|of)?\s*:\s*(.+)$",
    # "fixtures for Arsenal", "show me the schedule of Liverpool"
    r"\b(?:schedule|fixtures|fixture list)\s+(?:for|of)\s+(.+)$",
    # "when does Arsenal play next?", "when do Liverpool play?"
    r"\bwhen\s+(?:do|does|are|is)\s+(.+?)\s+(?:play|playing)\b",
    # "next match for Arsenal"
    r"\b(?:next|upcoming)\s+(?:games?|match(?:es)?|fixtures?)\s+(?:for|of)\s+(.+)$",
    # "next Arsenal game", "upcoming Liverpool fixtures"
    r"\b(?:next|upcoming)\s+(.+?)\s+(?:home\s+)?(?:games?|match(?:es)?|fixtures?)\b",
    # "Arsenal fixtures", "What are Arsenal's upcoming matches?"
    r"(?:^|\b(?:are|is|show|get|find|list)\s+)(.+?)(?:'s|’s)?\s+(?:schedule|fixtures|"
    r"fixture list|next (?:games?|match(?:es)?|fixtures?)|upcoming (?:games|matches|fixtures))\b",
]


def _clean_team(text: str) -> Optional[str]:
    text = re.sub(r"[?!.,;:]+$", "", text.strip()).strip(" '\"`*")
    text = re.sub(
        r"^(?:(?:what|which|when|where)\s+(?:are|is)\s+|(?:show|get|find|list|give)\s+(?:me\s+)?)",
        "", text, flags=re.IGNORECASE,
    )
    text = re.sub(r"^(?:the)\s+", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+(?:next|please|now)$", "", text, flags=re.IGNORECASE)
    if not text or len(text) > 60 or text.lower() in _PRONOUNS or "|" in text:
        return None
    return text


def _valid_date(value: str) -> bool:
    try:
        datetime.strptime(value, "%Y-%m-%d")
        return True
    except ValueError:
        return False


def parse_schedule_request(message: str) -> Optional[Dict[str, str]]:
    """Recognise a fixture question. Returns None when the message is not one.

    {"kind": "team", "team": ...}                      "Schedule: Arsenal"
    {"kind": "event", "event_id": ...}                 "Event ID: 441613"
    {"kind": "match", "home": ..., "away": ..., "date": ...}
    {"kind": "error", "error": ...}                    recognised but incomplete
    """
    text = (message or "").strip()
    if not text or len(text) > 300:
        return None

    event = re.search(r"\bevent\s*(?:id)?\s*[:#]?\s*(\d{4,10})\b", text, re.IGNORECASE)
    if event:
        return {"kind": "event", "event_id": event.group(1)}

    match = re.search(
        rf"^\s*match\s*:\s*(.+?){_VS}(.+?)\s*(?:[|;,]\s*date\s*:\s*(\S+))?\s*$",
        text, re.IGNORECASE,
    ) or re.search(
        rf"\b(?:where|when)\s+(?:is|was|are|were)\s+(.+?){_VS}(.+?)\s+on\s+(\S+?)[?.!]*$",
        text, re.IGNORECASE,
    )
    if match:
        home, away = _clean_team(match.group(1)), _clean_team(match.group(2))
        date = (match.group(3) or "").strip(" ?.!")
        if not home or not away:
            return None
        if not date:
            return {"kind": "error", "error": (
                "Which date is that match? Send it as "
                "`Match: HOME vs AWAY | Date: YYYY-MM-DD`, give the event ID, or ask for "
                f"`Schedule: {home}` to see upcoming fixtures."
            )}
        if not _valid_date(date):
            return {"kind": "error", "error": (
                f"“{date}” isn't a valid date. Please use the YYYY-MM-DD format, "
                "for example 2026-11-29."
            )}
        return {"kind": "match", "home": home, "away": away, "date": date}

    for pattern in _TEAM_PATTERNS:
        found = re.search(pattern, text, re.IGNORECASE)
        if found:
            team = _clean_team(found.group(1))
            if team:
                return {"kind": "team", "team": team}
    return None


def parse_plan_match(message: str) -> Optional[str]:
    """Event ID from "Plan match 2494100: ..." (sent by the Plan this match button)."""
    found = re.match(r"^\s*plan\s+(?:this\s+)?match\s*#?\s*((?:af)?\d{4,10})\b",
                     message or "", re.IGNORECASE)
    return found.group(1).lower() if found else None


# ---------------------------------------------------------------------------
# Lookups
# ---------------------------------------------------------------------------

def _simplify(name: str) -> str:
    name = plain_club_name(name)
    return re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()


def find_team(name: str) -> Dict[str, Any]:
    """The football team TheSportsDB knows by this name."""
    wanted = _simplify(name)
    tries = [_SUFFIX.sub("", name.strip()), name.strip(), plain_club_name(name)]
    fallback = None
    for query in dict.fromkeys(t for t in tries if t):
        teams = _api("searchteams.php", t=query).get("teams") or []
        soccer = [t for t in teams if (t.get("strSport") or "") == "Soccer"]
        for team in soccer:
            names = [team.get("strTeam") or ""]
            names += (team.get("strTeamAlternate") or "").split(",")
            if wanted in {_simplify(n) for n in names if n.strip()}:
                return team
        for team in soccer:
            # A looser match ("Como 1907" in "Como 1907 Women") must be a first
            # team, unless the visitor asked for a women's or youth side.
            other_side = (_NOT_FIRST_TEAM.search(team.get("strTeam") or "")
                          and not _NOT_FIRST_TEAM.search(name))
            if fallback is None and wanted and not other_side and wanted in _simplify(team.get("strTeam") or ""):
                fallback = team
    if fallback:
        return fallback
    raise TeamNotFound(
        f"I couldn't find a football team called “{name}” on TheSportsDB. "
        "Try the club's usual name, for example “Arsenal” or “Real Madrid”."
    )


def _kickoff(event: Dict[str, Any]) -> Optional[datetime]:
    stamp = (event.get("strTimestamp") or "").strip()
    if not stamp and event.get("dateEvent"):
        stamp = f"{event['dateEvent']}T{(event.get('strTime') or '00:00:00')[:8]}"
    try:
        moment = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except ValueError:
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def _fixture(event: Dict[str, Any], for_team: str = "") -> Dict[str, Any]:
    kickoff = _kickoff(event)
    home = event.get("strHomeTeam") or ""
    away = event.get("strAwayTeam") or ""
    time_text = (event.get("strTime") or "").strip()
    return {
        "id": str(event.get("idEvent") or ""),
        "event": event.get("strEvent") or f"{home} vs {away}",
        "home": home,
        "away": away,
        "home_id": str(event.get("idHomeTeam") or ""),
        "away_id": str(event.get("idAwayTeam") or ""),
        "league": event.get("strLeague") or "",
        "round": str(event.get("intRound") or ""),
        "season": event.get("strSeason") or "",
        "kickoff": kickoff.isoformat() if kickoff else "",
        "date": event.get("dateEvent") or "",
        "time_known": bool(time_text) and time_text not in ("00:00:00", "00:00"),
        "status": event.get("strStatus") or "",
        "score": (
            f"{event['intHomeScore']}–{event['intAwayScore']}"
            if event.get("intHomeScore") not in (None, "") else ""
        ),
        "venue": event.get("strVenue") or "",
        "venue_id": str(event.get("idVenue") or ""),
        "venue_alternate": "",
        "city": event.get("strCity") or "",
        "country": event.get("strCountry") or "",
        "for_team": for_team,
        "source_url": f"https://www.thesportsdb.com/event/{event.get('idEvent')}",
    }


def _add_venue_details(fixtures: List[Dict[str, Any]]) -> None:
    """Fill in the venue's town (the fixture record often leaves it out)."""
    ids = sorted({f["venue_id"] for f in fixtures if f["venue_id"] and f["venue_id"] != "0"})

    def venue(venue_id: str) -> Dict[str, Any]:
        found = _quietly(lambda: _api("lookupvenue.php", id=venue_id)).get("venues") or []
        return found[0] if found else {}

    with ThreadPoolExecutor(max_workers=4) as pool:
        details = dict(zip(ids, pool.map(venue, ids)))
    for fixture in fixtures:
        info = details.get(fixture["venue_id"]) or {}
        fixture["venue"] = fixture["venue"] or info.get("strVenue") or ""
        fixture["city"] = fixture["city"] or (info.get("strLocation") or "").strip()
        fixture["country"] = fixture["country"] or info.get("strCountry") or ""
        fixture["capacity"] = info.get("intCapacity") or ""
        # Other names for the ground, e.g. "Gtech Community Stadium" for
        # "Brentford Community Stadium" (sponsor names change).
        fixture["venue_alternate"] = (info.get("strVenueAlternate") or "").strip()
        fixture["maps_url"] = (
            "https://www.google.com/maps/search/?api=1&query=" + quote_plus(place_text(fixture))
            if fixture["venue"] else ""
        )


def team_schedule(name: str, limit: int = MAX_FIXTURES) -> Dict[str, Any]:
    """Upcoming fixtures for a team, soonest first."""
    team = find_team(name)
    team_id, team_name = str(team.get("idTeam")), team.get("strTeam") or name
    events = list(_api("eventsnext.php", id=team_id).get("events") or [])

    # The free key gives one "next" event, so also read the next league rounds.
    league_id = str(team.get("idLeague") or "")
    season, current_round = "", 0
    for event in events:
        if str(event.get("idLeague")) == league_id and str(event.get("intRound") or "").isdigit():
            season, current_round = event.get("strSeason") or "", int(event["intRound"])
            break
    if not current_round and league_id:
        upcoming = _quietly(lambda: _api("eventsnextleague.php", id=league_id)).get("events") or []
        if upcoming and str(upcoming[0].get("intRound") or "").isdigit():
            season, current_round = upcoming[0].get("strSeason") or "", int(upcoming[0]["intRound"])
    if current_round and season:
        def league_round(number: int) -> Dict[str, Any]:
            return _quietly(lambda: _api("eventsround.php", id=league_id, r=number, s=season))

        first = current_round + 1 if any(
            str(e.get("intRound")) == str(current_round) and str(e.get("idLeague")) == league_id
            for e in events
        ) else current_round
        with ThreadPoolExecutor(max_workers=4) as pool:
            for data in pool.map(league_round, range(first, first + ROUNDS_AHEAD)):
                events += [
                    e for e in data.get("events") or []
                    if team_id in (str(e.get("idHomeTeam")), str(e.get("idAwayTeam")))
                ]

    cutoff = datetime.now(timezone.utc) - timedelta(hours=3)
    fixtures: Dict[str, Dict[str, Any]] = {}
    for event in events:
        fixture = _fixture(event, for_team=team_name)
        kickoff = _kickoff(event)
        if fixture["id"] and kickoff and kickoff >= cutoff:
            fixtures.setdefault(fixture["id"], fixture)
    ordered = sorted(fixtures.values(), key=lambda f: f["kickoff"])[:limit]
    _add_venue_details(ordered)

    result: Dict[str, Any] = {
        "ok": bool(ordered), "kind": "team", "team": team_name, "fixtures": ordered,
        "title": f"Upcoming fixtures for {team_name}", "source": "TheSportsDB",
    }
    if not ordered:
        result["error"] = (
            f"TheSportsDB has no upcoming fixtures listed for {team_name} right now "
            "(the season may be over, or the schedule not yet published)."
        )
    return result


def _same_team(a: str, b: str) -> bool:
    a, b = _simplify(a), _simplify(b)
    return bool(a and b) and (a == b or a in b or b in a)


def event_by_id(event_id: str) -> Dict[str, Any]:
    events = _api("lookupevent.php", id=event_id).get("events") or []
    event = next((e for e in events if str(e.get("idEvent")) == str(event_id)), None)
    if not event:
        raise ScheduleError(f"TheSportsDB has no match with event ID {event_id}.")
    fixtures = [_fixture(event, for_team=event.get("strHomeTeam") or "")]
    _add_venue_details(fixtures)
    return {"ok": True, "kind": "event", "fixtures": fixtures, "title": "Match details"}


def match_on_date(home: str, away: str, date: str) -> Dict[str, Any]:
    query = f"{home.strip()}_vs_{away.strip()}".replace(" ", "_")
    events = _api("searchevents.php", e=query, d=date).get("event") or []
    events += _api("eventsday.php", d=date, s="Soccer").get("events") or []
    event = next((
        e for e in events
        if e.get("dateEvent") == date
        and _same_team(e.get("strHomeTeam") or "", home)
        and _same_team(e.get("strAwayTeam") or "", away)
    ), None)
    if not event:
        raise ScheduleError(
            f"I couldn't find {home} vs {away} on {date}. Check the date, the team names "
            "and the home/away order (home team first), or use the event ID."
        )
    fixtures = [_fixture(event, for_team=event.get("strHomeTeam") or home)]
    _add_venue_details(fixtures)
    return {"ok": True, "kind": "match", "fixtures": fixtures, "title": "Match details"}


def lookup(request: Dict[str, str]) -> Dict[str, Any]:
    """Run a request from parse_schedule_request. Never raises."""
    try:
        kind = request.get("kind")
        if kind == "team":
            return team_schedule(request["team"])
        if kind == "event":
            return event_by_id(request["event_id"])
        if kind == "match":
            return match_on_date(request["home"], request["away"], request["date"])
        return {"ok": False, "fixtures": [], "error": request.get("error", "Unknown request.")}
    except TeamNotFound as exc:
        return {"ok": False, "fixtures": [], "error": str(exc), "team_not_found": True}
    except ScheduleError as exc:
        return {"ok": False, "fixtures": [], "error": str(exc)}
    except Exception as exc:  # unexpected data shape: report, don't crash the chat
        guard.log(f"[Schedule warning] {exc!r}")
        return {"ok": False, "fixtures": [], "error": "The fixture lookup failed unexpectedly."}


# ---------------------------------------------------------------------------
# Wording
# ---------------------------------------------------------------------------

def is_upcoming(fixture: Dict[str, Any]) -> bool:
    try:
        kickoff = datetime.fromisoformat(fixture.get("kickoff") or "")
    except ValueError:
        return False
    return kickoff >= datetime.now(timezone.utc) - timedelta(hours=3)


def local_kickoff(fixture: Dict[str, Any]) -> Optional[datetime]:
    """The kick-off in the stadium's time zone (fixture["timezone"]), else UTC."""
    try:
        kickoff = datetime.fromisoformat(fixture.get("kickoff") or "")
    except ValueError:
        return None
    zone = fixture.get("timezone") or ""
    if zone and zone != "UTC" and ZoneInfo is not None:
        try:
            return kickoff.astimezone(ZoneInfo(zone))
        except Exception:
            pass
    return kickoff.astimezone(timezone.utc) if kickoff.tzinfo else kickoff


def is_local_time(fixture: Dict[str, Any]) -> bool:
    kickoff = local_kickoff(fixture)
    return bool(kickoff and kickoff.tzinfo and str(kickoff.tzinfo) not in ("UTC", "UTC+00:00"))


def when_text(fixture: Dict[str, Any]) -> str:
    """"Sat 21 Nov 2026 · 17:30 local time (Europe/London)", or "... 17:30 UTC"
    when the stadium's time zone isn't known (TheSportsDB's times are UTC)."""
    kickoff = local_kickoff(fixture)
    if kickoff is None:
        return fixture.get("date") or "Date to be confirmed"
    day = f"{kickoff:%a} {kickoff.day} {kickoff:%b %Y}"
    if not fixture.get("time_known"):
        return f"{day} · time TBC"
    zone = f"local time ({fixture['timezone']})" if is_local_time(fixture) else "UTC"
    return f"{day} · {kickoff:%H:%M} {zone}"


def place_text(fixture: Dict[str, Any]) -> str:
    """"Anfield, Liverpool, England" (venue, town, country without repeats)."""
    parts: List[str] = []
    pieces = [fixture.get("venue") or ""] + (fixture.get("city") or "").split(",")
    for piece in pieces + [fixture.get("country") or ""]:
        piece = piece.strip()
        if piece and piece.lower() not in {p.lower() for p in parts}:
            parts.append(piece)
    return ", ".join(parts) or "Venue not listed"


def competition_text(fixture: Dict[str, Any]) -> str:
    league = fixture.get("league") or ""
    return f"{league} · Round {fixture['round']}" if league and fixture.get("round") else league


def trip_request(fixture: Dict[str, Any], radius: int) -> Optional[str]:
    """The structured trip request the agent already understands."""
    if not (fixture.get("venue") or "").strip():
        return None
    stadium = place_text(fixture).replace("|", " ")
    team = (fixture.get("for_team") or fixture.get("home") or "").replace("|", " ").strip()
    return f"Stadium: {stadium} | Team: {team} | Radius: {radius}"


def fixture_context(fixture: Dict[str, Any]) -> str:
    """Facts given to the itinerary writer."""
    return (
        f"Confirmed fixture ({fixture.get('source') or 'TheSportsDB'}):\n"
        f"- Match: {fixture.get('event')}\n"
        f"- Competition: {competition_text(fixture) or 'not listed'}\n"
        f"- Kick-off: {when_text(fixture)}\n"
        f"- Venue: {place_text(fixture)}\n"
        "Plan the itinerary around this kick-off: food and drinks before the match, "
        "arriving at the stadium about an hour early, and something for afterwards."
    )


def format_schedule(result: Dict[str, Any]) -> str:
    """Markdown version of a lookup result (chat history and plain clients)."""
    if not result.get("ok"):
        return result.get("error") or "No fixtures found."
    lines = [f"**{result.get('title', 'Fixtures')}** (source: {result.get('source') or 'TheSportsDB'})", ""]
    for number, fixture in enumerate(result["fixtures"], start=1):
        score = f" · Full time {fixture['score']}" if fixture.get("score") else ""
        lines.append(
            f"{number}. **{fixture['event']}** — {when_text(fixture)}{score} · "
            f"{competition_text(fixture) or 'Competition not listed'} · {place_text(fixture)} "
            f"(event ID {fixture['id']})"
        )
    if any(is_upcoming(f) for f in result["fixtures"]):
        lines += ["", "To plan a trip around one, send `Plan match <event ID>`."]
    return "\n".join(lines)


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "Schedule: Arsenal"
    parsed = parse_schedule_request(question)
    if parsed is None:
        print("Not a fixture question. Try: Schedule: Arsenal")
        sys.exit(1)
    print(format_schedule(lookup(parsed)))
