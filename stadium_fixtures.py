"""Is there a game at this stadium on the visitor's date? (TheSportsDB, then API-Football)

Read-only. Given a stadium, a date, the visitor's team and (optionally) their
time, it checks in this order:

1. TheSportsDB (match_schedule.py): the visitor's team's upcoming fixtures,
   kept if one is at that stadium on that date. If a game is found, no other
   source is asked.
2. API-Football (key API_FOOTBALL_API_KEY in apifootball.env), only when
   TheSportsDB found nothing: it finds the stadium in API-Football's venue list
   and reads every fixture on that date (one request, cached), keeping the
   ones at that stadium.
3. For dates outside API-Football's free window (or if it fails): the teams
   that play at the stadium (API-Football's /teams?venue=, no date limit),
   checked on TheSportsDB. TheSportsDB's eventsday.php is only a last resort:
   on the free key it returns just 3 games for the whole world.

lookup_schedule() answers "Schedule: <team>" the same way round: TheSportsDB
first, and API-Football only when TheSportsDB has no team by that name.

It then builds a matchday timeline around the kick-off, or reports that there
is no game so the itinerary can be built around the visitor's own time.

Every game is labelled honestly: "kick-off confirmed" when the source gives a
time, "game listed, time TBC" when it doesn't. The kick-off timeline is only
built for a confirmed time.

Kick-offs are shown in the stadium's own time zone: the app geocodes the
stadium (see `geocoder`) and timezonefinder turns the coordinates into a zone
such as America/New_York. Without those, a country table is used, and
countries with several zones fall back to UTC.

Standard library only, apart from the optional timezonefinder. Try it on its own:

    python3 stadium_fixtures.py "Emirates Stadium, London" 2026-12-03 19:00

Free plan limits: 100 requests a day, and fixtures can only be read for a
short window of dates around today (API-Football says which). When a date is
outside that window, the result says the game could not be checked; it never
claims there is no game.
"""

from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
import unicodedata
from datetime import date as date_cls, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.error import HTTPError, URLError
from urllib.parse import quote_plus, urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen

try:
    from zoneinfo import ZoneInfo
except ImportError:  # Python < 3.9
    ZoneInfo = None  # type: ignore

import guardrails as guard  # daily call budget and key-safe logging
import match_schedule as sportsdb  # TheSportsDB fixtures (the fallback source)

ENV_FILE = Path(__file__).resolve().parent / "apifootball.env"
try:
    from dotenv import load_dotenv
    load_dotenv(ENV_FILE)
except ImportError:  # no python-dotenv: read KEY=value lines ourselves
    if ENV_FILE.exists():
        for _line in ENV_FILE.read_text().splitlines():
            if "=" in _line and not _line.lstrip().startswith("#"):
                _name, _value = _line.split("=", 1)
                os.environ.setdefault(_name.strip(), _value.strip().strip("'\""))

API_ROOT = "https://v3.football.api-sports.io"
TIMEOUT_SECONDS = 15

# The free plan allows 100 requests a day. Stop a little short, so the app
# never runs the key out (cached answers don't count).
API_FOOTBALL_DAILY_LIMIT = int(os.getenv("API_FOOTBALL_DAILY_LIMIT", "90"))
daily_budget = guard.DailyBudget(API_FOOTBALL_DAILY_LIMIT)
FIXTURE_CACHE_SECONDS = 600       # fixtures on a date
VENUE_CACHE_SECONDS = 86400       # venues rarely change
MATCH_LENGTH = timedelta(minutes=110)  # 90 minutes + half-time + stoppage time
FREE_WINDOW_SECONDS = 3 * 3600    # how long to trust the free plan's date window
MAX_SPORTSDB_TEAMS = 2            # team schedules read per check (TheSportsDB: 30 requests/min)
CONFIRMED, TIME_TBC = "kick-off confirmed", "game listed, time TBC"

# Countries with a single time zone, so kick-offs can be shown in local time.
# Anything else is shown in UTC and labelled as such.
COUNTRY_TIMEZONES = {
    "England": "Europe/London", "Scotland": "Europe/London", "Wales": "Europe/London",
    "Northern-Ireland": "Europe/London", "Ireland": "Europe/Dublin",
    "Spain": "Europe/Madrid", "Italy": "Europe/Rome", "Germany": "Europe/Berlin",
    "France": "Europe/Paris", "Netherlands": "Europe/Amsterdam",
    "Belgium": "Europe/Brussels", "Portugal": "Europe/Lisbon",
    "Switzerland": "Europe/Zurich", "Austria": "Europe/Vienna",
    "Denmark": "Europe/Copenhagen", "Sweden": "Europe/Stockholm",
    "Norway": "Europe/Oslo", "Poland": "Europe/Warsaw", "Czech-Republic": "Europe/Prague",
    "Greece": "Europe/Athens", "Turkey": "Europe/Istanbul", "Croatia": "Europe/Zagreb",
    "Serbia": "Europe/Belgrade", "Ukraine": "Europe/Kyiv", "Romania": "Europe/Bucharest",
    "Hungary": "Europe/Budapest", "Japan": "Asia/Tokyo", "South-Korea": "Asia/Seoul",
    "Saudi-Arabia": "Asia/Riyadh", "Qatar": "Asia/Qatar",
    "United-Arab-Emirates": "Asia/Dubai", "Egypt": "Africa/Cairo",
    "Morocco": "Africa/Casablanca", "South-Africa": "Africa/Johannesburg",
    "Nigeria": "Africa/Lagos", "Argentina": "America/Argentina/Buenos_Aires",
    "Colombia": "America/Bogota", "Chile": "America/Santiago", "Peru": "America/Lima",
    "Uruguay": "America/Montevideo",
}


class FixtureError(Exception):
    """A lookup problem worth showing to the visitor as-is."""

    def __init__(self, message: str, outside_window: bool = False):
        super().__init__(message)
        self.outside_window = outside_window


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------

_cache: Dict[str, Tuple[float, Any]] = {}
_cache_lock = threading.Lock()

# The date range the free plan accepts, learned from its own error message
# ("try from 2026-12-01 to 2026-12-03"), so later checks outside it skip
# straight to TheSportsDB without spending a request.
_free_window: Dict[str, Any] = {}


def outside_free_window(visit_date: str) -> bool:
    window = _free_window.get("range")
    if not window or time.time() - _free_window.get("learned", 0) > FREE_WINDOW_SECONDS:
        return False
    return not (window[0] <= visit_date <= window[1])


def api_key() -> str:
    return os.getenv("API_FOOTBALL_API_KEY", "").strip().strip("'\"")


def _api(endpoint: str, keep_seconds: int, **params: Any) -> List[Dict[str, Any]]:
    """GET one API-Football endpoint and return its "response" list (cached)."""
    key = api_key()
    if not key:
        raise FixtureError(
            "API-Football is not configured. Add API_FOOTBALL_API_KEY to apifootball.env."
        )
    url = f"{API_ROOT}/{endpoint}?{urlencode(params)}"
    now = time.time()
    with _cache_lock:
        hit = _cache.get(url)
        if hit and now - hit[0] < keep_seconds:
            return hit[1]

    if not daily_budget.take():
        raise FixtureError(
            "Stadium Scout has used today's API-Football allowance, so I'll check "
            "TheSportsDB instead."
        )
    request = Request(url, headers={"x-apisports-key": key, "Accept": "application/json"})
    try:
        with urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            data = json.loads(response.read().decode("utf-8", errors="replace") or "{}")
    except HTTPError as exc:
        if exc.code == 429:
            raise FixtureError(
                "API-Football's free plan allows only a few requests a minute and that "
                "limit was reached. Please wait a minute and try again."
            ) from exc
        raise FixtureError(f"API-Football returned an error (HTTP {exc.code}).") from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise FixtureError("I couldn't reach API-Football just now. Please try again.") from exc
    except ValueError as exc:
        raise FixtureError("API-Football sent a response I couldn't read.") from exc

    # API-Football reports problems (bad key, plan limits, daily quota) in
    # "errors" with HTTP 200: a list when empty, a dict when not.
    errors = data.get("errors") if isinstance(data, dict) else None
    if errors:
        messages = errors.values() if isinstance(errors, dict) else errors
        detail = " ".join(str(m) for m in messages)
        if isinstance(errors, dict) and "plan" in errors:
            window = re.search(r"from (\d{4}-\d{2}-\d{2}) to (\d{4}-\d{2}-\d{2})", detail)
            if window:
                _free_window.update(range=(window[1], window[2]), learned=time.time())
            raise FixtureError(f"API-Football's free plan can't check that date: {detail}",
                               outside_window=True)
        if isinstance(errors, dict) and ("requests" in errors or "rateLimit" in errors):
            raise FixtureError(f"API-Football's request limit was reached: {detail}")
        raise FixtureError(f"API-Football reported a problem: {detail}")

    result = data.get("response") or [] if isinstance(data, dict) else []
    with _cache_lock:
        _cache[url] = (now, result)
    return result


# ---------------------------------------------------------------------------
# Reading the visitor's date and time
# ---------------------------------------------------------------------------

_MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
_MONTH_RE = r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"

def _numeric_date(m: "re.Match[str]") -> Tuple[int, int, int]:
    """12-02-26, 12/2/2026, 25.12.26: month first (US style) unless the first
    number can only be a day (over 12), as in 25/12/26."""
    first, second, year = int(m[1]), int(m[2]), int(m[3])
    if year < 100:
        year += 2000
    if first > 12:
        return year, second, first
    return year, first, second


_DATE_PATTERNS = [
    # 2026-12-03, 2026/12/03
    (re.compile(r"\b(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})\b"), lambda m: (int(m[1]), int(m[2]), int(m[3]))),
    # 12-02-26, 12/2/2026 (month first; day first if the first number is over 12)
    (re.compile(r"\b(\d{1,2})[-/.](\d{1,2})[-/.](\d{4}|\d{2})\b"), _numeric_date),
    # 3 December 2026, 3rd Dec
    (re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?{_MONTH_RE}\.?(?:,?\s+(\d{{4}}))?\b", re.I),
     lambda m: (int(m[3]) if m[3] else None, _MONTHS[m[2][:3].lower()], int(m[1]))),
    # December 3, 2026 / Dec 3rd
    (re.compile(rf"\b{_MONTH_RE}\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(\d{{4}}))?\b", re.I),
     lambda m: (int(m[3]) if m[3] else None, _MONTHS[m[1][:3].lower()], int(m[2]))),
]
_RELATIVE_DAY = re.compile(r"\b(today|tonight|tomorrow|yesterday)\b", re.I)
_TIME_RE = re.compile(
    r"\b(?:at|from|around|by|@)?\s*(\d{1,2})(?::(\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)(?!\w)"
    r"|\b(?:at|from|around|by|@)\s*(\d{1,2}):(\d{2})\b"
    r"|\b(\d{1,2}):(\d{2})\b",
    re.I,
)
# Words left dangling once a date or time is cut out of a sentence.
_DANGLING = re.compile(r"\s+(?:on|at|for|from|around|by|this|the)(?=\s*(?:,|\||;|\band\b|$))", re.I)


def parse_visit_when(message: str, today: Optional[date_cls] = None) -> Tuple[Optional[str], Optional[str], str]:
    """Find a visit date and time in free text.

    Returns (date "YYYY-MM-DD" or None, time "HH:MM" or None, message with the
    date and time phrases removed so the stadium name stays clean).
    """
    today = today or date_cls.today()
    text = message
    found_date: Optional[str] = None

    for pattern, parts in _DATE_PATTERNS:
        match = pattern.search(text)
        if not match:
            continue
        year, month, day = parts(match)
        try:
            candidate = date_cls(year or today.year, month, day)
        except ValueError:
            continue
        if year is None and candidate < today - timedelta(days=1):
            candidate = candidate.replace(year=today.year + 1)  # "3 Jan" means the next one
        found_date = candidate.isoformat()
        text = text[:match.start()] + text[match.end():]
        break

    if found_date is None:
        match = _RELATIVE_DAY.search(text)
        if match:
            offset = {"yesterday": -1, "tomorrow": 1}.get(match[1].lower(), 0)
            found_date = (today + timedelta(days=offset)).isoformat()
            text = text[:match.start()] + text[match.end():]

    found_time: Optional[str] = None
    match = _TIME_RE.search(text)
    if match:
        if match[1]:
            hour, minute = int(match[1]), int(match[2] or 0)
            meridiem = match[3].lower().replace(".", "")
            if hour == 12:
                hour = 0
            if meridiem == "pm":
                hour += 12
        else:
            hour, minute = int(match[4] or match[6]), int(match[5] or match[7])
        if 0 <= hour <= 23 and 0 <= minute <= 59:
            found_time = f"{hour:02d}:{minute:02d}"
            text = text[:match.start()] + text[match.end():]

    text = re.sub(r"\s*[|;]\s*(?:date|day|time|kick-?off)\s*:\s*(?=[|;]|$)", "", text, flags=re.I)
    text = _DANGLING.sub("", text)
    text = re.sub(r"\s{2,}", " ", text).replace(" ,", ",").strip()
    return found_date, found_time, text


# ---------------------------------------------------------------------------
# Venue and fixture lookups
# ---------------------------------------------------------------------------

def _simplify(name: str) -> str:
    """"Estadio Santiago Bernabéu" -> "estadio santiago bernabeu"."""
    plain = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", plain.lower()).strip()


def _search_term(stadium: str) -> str:
    """API-Football's venue search takes letters, digits and spaces (3+ chars)."""
    name = stadium.split(",")[0]
    return re.sub(r"\s+", " ", re.sub(r"[^A-Za-z0-9 ]+", " ", name)).strip()


def find_venue(stadium: str) -> Optional[Dict[str, Any]]:
    """Best API-Football venue for the visitor's stadium text, or None."""
    term = _search_term(stadium)
    if len(term) < 3:
        return None
    venues = _api("venues", VENUE_CACHE_SECONDS, search=term)
    if not venues:
        # "Emirates Stadium" may be listed as "Emirates": retry without the generic word.
        shorter = re.sub(r"\b(?:stadium|stadion|stadio|estadio|arena|park|ground)\b", "",
                         term, flags=re.I).strip()
        if len(shorter) >= 3 and shorter != term:
            venues = _api("venues", VENUE_CACHE_SECONDS, search=shorter)
    if not venues:
        return None

    wanted = _simplify(stadium.split(",")[0])
    rest = _simplify(" ".join(stadium.split(",")[1:]))

    def score(venue: Dict[str, Any]) -> Tuple[int, int, int]:
        name = _simplify(venue.get("name") or "")
        city = _simplify(venue.get("city") or "")
        exact = 2 if name == wanted else 1 if wanted in name or name in wanted else 0
        in_city = 1 if city and rest and (city in rest or rest in city) else 0
        return exact, in_city, int(venue.get("capacity") or 0)

    return max(venues, key=score)


# ---------------------------------------------------------------------------
# Time zones: from the stadium's location, with the country table as backup
# ---------------------------------------------------------------------------

# Set by the app: place text -> (latitude, longitude), or None. Left unset (as
# when this file runs on its own), time zones come from the country table.
geocoder: Optional[Callable[[str], Optional[Tuple[float, float]]]] = None
MAX_REMEMBERED_ZONES = 500
_place_zones: Dict[str, str] = {}
_zone_finder: Any = None
_zone_lock = threading.Lock()


def _zone_at(lat: float, lng: float) -> Optional[str]:
    """The IANA time zone at a point (offline, via timezonefinder), or None."""
    global _zone_finder
    with _zone_lock:  # loading takes ~1.5 s, so do it once, on first use
        if _zone_finder is None:
            try:
                from timezonefinder import TimezoneFinder
                _zone_finder = TimezoneFinder()
            except ImportError:
                _zone_finder = False
        if not _zone_finder:
            return None
        zone = _zone_finder.timezone_at(lng=lng, lat=lat)
    if zone and ZoneInfo is not None:
        try:
            ZoneInfo(zone)
            return zone
        except Exception:
            return None
    return None


def place_timezone(place: str, country: str = "") -> Optional[str]:
    """Time zone for a stadium: geocode it and look the zone up from its
    coordinates (works in countries with several zones); the country table if
    that isn't possible. Found zones are remembered per place."""
    key = _simplify(place)
    if key and key in _place_zones:
        return _place_zones[key]
    zone = None
    if key and geocoder is not None:
        try:
            point = geocoder(place)
            zone = _zone_at(*point) if point else None
        except Exception as exc:  # a failed lookup only means the backup is used
            guard.log(f"[Time zone warning] {exc!r}")
    if zone:
        if len(_place_zones) >= MAX_REMEMBERED_ZONES:
            _place_zones.pop(next(iter(_place_zones)))
        _place_zones[key] = zone
        return zone
    return local_timezone(country)


def local_timezone(country: str) -> Optional[str]:
    zone = COUNTRY_TIMEZONES.get((country or "").strip())
    if zone and ZoneInfo is not None:
        try:
            ZoneInfo(zone)
            return zone
        except Exception:
            return None
    return None


def _same_venue(fixture_venue: Dict[str, Any], venue: Optional[Dict[str, Any]], stadium: str) -> bool:
    if venue and venue.get("id") and fixture_venue.get("id"):
        return fixture_venue["id"] == venue["id"]
    # Some fixtures (or stadiums) have no venue ID, only a name: compare names.
    names = {_simplify(stadium.split(",")[0])}
    if venue:
        names.add(_simplify(venue.get("name") or ""))
    listed = _simplify(fixture_venue.get("name") or "")
    if venue and venue.get("city") and fixture_venue.get("city"):
        ours, theirs = _simplify(venue["city"]), _simplify(fixture_venue["city"])
        if ours not in theirs and theirs not in ours:
            return False
    return len(listed) >= 5 and any(
        len(n) >= 5 and (n == listed or n in listed or listed in n) for n in names
    )


def _fixture(item: Dict[str, Any], tz_name: Optional[str]) -> Dict[str, Any]:
    fixture, league, teams = item.get("fixture") or {}, item.get("league") or {}, item.get("teams") or {}
    status = fixture.get("status") or {}
    kickoff = datetime.fromtimestamp(int(fixture.get("timestamp") or 0), tz=timezone.utc)
    if tz_name:
        kickoff = kickoff.astimezone(ZoneInfo(tz_name))
    home = (teams.get("home") or {}).get("name") or ""
    away = (teams.get("away") or {}).get("name") or ""
    venue = fixture.get("venue") or {}
    return {
        "id": str(fixture.get("id") or ""),
        "event": f"{home} vs {away}",
        "home": home,
        "away": away,
        "league": league.get("name") or "",
        "round": league.get("round") or "",
        "kickoff": kickoff.isoformat(),
        "timezone": tz_name or "UTC",
        # "TBD" = time to be defined; "NS" = not started (time confirmed).
        "time_known": status.get("short") not in ("TBD", "PST", "CANC"),
        "status": status.get("long") or "",
        "status_short": status.get("short") or "",
        "venue": venue.get("name") or "",
        "city": venue.get("city") or "",
        "source": "API-Football",
    }


# ---------------------------------------------------------------------------
# Fallback: TheSportsDB, for dates outside API-Football's free window
# ---------------------------------------------------------------------------

_YOUTH_OR_WOMEN = re.compile(r"\s(?:w|women|ladies|u\d{2}|ii|b)$", re.I)


def home_teams(venue: Optional[Dict[str, Any]]) -> List[str]:
    """Teams that play at this API-Football venue, first team first."""
    if not venue or not venue.get("id"):
        return []
    try:
        rows = _api("teams", VENUE_CACHE_SECONDS, venue=venue["id"])
    except FixtureError:
        return []
    names = [((row.get("team") or {}).get("name") or "").strip() for row in rows]
    names = [n for n in names if n]
    return sorted(names, key=lambda n: bool(_YOUTH_OR_WOMEN.search(n)))


def _from_sportsdb(fixture: Dict[str, Any], tz_name: Optional[str]) -> Dict[str, Any]:
    """A match_schedule fixture in this module's shape (kick-off in local time)."""
    kickoff = datetime.fromisoformat(fixture["kickoff"])
    if tz_name:
        kickoff = kickoff.astimezone(ZoneInfo(tz_name))
    status = fixture.get("status") or ""
    return {
        "id": fixture.get("id") or "",
        "event": fixture.get("event") or "",
        "home": fixture.get("home") or "",
        "away": fixture.get("away") or "",
        "league": fixture.get("league") or "",
        "round": f"Round {fixture['round']}" if fixture.get("round") else "",
        "kickoff": kickoff.isoformat(),
        "timezone": tz_name or "UTC",
        "time_known": bool(fixture.get("time_known")) and status.upper() not in (
            "PST", "POSTPONED", "CANC", "CANCELLED", "TBD"),
        "status": {"NS": "Not Started"}.get(status, status),
        "venue": fixture.get("venue") or "",
        "city": fixture.get("city") or "",
        "source": fixture.get("source") or "TheSportsDB",
    }


def _local_date(fixture: Dict[str, Any], fallback: str) -> str:
    """The match day at the stadium (a late kick-off can be the next day in UTC)."""
    if not fixture.get("time_known"):
        return fallback
    return datetime.fromisoformat(fixture["kickoff"]).date().isoformat()


def check_with_sportsdb(stadium: str, visit_date: str, venue: Optional[Dict[str, Any]],
                        tz_name: Optional[str], team: Optional[str],
                        day_fallback: bool = True) -> Dict[str, Any]:
    """Look for a game at the stadium on the date in the home teams' TheSportsDB fixtures.

    Returns {"checked", "fixtures", "error", "note"}. "checked" is True only when
    the fixtures found reach the visit date, so a miss really means "no game".
    """
    venue_teams = home_teams(venue)
    candidates: List[str] = []
    for name in venue_teams + ([team] if team else []):
        if name and _simplify(name) not in {_simplify(c) for c in candidates}:
            candidates.append(name)
    candidates = candidates[:MAX_SPORTSDB_TEAMS]
    venue_team_names = {_simplify(n) for n in venue_teams}

    found: Dict[str, Dict[str, Any]] = {}
    covered_until = ""
    read_teams: List[str] = []
    for name in candidates:
        try:
            schedule = sportsdb.team_schedule(name, limit=40)
        except sportsdb.ScheduleError:
            continue
        read_teams.append(schedule.get("team") or name)
        for raw in schedule.get("fixtures") or []:
            covered_until = max(covered_until, raw.get("date") or "")
            if raw.get("date") and abs((datetime.strptime(raw["date"], "%Y-%m-%d")
                                        - datetime.strptime(visit_date, "%Y-%m-%d")).days) > 1:
                continue
            # No API-Football venue yet (first pass): take the time zone from the fixture.
            game = _from_sportsdb(raw, tz_name or local_timezone(raw.get("country") or ""))
            if _local_date(game, raw.get("date") or "") != visit_date:
                continue
            # Match the listed name or any alternate (sponsor) name for the ground.
            names = [game["venue"]] + [
                n.strip() for n in (raw.get("venue_alternate") or "").split(",") if n.strip()]
            at_venue = any(_same_venue({"name": n, "city": game["city"]}, venue, stadium)
                           for n in names if n)
            if not at_venue and not game["venue"]:
                # No venue listed: a home game for the stadium's own club counts.
                at_venue = _simplify(game["home"]) in venue_team_names
            if at_venue:
                found.setdefault(game["id"] or game["event"], game)

    if not read_teams and not day_fallback:
        return {"checked": False, "fixtures": [], "error": ""}
    if not read_teams:
        # No club to follow: eventsday.php (3 games worldwide on the free key)
        # can show a game but can never prove there isn't one.
        try:
            day = sportsdb._api("eventsday.php", d=visit_date, s="Soccer").get("events") or []
        except sportsdb.ScheduleError:
            day = []
        for event in day:
            game = _from_sportsdb(sportsdb._fixture(event), tz_name)
            if _same_venue({"name": game["venue"], "city": game["city"]}, venue, stadium):
                found.setdefault(game["id"] or game["event"], game)
        if found:
            return {"checked": True, "fixtures": list(found.values()), "note": ""}
        return {"checked": False, "fixtures": [], "error": (
            "I couldn't work out which club plays at this stadium, so TheSportsDB "
            "couldn't be checked for that date.")}

    games = sorted(found.values(), key=lambda f: f["kickoff"])
    teams_text = " and ".join(read_teams)
    if games:
        return {"checked": True, "fixtures": games, "note": ""}
    if covered_until and covered_until >= visit_date:
        return {"checked": True, "fixtures": [], "note": (
            f"Checked {teams_text}'s listed fixtures on TheSportsDB; cup games are "
            "sometimes added late, so confirm with the club before you travel.")}
    until = f" only go up to {covered_until}" if covered_until else " don't reach that far yet"
    return {"checked": False, "fixtures": [], "error": (
        f"That date is outside API-Football's free window, and {teams_text}'s fixtures "
        f"on TheSportsDB{until}, so I can't confirm whether there's a game on {visit_date}.")}


def check_stadium_date(stadium: str, visit_date: str, visit_time: Optional[str] = None,
                       team: Optional[str] = None) -> Dict[str, Any]:
    """Is there a game at `stadium` on `visit_date`? Never raises.

    Order: 1. TheSportsDB, using `team` (the club the visitor supports);
    2. only if no game is found there, API-Football (the venue, and that day's
    fixtures inside its free window), then TheSportsDB for the venue's own clubs.

    Returns {"checked": bool, "fixtures": [...], "venue": {...} or None,
             "timezone": str, "source": "API-Football" | "TheSportsDB" | None,
             "visit_date": str, "visit_time": str or None,
             "note": str, "error": str (when not checked)}
    """
    result: Dict[str, Any] = {
        "checked": False, "fixtures": [], "venue": None, "timezone": "UTC", "source": None,
        "stadium": stadium, "visit_date": visit_date, "visit_time": visit_time, "note": "",
    }
    try:
        datetime.strptime(visit_date, "%Y-%m-%d")
    except ValueError:
        result["error"] = f"“{visit_date}” isn't a date I can read. Please use YYYY-MM-DD."
        return result

    try:
        # The stadium's own time zone, from its location (None: decide per source).
        zone = place_timezone(stadium)

        # 1. TheSportsDB first: the visitor's team's fixtures, matched on the
        #    stadium name. A game found here is used without calling API-Football.
        if team:
            first = check_with_sportsdb(stadium, visit_date, None, zone, team, day_fallback=False)
            if first["fixtures"]:
                tz_name = first["fixtures"][0].get("timezone") or "UTC"
                result.update(checked=True, source="TheSportsDB", timezone=tz_name,
                              fixtures=first["fixtures"])
                return result

        # 2. Not found on TheSportsDB: ask API-Football which venue this is.
        try:
            venue = find_venue(stadium)
        except FixtureError:
            venue = None  # still worth trying TheSportsDB by name
        tz_name = zone or (local_timezone(venue.get("country", "")) if venue else None)
        result.update(venue=venue, timezone=tz_name or "UTC")

        # 2a. API-Football's fixtures for that day, inside the free plan's window.
        api_problem = ""
        if not outside_free_window(visit_date):
            try:
                day = _api("fixtures", FIXTURE_CACHE_SECONDS,
                           date=visit_date, timezone=tz_name or "UTC")
                games = [
                    _fixture(item, tz_name) for item in day
                    if _same_venue((item.get("fixture") or {}).get("venue") or {}, venue, stadium)
                ]
                result.update(checked=True, source="API-Football",
                              fixtures=sorted(games, key=lambda f: f["kickoff"]))
                return result
            except FixtureError as exc:
                if not exc.outside_window:
                    api_problem = str(exc)  # e.g. rate limit: TheSportsDB may still help

        # 2b. Dates further out (or API-Football failed): the venue's own clubs,
        #     as API-Football lists them, checked on TheSportsDB.
        fallback = check_with_sportsdb(stadium, visit_date, venue, tz_name, team)
        result.update(source="TheSportsDB", checked=fallback["checked"],
                      fixtures=fallback["fixtures"], note=fallback.get("note", ""))
        if not fallback["checked"]:
            result["error"] = " ".join(p for p in (api_problem, fallback.get("error", "")) if p)
    except Exception as exc:  # unexpected data shape: report, don't crash the chat
        guard.log(f"[Game check warning] {exc!r}")
        result["error"] = "The game check failed unexpectedly."
    return result


# ---------------------------------------------------------------------------
# Team schedules: API-Football as the backup when TheSportsDB has no such team
# ---------------------------------------------------------------------------

TEAM_FIXTURES_SHOWN = 5
MAX_SCHEDULE_DAYS = 3   # day lists read on the free plan (one request each, cached)
# Set once API-Football refuses the "next" parameter (the free plan does), so
# later lookups go straight to the day-by-day reading without wasting a request.
_next_refused: Dict[str, bool] = {}


def find_team(name: str) -> Optional[Dict[str, Any]]:
    """API-Football's best match for a team name: {"team": {...}, "venue": {...}} or None."""
    term = _search_term(re.sub(r"\b(?:a\.?f\.?c|f\.?c|c\.?f|s\.?c)\.?$", "", name.strip(), flags=re.I))
    if len(term) < 3:
        return None
    rows = _api("teams", VENUE_CACHE_SECONDS, search=term)
    if not rows:
        return None
    wanted = _simplify(term)

    def score(row: Dict[str, Any]) -> Tuple[int, int, int]:
        team = row.get("team") or {}
        found = _simplify(team.get("name") or "")
        exact = 2 if found == wanted else 1 if wanted in found or found in wanted else 0
        senior = 0 if _YOUTH_OR_WOMEN.search(" " + (team.get("name") or "")) else 1
        return exact, senior, -len(found)

    best = max(rows, key=score)
    return best if score(best)[0] else None


def _schedule_fixture(item: Dict[str, Any], team: Dict[str, Any], home_venue: Dict[str, Any]) -> Dict[str, Any]:
    """An API-Football fixture in match_schedule's shape (kick-off in UTC)."""
    game = _fixture(item, None)
    kickoff = datetime.fromisoformat(game["kickoff"])
    fixture = item.get("fixture") or {}
    venue = fixture.get("venue") or {}
    at_home = (((item.get("teams") or {}).get("home") or {}).get("id")) == team.get("id")
    venue_name = game["venue"] or (home_venue.get("name") if at_home else "") or ""
    city = game["city"] or (home_venue.get("city") if at_home else "") or ""
    country = (item.get("league") or {}).get("country") or ""
    if country == "World":
        country = ""
    place = ", ".join(p for p in (venue_name, city, country) if p)
    return {
        # "af" keeps these apart from TheSportsDB's event IDs in "Plan match <ID>".
        "id": f"af{game['id']}",
        "event": game["event"],
        "home": game["home"],
        "away": game["away"],
        "home_id": "", "away_id": "",
        "league": game["league"],
        "round": "",  # API-Football's round is text ("Regular Season - 14")
        "season": str((item.get("league") or {}).get("season") or ""),
        "kickoff": kickoff.astimezone(timezone.utc).isoformat(),
        "date": kickoff.astimezone(timezone.utc).date().isoformat(),
        "time_known": game["time_known"],
        "status": game["status"],
        "score": "",
        "venue": venue_name,
        "venue_id": str(venue.get("id") or ""),
        "venue_alternate": "",
        "city": city,
        "country": country,
        "capacity": "",
        "for_team": team.get("name") or "",
        "source": "API-Football",
        "source_url": "",
        "maps_url": ("https://www.google.com/maps/search/?api=1&query=" + quote_plus(place)
                     if venue_name else ""),
    }


def _upcoming_team_games(team_id: int) -> Tuple[List[Dict[str, Any]], str]:
    """The team's next games, and a note on how far ahead they could be read."""
    if not _next_refused.get("next"):
        try:
            return _api("fixtures", FIXTURE_CACHE_SECONDS, team=team_id, next=TEAM_FIXTURES_SHOWN), ""
        except FixtureError as exc:
            if not exc.outside_window:
                raise
            _next_refused["next"] = True  # free plan: read day by day instead

    # Free plan: whole days only, and only a short window around today (learned
    # from its error message; usually up to tomorrow). These day lists are the
    # same cached requests the stadium check uses.
    today = datetime.now(timezone.utc).date()
    window = _free_window.get("range")
    last = date_cls.fromisoformat(window[1]) if window else today + timedelta(days=1)
    last = min(max(last, today), today + timedelta(days=MAX_SCHEDULE_DAYS - 1))
    games: List[Dict[str, Any]] = []
    day = today
    while day <= last:
        try:
            rows = _api("fixtures", FIXTURE_CACHE_SECONDS, date=day.isoformat(), timezone="UTC")
        except FixtureError as exc:
            if not exc.outside_window:
                raise
            last = day - timedelta(days=1)  # past the end of the free window
            break
        games += [row for row in rows if team_id in (
            ((row.get("teams") or {}).get("home") or {}).get("id"),
            ((row.get("teams") or {}).get("away") or {}).get("id"))]
        day += timedelta(days=1)
    reach = "today" if last <= today else f"{last:%a} {last.day} {last:%b}"
    return games, f"API-Football's free plan only lists games up to {reach}."


def team_schedule(name: str) -> Dict[str, Any]:
    """Upcoming fixtures for a team from API-Football (match_schedule's result shape).
    Used when TheSportsDB doesn't know the team. Never raises."""
    result: Dict[str, Any] = {"ok": False, "kind": "team", "team": name, "fixtures": [],
                              "title": f"Upcoming fixtures for {name}", "source": "API-Football"}
    try:
        found = find_team(name)
        if not found:
            result["error"] = (
                f"I couldn't find a football team called “{name}” on TheSportsDB or "
                "API-Football. Try the club's usual name, for example “Arsenal” or “Real Madrid”.")
            return result
        team, home_venue = found.get("team") or {}, found.get("venue") or {}
        result.update(team=team.get("name") or name, title=f"Upcoming fixtures for {team.get('name') or name}")
        rows, reach = _upcoming_team_games(team.get("id"))
        cutoff = datetime.now(timezone.utc) - timedelta(hours=3)
        fixtures = {}
        for row in rows:
            fixture = _schedule_fixture(row, team, home_venue)
            if datetime.fromisoformat(fixture["kickoff"]) >= cutoff:
                fixtures.setdefault(fixture["id"], fixture)
        ordered = sorted(fixtures.values(), key=lambda f: f["kickoff"])[:TEAM_FIXTURES_SHOWN]
        result.update(ok=bool(ordered), fixtures=ordered)
        if not ordered:
            result["error"] = (
                f"TheSportsDB doesn't list {result['team']}, and API-Football has no games "
                f"for them in the dates it lets me read. {reach}".strip())
    except FixtureError as exc:
        result["error"] = f"TheSportsDB doesn't list “{name}”, and the API-Football backup failed: {exc}"
    except Exception as exc:  # unexpected data shape: report, don't crash the chat
        guard.log(f"[Team schedule warning] {exc!r}")
        result["error"] = "The fixture lookup failed unexpectedly."
    return result


# ---------------------------------------------------------------------------
# Team crests (shown as the visitor's avatar in the chat)
# ---------------------------------------------------------------------------

# Crest images are only ever taken from these APIs' own image hosts, over https,
# never from anything the visitor typed.
BADGE_HOSTS = ("thesportsdb.com", "api-sports.io")


def safe_badge_url(url: str) -> str:
    """The URL if it is an https image on a trusted host, else ""."""
    try:
        parts = urlsplit((url or "").strip())
    except ValueError:
        return ""
    host = (parts.hostname or "").lower()
    trusted = any(host == h or host.endswith("." + h) for h in BADGE_HOSTS)
    if parts.scheme != "https" or not trusted or parts.username or parts.password:
        return ""
    return urlunsplit(("https", parts.netloc.lower(), parts.path, parts.query, ""))


def team_badge(name: str) -> str:
    """Crest image URL for a team: TheSportsDB's badge, or API-Football's logo
    when TheSportsDB doesn't know the team. "" if neither has one. Never raises."""
    if not (name or "").strip():
        return ""
    try:
        team = sportsdb.find_team(name)  # cached for a day (the game check uses it too)
        return safe_badge_url(team.get("strBadge") or team.get("strTeamBadge") or "")
    except sportsdb.TeamNotFound:
        pass
    except Exception:  # e.g. TheSportsDB busy: no crest this time
        return ""
    try:
        found = find_team(name)
    except Exception:
        return ""
    return safe_badge_url(((found or {}).get("team") or {}).get("logo") or "")


def team_colours(name: str) -> List[str]:
    """TheSportsDB's colours for a team (strColour1-3, as given: may be blank
    or lack the "#"; scout_ui/theme.py checks them). [] if TheSportsDB doesn't
    know the team. Uses the same cached team record as team_badge(), so it
    makes no extra request. Never raises."""
    if not (name or "").strip():
        return []
    try:
        team = sportsdb.find_team(name)
    except Exception:
        return []
    return [str(team.get(f"strColour{n}") or "") for n in (1, 2, 3)]


def lookup_schedule(request: Dict[str, str]) -> Dict[str, Any]:
    """match_schedule.lookup, with API-Football as the backup when TheSportsDB
    can't find the team. Never raises."""
    result = sportsdb.lookup(request)
    if request.get("kind") == "team" and result.get("team_not_found"):
        result = team_schedule(request["team"])
    # Each venue's own time zone, so kick-offs can be shown in local time.
    for fixture in result.get("fixtures") or []:
        if fixture.get("venue") and not fixture.get("timezone"):
            fixture["timezone"] = place_timezone(sportsdb.place_text(fixture),
                                                 fixture.get("country") or "") or ""
    return result


# ---------------------------------------------------------------------------
# Itinerary timeline
# ---------------------------------------------------------------------------

def _clock(moment: datetime) -> str:
    return moment.strftime("%I:%M %p").lstrip("0")


# A full day, morning to night: (hour, minute, what, meal). Slots that clash
# with the match (or the stadium visit) are left out; a meal is also left out
# when the match block already has one.
DAY_SLOTS = (
    (9, 0, "Breakfast and coffee", "breakfast"),
    (10, 30, "Morning activity: a museum, park or attraction nearby", ""),
    (12, 30, "Lunch", "lunch"),
    (14, 0, "Afternoon activity: another attraction or sight nearby", ""),
    (16, 30, "Coffee break and a walk around the neighbourhood", ""),
    (18, 30, "Dinner", "dinner"),
    (20, 30, "Evening drinks or dessert to end the day", ""),
)
SLOT_LENGTH = timedelta(minutes=75)  # how long a day slot is assumed to last


def _meal(moment: datetime) -> Tuple[str, str]:
    """(label, kind) for a meal at this time of day."""
    if moment.hour < 11:
        return "Breakfast", "breakfast"
    if moment.hour < 15:
        return "Lunch", "lunch"
    if moment.hour < 17:
        return "Late lunch", "lunch"
    if moment.hour < 22:
        return "Dinner", "dinner"
    return "Late bite", "dinner"


def _full_day(day: datetime, block: List[Tuple[datetime, str]], block_start: datetime,
              block_end: datetime, meals: set) -> List[Tuple[str, str]]:
    """Day slots before and after a fixed block, merged in time order."""
    stops = list(block)
    displaced = set()
    for hour, minute, what, meal in DAY_SLOTS:
        moment = day.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if meal and meal in meals:
            continue
        if moment + SLOT_LENGTH <= block_start or moment >= block_end:
            stops.append((moment, what))
        elif meal:
            displaced.add(meal)
    # A meal the block pushed out moves to just after it, if that's still its time of day.
    label, kind = _meal(block_end)
    if kind in displaced and block_end.date() == day.date():
        stops = [stop for stop in stops if not (block_end <= stop[0] < block_end + SLOT_LENGTH)]
        stops.append((block_end, label))
    stops.sort(key=lambda stop: stop[0])
    return [(_clock(moment), what) for moment, what in stops]


def matchday_timeline(fixture: Dict[str, Any]) -> List[Tuple[str, str]]:
    """A full matchday, morning to night, anchored on the confirmed kick-off."""
    kickoff = datetime.fromisoformat(fixture["kickoff"])
    final_whistle = kickoff + MATCH_LENGTH
    pre_food = kickoff - timedelta(hours=2)
    post_food = final_whistle + timedelta(minutes=40)
    pre_label, pre_kind = _meal(pre_food)
    post_label, post_kind = _meal(post_food)
    block = [
        (pre_food, f"Pre-match {pre_label.lower()}, food and drinks near the stadium"),
        (kickoff - timedelta(minutes=75), "Arrive at the stadium, find your seat, soak up the atmosphere"),
        (kickoff, f"KICK-OFF: {fixture['event']} (confirmed)"),
        (final_whistle, "Expected final whistle; let the crowds thin out"),
        (post_food, f"Post-match {post_label.lower()}"),
    ]
    return _full_day(kickoff, block, pre_food, post_food + timedelta(minutes=60),
                     {pre_kind, post_kind})


def visit_timeline(visit_time: str) -> List[Tuple[str, str]]:
    """A full non-matchday, morning to night, with the stadium visit at the visitor's time."""
    start = datetime.strptime(visit_time, "%H:%M")
    block = [
        (start, "Stadium visit: stadium tour or museum if offered"),
        (start + timedelta(hours=1, minutes=30), "Club shop and photos outside the ground"),
    ]
    return _full_day(start, block, start, start + timedelta(hours=2), set())


def time_label(fixture: Dict[str, Any]) -> str:
    return CONFIRMED if fixture.get("time_known") else TIME_TBC


def kickoff_text(fixture: Dict[str, Any]) -> str:
    """"Thu 3 Dec 2026 · 8:00 PM local time (Europe/London) · kick-off confirmed"."""
    kickoff = datetime.fromisoformat(fixture["kickoff"])
    day = f"{kickoff:%a} {kickoff.day} {kickoff:%b %Y}"
    if not fixture.get("time_known"):
        return f"{day} · {TIME_TBC}"
    zone = fixture.get("timezone") or "UTC"
    label = "UTC" if zone == "UTC" else f"local time ({zone})"
    return f"{day} · {_clock(kickoff)} {label} · {CONFIRMED}"


def _time_note(fixture: Dict[str, Any], visit_time: Optional[str]) -> str:
    """Compare the visitor's time with the kick-off."""
    if not visit_time or not fixture.get("time_known"):
        return ""
    kickoff = datetime.fromisoformat(fixture["kickoff"])
    hour, minute = map(int, visit_time.split(":"))
    arrive = kickoff.replace(hour=hour, minute=minute)
    if arrive > kickoff + MATCH_LENGTH:
        return (f"You said {_clock(arrive)}, which is after the expected final whistle "
                f"({_clock(kickoff + MATCH_LENGTH)}). Arrive earlier if you want to see the game.")
    if arrive > kickoff - timedelta(minutes=45):
        return (f"You said {_clock(arrive)}, which is close to or after kick-off "
                f"({_clock(kickoff)}). Aim to be at the stadium by "
                f"{_clock(kickoff - timedelta(minutes=75))} to get in comfortably.")
    return f"You said {_clock(arrive)}: that leaves time before kick-off at {_clock(kickoff)}."


def _visit_lines(visit_time: Optional[str]) -> List[str]:
    if not visit_time:
        return []
    return ["", "**Suggested day, morning to night (stadium visit at your time):**"] + [
        f"- {t} — {what}" for t, what in visit_timeline(visit_time)]


def summary_markdown(check: Dict[str, Any]) -> str:
    """What the visitor sees about the game check (does not depend on the LLM)."""
    stadium = (check.get("venue") or {}).get("name") or check.get("stadium")
    when = check["visit_date"] + (f" at {check['visit_time']}" if check.get("visit_time") else "")
    source = check.get("source") or "the fixture sources"
    head = f"**Game check for {stadium} on {when}**"
    if not check.get("checked"):
        return (f"{head}: I couldn't confirm whether there is a game. "
                f"{check.get('error', '')}\n\nI'll plan a flexible itinerary instead; "
                "check the club's official fixture list before you travel.")
    fixtures = check["fixtures"]
    note = [f"", f"*{check['note']}*"] if check.get("note") else []
    if not fixtures:
        lines = [f"{head}: {source} lists **no game** at this stadium that day, so the "
                 "itinerary is built around your visit time."]
        return "\n".join(lines + note + _visit_lines(check.get("visit_time")))

    main = fixtures[0]
    lines = [f"{head} (source: {source}): there is a game! ⚽", ""]
    for fixture in fixtures:
        competition = " · ".join(p for p in (fixture["league"], fixture["round"]) if p)
        lines.append(f"- **{fixture['event']}** — {kickoff_text(fixture)}"
                     + (f" · {competition}" if competition else ""))
    lines += note
    if main.get("time_known"):
        time_note = _time_note(main, check.get("visit_time"))
        if time_note:
            lines += ["", time_note]
        lines += ["", "**Matchday plan, morning to night (built around the confirmed kick-off):**"]
        lines += [f"- {t} — {what}" for t, what in matchday_timeline(main)]
    else:
        lines += ["", "The game is listed but its kick-off time isn't confirmed yet, so I "
                  "won't guess one. Check again closer to the day; expect big crowds and "
                  "busy pubs around the stadium."]
        lines += _visit_lines(check.get("visit_time"))
    return "\n".join(lines)


def llm_context(check: Dict[str, Any]) -> str:
    """Facts handed to the itinerary writer."""
    source = check.get("source") or "fixture sources"
    if not check.get("checked"):
        return (f"Fixture check: could not be completed. Reason: {check.get('error', 'unknown')}. "
                "Do not say whether there is a game; build a flexible itinerary and tell the "
                "visitor to confirm fixtures.")
    if not check["fixtures"]:
        when = check.get("visit_time") or "not given"
        lines = [f"Fixture check ({source}): NO game listed at this stadium on "
                 f"{check['visit_date']}. Visitor's arrival time: {when}. Build a non-matchday "
                 "full-day itinerary, morning to night, with the stadium visit (tour, club shop) "
                 "at the visitor's time."]
        if check.get("visit_time"):
            lines.append("Use exactly these suggested times for the day:")
            lines += [f"  {t} - {what}" for t, what in visit_timeline(check["visit_time"])]
        return "\n".join(lines)
    main = check["fixtures"][0]
    lines = [
        f"Fixture at this stadium ({source}), {time_label(main)}:",
        f"- Match: {main['event']}",
        f"- Competition: {main['league']} {main['round']}".rstrip(),
        f"- Kick-off: {kickoff_text(main)}",
        f"- Venue: {main['venue']}, {main['city']}".rstrip(", "),
    ]
    if main.get("time_known"):
        lines.append("Use exactly these suggested times for the itinerary:")
        lines += [f"  {t} - {what}" for t, what in matchday_timeline(main)]
        note = _time_note(main, check.get("visit_time"))
        if note:
            lines.append(f"Visitor's time: {note}")
    else:
        lines.append("The kick-off time is NOT confirmed. Never state or guess a kick-off "
                     "time; say 'time TBC'. Plan from the visitor's arrival time "
                     f"({check.get('visit_time') or 'not given'}) and keep the match slot flexible.")
        if check.get("visit_time"):
            lines.append("Suggested times for the day (the match slot stays flexible):")
            lines += [f"  {t} - {what}" for t, what in visit_timeline(check["visit_time"])]
    return "\n".join(lines)


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print('Usage: python3 stadium_fixtures.py "Emirates Stadium, London" 2026-12-03 [19:00] [Arsenal]')
        sys.exit(1)
    outcome = check_stadium_date(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None,
                                 team=sys.argv[4] if len(sys.argv) > 4 else None)
    print(summary_markdown(outcome))
