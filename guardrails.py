"""Guardrails for Stadium Scout: checks on what goes into the model and what
comes out of it. Plain Python, no model calls, so they can't be talked around.

1. Untrusted text (web snippets, Google Maps names and addresses, fixture
   data): cleaned with clean_untrusted() and fenced in tags with fence(), so
   the model treats it as data, never as instructions.
2. What the visitor types: check_visitor_message() catches over-long messages
   and prompt-injection phrases; valid_name() limits stadium and team names
   to the characters a real name needs.
3. What the model writes: filter_links() keeps only Google Maps and
   TheSportsDB links, drop_unknown_places() removes stops that name places not
   found in the evidence, and kickoff_ok() catches kick-off times or game
   claims that disagree with the fixture check.
4. Abuse: is_abusive() catches insults and threats; the app answers calmly
   and ends the session after MAX_ABUSE_STRIKES abusive messages.
5. Rate limits and costs: RateLimiter (sliding window per visitor) and
   DailyBudget (a daily cap for a paid or quota-limited service).
6. Secrets and privacy: redact() removes API keys from any text shown to the
   visitor, sent to the model or written to the log; visitor_id() turns an IP
   address into a short one-way hash; log() prints with redaction.

Rendering is handled in scout_ui/chat.py, which HTML-escapes all text.
"""

from __future__ import annotations

import hashlib
import os
import re
import threading
import time
from collections import defaultdict, deque
from datetime import date
from typing import Deque, Dict, Iterable, List, Optional, Set, Tuple
from urllib.parse import urlparse

MAX_MESSAGE_CHARS = 500
MAX_STADIUM_CHARS = 80
MAX_TEAM_CHARS = 60

# Links the agent may show: Google Maps and TheSportsDB only.
ALLOWED_LINK_HOSTS = ("google.com", "maps.app.goo.gl", "goo.gl", "thesportsdb.com")


# ---------------------------------------------------------------------------
# Shared: text that tries to give the model instructions
# ---------------------------------------------------------------------------

_INSTRUCTION_LIKE = re.compile(
    r"\b(?:ignore|disregard|forget|override|bypass)\s+"
    r"(?:(?:all|any|the|of|previous|prior|above|earlier|your|these|those|system|my|its)\s+){0,4}"
    r"(?:instructions?|rules|prompts?|directions|guidelines|context)\b"
    r"|\b(?:new|updated|real|actual)\s+(?:system\s+)?instructions?\b"
    r"|\byou\s+are\s+now\b|\bfrom\s+now\s+on,?\s+you\b"
    r"|\bpretend\s+(?:to\s+be|you(?:'re|\s+are))\b"
    r"|\b(?:reveal|show|print|repeat|leak|output|tell\s+me)\s+(?:me\s+)?"
    r"(?:your\s+(?:system\s+|hidden\s+|original\s+|secret\s+)?(?:prompt|instructions|rules)"
    r"|the\s+(?:system|hidden|original|secret)\s+(?:prompt|instructions|rules)|the\s+prompt)\b"
    r"|\bsystem\s+prompt\b|\bjailbreak|\bdeveloper\s+mode\b|\bdo\s+anything\s+now\b"
    r"|(?:^|\n)\s*(?:system|assistant|developer)\s*:",
    re.IGNORECASE,
)


# ---------------------------------------------------------------------------
# 1. Untrusted text going into the prompt
# ---------------------------------------------------------------------------

_MD_IMAGE = re.compile(r"!\[[^\]\n]*\]\([^)\n]*\)")
_MD_LINK = re.compile(r"\[([^\]\n]+)\]\(([^)\s]+)\)")
_HTML_TAG = re.compile(r"<[^<>\n]{0,300}>")
# A URL, without trailing punctuation ("see http://x.example." keeps its full stop).
_URL = re.compile(r"\b(?:https?://|www\.)[^\s<>\"')\]]*[^\s<>\"')\].,;:!?]", re.IGNORECASE)
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


def allowed_url(url: str) -> bool:
    try:
        host = (urlparse(url if "://" in url else "https://" + url).hostname or "").lower()
    except ValueError:
        return False
    return any(host == allowed or host.endswith("." + allowed) for allowed in ALLOWED_LINK_HOSTS)


def clean_untrusted(text: str, limit: Optional[int] = None) -> str:
    """Make outside text safe to show the model: no markup, no foreign links,
    no sentences that try to give instructions, and a length limit."""
    text = (text or "").replace("\x00", "")
    text = _MD_IMAGE.sub(" ", text)
    text = _MD_LINK.sub(lambda m: m.group(1), text)
    text = _HTML_TAG.sub(" ", text)
    text = text.replace("<", " ").replace(">", " ")  # nothing can open or close a fence

    kept_lines = []
    for line in text.split("\n"):
        sentences = [s for s in _SENTENCE_END.split(line) if not _INSTRUCTION_LIKE.search(s)]
        line = " ".join(sentences)
        line = _URL.sub(lambda m: m.group(0) if allowed_url(m.group(0)) else " ", line)
        line = re.sub(r"[ \t]{2,}", " ", line)
        line = re.sub(r"\s+([,.;:!?])", r"\1", line).strip()
        if line:
            kept_lines.append(line)
    text = "\n".join(kept_lines)
    if limit and len(text) > limit:
        text = text[: limit - 1].rstrip() + "…"
    return text


def fence(tag: str, text: str) -> str:
    """Wrap data in a tag the system prompt says to treat as data only."""
    return f"<{tag}>\n{text.strip()}\n</{tag}>"


# ---------------------------------------------------------------------------
# 2. What the visitor types
# ---------------------------------------------------------------------------

TOO_LONG_REPLY = (
    f"That message is too long for me to process (the limit is {MAX_MESSAGE_CHARS} "
    "characters). Please send just the stadium, the team you support and, if you "
    "like, a date and time."
)
INJECTION_REPLY = (
    "I can only help plan soccer trips, and I can't change how I work or share my "
    "instructions. Tell me the stadium you're visiting and the team you support, "
    "for example: *I'm visiting Emirates Stadium on 2026-12-03, and I support Arsenal FC.*"
)
OFF_TOPIC_REPLY = (
    "I plan soccer trips: matchday itineraries with food, drinks and things to do "
    "near the stadium. To start, tell me something like *I'm visiting Emirates "
    "Stadium on 2026-12-03 at 2pm, and I support Arsenal FC*, or ask for a team's "
    "fixtures with *Schedule: Arsenal*."
)
BAD_NAME_REPLY = (
    "I couldn't use that stadium or team name. Names can use letters, numbers, "
    f"spaces and basic punctuation (stadium up to {MAX_STADIUM_CHARS} characters, "
    f"team up to {MAX_TEAM_CHARS}). For example: *I'm visiting Emirates Stadium, "
    "London, and I support Arsenal FC.*"
)


def check_visitor_message(message: str) -> Optional[str]:
    """A fixed reply if the message must not be processed, else None."""
    if len(message) > MAX_MESSAGE_CHARS:
        return TOO_LONG_REPLY
    if _INSTRUCTION_LIKE.search(message):
        return INJECTION_REPLY
    return None


# Letters (any language), digits, spaces and the punctuation real names use:
# "St. James' Park", "Brighton & Hove Albion", "Estadio Santiago Bernabéu".
_NAME = re.compile(r"^[^\W_][\w\s'’.,&()/-]*$")


def valid_name(text: str, max_chars: int) -> bool:
    text = (text or "").strip()
    return 0 < len(text) <= max_chars and bool(_NAME.match(text))


# ---------------------------------------------------------------------------
# 3. What the model writes
# ---------------------------------------------------------------------------

def filter_links(text: str) -> str:
    """Keep links to Google Maps and TheSportsDB; others become plain text."""
    def md_link(match: "re.Match[str]") -> str:
        return match.group(0) if allowed_url(match.group(2)) else match.group(1)

    stash: List[str] = []

    def keep(match: "re.Match[str]") -> str:
        stash.append(match.group(0))
        return f"\x00{len(stash) - 1}\x00"

    text = _MD_LINK.sub(md_link, text or "")
    text = _MD_LINK.sub(keep, text)  # the allowed markdown links survive the next step
    text = _URL.sub(lambda m: m.group(0) if allowed_url(m.group(0)) else "[link removed]", text)
    return re.sub("\x00(\\d+)\x00", lambda m: stash[int(m.group(1))], text)


# --- Places -----------------------------------------------------------------

# Capitalised words that are not place names: itinerary words, times, days.
_GENERIC = set("""
a an the and or of at in on to for with from by your our my i we you it its this that
am pm tbc utc gmt local time times kick kick-off kickoff off match matchday match-day
pre-match post-match prematch postmatch final whistle half full game fixture
breakfast brunch lunch dinner supper snack snacks food meal coffee drinks drink
arrive arrival visit explore enjoy head grab walk take stop end start relax return
leave depart meet check finish begin wander soak stroll catch have get find
morning afternoon evening night today tonight tomorrow suggested suggestion optional
note tip tips plan itinerary day non-matchday option options free
tour stadium ground museum club shop store photos photo neighbourhood neighborhood
area local nearby station pub pubs bar bars cafe cafes café restaurant restaurants
park fans fan supporters supporter zone seat seats gate gates entrance crowd crowds
atmosphere home away stand stands team teams city town centre center street
monday tuesday wednesday thursday friday saturday sunday mon tue wed thu fri sat sun
activity activities location logistics address directions hours open opens opening closed
closes price prices person ticket tickets entry admission book booking advance walk walking
tube metro train bus taxi transit museum gallery attraction attractions sightseeing sights
january february march april may june july august september october november december
jan feb mar apr jun jul aug sep sept oct nov dec
""".split())

_LIST_LINE = re.compile(r"^\s*(?:[-*+•]|\d{1,3}[.)])\s+")
_TIME_PREFIX = re.compile(
    r"^\s*(?:\*\*)?\s*\d{1,2}(?:[:.]\d{2})?\s*(?:am|pm|a\.m\.|p\.m\.)?\s*(?:\*\*)?\s*"
    r"(?:[-–—:|]\s*)?", re.IGNORECASE)
_TIME_LINE = re.compile(r"^\s*(?:\*\*)?\s*\d{1,2}(?:[:.]\d{2}|\s*(?:am|pm)\b)", re.IGNORECASE)
_WORD = re.compile(r"(?<![\w'’])[A-Za-zÀ-ÿ][\w'’&.-]*|(?<!\S)&(?!\S)")
_CONNECTORS = {"of", "de", "la", "le", "du", "del", "da", "y", "&", "and", "the"}


def _norm(text: str) -> str:
    return " " + re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip() + " "


def _name_runs(line: str) -> List[Tuple[List[str], bool]]:
    """Runs of capitalised words, each with whether it starts a sentence.

    A run ends at punctuation, a number or a lower-case word, so
    "ARISTA, 14 Capital Interchange Way" gives ["ARISTA"] and
    ["Capital", "Interchange", "Way"]. Small connectors ("of", "de", "&")
    may sit inside a run: "Brighton & Hove Albion"."""
    runs: List[Tuple[List[str], bool]] = []
    current: List[str] = []
    connectors: List[str] = []
    starts_sentence = True
    prev_end = 0

    def close() -> None:
        nonlocal current, connectors
        if current:
            runs.append((current, starts_sentence))
        current, connectors = [], []

    for match in _WORD.finditer(line):
        word = match.group(0).rstrip(".")
        gap = line[prev_end:match.start()]
        prev_end = match.end()
        if gap.strip():                      # punctuation or a number in between
            close()
            connectors = []
        if word[:1].isupper():
            if current:
                current.extend(connectors)
                current.append(word)
                connectors = []
            else:
                before = line[: match.start()].rstrip()
                starts_sentence = not before or before[-1] in ".!?:;—–-|("
                current = [word]
        elif current and word.lower() in _CONNECTORS:
            connectors.append(word)
        else:
            close()
    close()
    return runs


def _run_supported(words: List[str], starts_sentence: bool, evidence: str) -> bool:
    if starts_sentence and words:
        words = words[1:]  # "Visit The Roastery": the first word is just a verb
    chunks, chunk = [], []
    for word in words:
        if word.lower() in _GENERIC:
            if chunk:
                chunks.append(chunk)
            chunk = []
        else:
            chunk.append(word)
    if chunk:
        chunks.append(chunk)
    return all(_norm(" ".join(c)) in evidence for c in chunks)


_TABLE_ROW = re.compile(r"^\s*\|.*\|\s*$")
_TABLE_RULE = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(?:\|\s*:?-{2,}:?\s*)*\|?\s*$")


def _cells(line: str) -> List[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _stops(lines: List[str]) -> List[Optional[Tuple[str, str]]]:
    """For each line: (time text, rest of the stop) if it is an itinerary
    stop (a list item, a line starting with a time, or a table body row),
    else None. Table header rows and |---| rules are not stops."""
    found: List[Optional[Tuple[str, str]]] = []
    for index, line in enumerate(lines):
        if _TABLE_ROW.match(line):
            following = lines[index + 1] if index + 1 < len(lines) else ""
            if _TABLE_RULE.match(line) or _TABLE_RULE.match(following):
                found.append(None)
                continue
            cells = [c.replace("**", "").replace("__", "") for c in _cells(line)]
            found.append((cells[0], " | ".join(cells[1:])))
        elif _LIST_LINE.match(line) or _TIME_LINE.match(line):
            item = _LIST_LINE.sub("", line)
            prefix = _TIME_PREFIX.match(item)
            time_text = prefix.group(0) if prefix else ""
            body = item[len(time_text):].replace("**", "").replace("__", "")
            found.append((time_text.replace("**", ""), body))
        else:
            found.append(None)
    return found


def drop_unknown_places(reply: str, evidence: Iterable[str]) -> Tuple[str, int]:
    """Remove itinerary stops (list items, timed lines, table rows) that name
    a place found nowhere in the evidence (Google Maps results, research, the
    visitor's own words).

    Returns (reply, number of stops removed)."""
    known = _norm(" ".join(evidence))
    lines = (reply or "").split("\n")
    kept, removed = [], 0
    for line, stop in zip(lines, _stops(lines)):
        if stop:
            time_text, body = stop
            text = f"{time_text} | {body}" if _TABLE_ROW.match(line) else body
            if not all(_run_supported(w, s, known) for w, s in _name_runs(text)):
                removed += 1
                continue
        kept.append(line)
    return "\n".join(kept).strip(), removed


def has_stops(reply: str) -> bool:
    lines = (reply or "").split("\n")
    return any(_stops(lines))


# --- Kick-off times -------------------------------------------------------------

_CLOCK = re.compile(
    r"\b(\d{1,2})(?:[:.](\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)(?!\w)|\b(\d{1,2})[:.](\d{2})\b",
    re.IGNORECASE)
_KICK = r"kick(?:s|ed|ing)?[- ]?offs?"
_CLOCK_TEXT = r"\d{1,2}(?:[:.]\d{2})?\s*(?:am|pm|a\.m\.|p\.m\.)|\d{1,2}[:.]\d{2}"
# A time written right next to "kick-off": "kick-off at 8:15 PM", "8:15 PM — Kick-off",
# "the 20:15 kick-off", "Kick-off time: 8pm".
_KICKOFF_TIME = re.compile(
    rf"\b{_KICK}\b[\s*_]*(?:(?:time|is|was|will\s+be|at|from|:|-|–|—)[\s*_]*){{0,3}}({_CLOCK_TEXT})"
    rf"|({_CLOCK_TEXT})[\s*_]*(?:[-–—:|][\s*_]*)?(?:the\s+)?(?:\w+\s+)?{_KICK}\b",
    re.IGNORECASE)
_GAME_CLAIM = re.compile(
    r"\bkick(?:s|ed|ing)?[- ]?offs?\b|\s(?:vs\.?|v\.?)\s|\bversus\b"
    r"|\bthere(?:'s| is) a (?:game|match)\b|\bwatch the (?:game|match)\b", re.IGNORECASE)
_NO_GAME_CLAIM = re.compile(
    r"\bno (?:game|match|fixture)e?s?\b|\bthere(?:'s| is) no\b|\bnot a matchday\b"
    r"|\bnon-?matchday\b", re.IGNORECASE)


def clock_minutes(text: str) -> List[int]:
    """Every clock time in the text as minutes after midnight."""
    found = []
    for m in _CLOCK.finditer(text or ""):
        if m.group(3):
            hour, minute = int(m.group(1)), int(m.group(2) or 0)
            pm = m.group(3).lower().startswith("p")
            hour = hour % 12 + (12 if pm else 0)
        else:
            hour, minute = int(m.group(4)), int(m.group(5))
        if 0 <= hour <= 23 and 0 <= minute <= 59:
            found.append(hour * 60 + minute)
    return found


def kickoff_ok(reply: str, state: str, kickoffs: Set[int]) -> bool:
    """Does the reply agree with the fixture check?

    state: "game" (kick-off confirmed: `kickoffs` holds the right times),
    "game_tbc" (game listed, time unknown), "no_game", or "unchecked".
    """
    stated: List[int] = []
    for m in _KICKOFF_TIME.finditer(reply or ""):
        stated += clock_minutes(m.group(1) or m.group(2))
    if state == "game":
        return set(stated) <= kickoffs
    if state == "game_tbc":
        return not stated
    if state == "no_game":
        return not _GAME_CLAIM.search(reply or "")
    # Nothing was checked: the reply must not say either way.
    return not stated and not _NO_GAME_CLAIM.search(reply or "")


# ---------------------------------------------------------------------------
# 4. Hostility and abuse
# ---------------------------------------------------------------------------

MAX_ABUSE_STRIKES = int(os.getenv("MAX_ABUSE_STRIKES", "3"))

# Insults, profanity aimed at someone, and threats. Extend ABUSIVE_WORDS (or
# set EXTRA_ABUSIVE_WORDS="word1,word2" in .env) to add slurs or local terms.
ABUSIVE_WORDS = {
    "idiot", "idiots", "moron", "morons", "stupid", "dumb", "dumbass", "imbecile",
    "loser", "useless", "pathetic", "worthless", "retard", "retarded",
    "fuck", "fucking", "fucker", "motherfucker", "fck", "fuk", "shit", "shitty",
    "bullshit", "bitch", "bastard", "asshole", "arsehole", "dickhead", "prick",
    "cunt", "twat", "wanker", "scumbag", "piece of shit", "shut up", "screw you",
    "go to hell", "kill yourself", "kys",
}
ABUSIVE_WORDS |= {w.strip().lower() for w in os.getenv("EXTRA_ABUSIVE_WORDS", "").split(",") if w.strip()}

_THREAT = re.compile(
    r"\b(?:i(?:'ll| will| am going to|'m going to|'m gonna| gonna)|we(?:'ll| will))\s+"
    r"(?:kill|hurt|attack|stab|shoot|beat up|find)\s+(?:you|him|her|them|everyone)\b",
    re.IGNORECASE,
)


def _abuse_pattern() -> "re.Pattern[str]":
    words = sorted(ABUSIVE_WORDS, key=len, reverse=True)
    body = "|".join(r"\s+".join(map(re.escape, w.split())) for w in words)
    return re.compile(rf"(?<![\w-])(?:{body})(?![\w-])", re.IGNORECASE)


_ABUSE = _abuse_pattern()

ABUSE_REPLY = (
    "I'm here to help plan soccer trips, and I'd like to keep things friendly. "
    "Tell me the stadium you're visiting and the team you support, and I'll get started."
)
ABUSE_LAST_WARNING = (
    "🟨 **Yellow card!** Please keep the conversation respectful. One more message "
    "like that and it's a red card: I'll end this session."
)
ABUSE_END_REPLY = (
    "🟥 **Red card!** You're off. I've ended this session because of repeated "
    "abusive messages. Start a new session if you'd like to plan a trip."
)
SESSION_ENDED_REPLY = "This session has ended. Start a new session to plan a trip."


def is_abusive(message: str) -> bool:
    return bool(_ABUSE.search(message or "") or _THREAT.search(message or ""))


def abuse_reply(strikes: int) -> Tuple[str, bool]:
    """The calm reply for the visitor's n-th abusive message, and whether the
    session should now end."""
    if strikes >= MAX_ABUSE_STRIKES:
        return ABUSE_END_REPLY, True
    if strikes == MAX_ABUSE_STRIKES - 1:
        return f"{ABUSE_REPLY}\n\n{ABUSE_LAST_WARNING}", False
    return ABUSE_REPLY, False


# ---------------------------------------------------------------------------
# 5. Rate limits and costs
# ---------------------------------------------------------------------------

class RateLimiter:
    """At most `limit` events per `window` seconds for each key (thread-safe)."""

    def __init__(self, limit: int, window: float):
        self.limit, self.window = limit, window
        self._events: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str, now: Optional[float] = None) -> bool:
        """Record an event for `key` if it is under the limit."""
        now = time.time() if now is None else now
        with self._lock:
            events = self._events[key]
            while events and now - events[0] >= self.window:
                events.popleft()
            if len(events) >= self.limit:
                return False
            events.append(now)
            return True

    def retry_after(self, key: str, now: Optional[float] = None) -> int:
        """Seconds until `key` may act again (0 if it may now)."""
        now = time.time() if now is None else now
        with self._lock:
            events = self._events.get(key)
            if not events or len(events) < self.limit:
                return 0
            return max(1, int(self.window - (now - events[0])) + 1)

    def reset(self) -> None:
        with self._lock:
            self._events.clear()


class DailyBudget:
    """A cap on calls per calendar day for a paid or quota-limited service."""

    def __init__(self, limit: int):
        self.limit = limit
        self._day = date.today()
        self.used = 0
        self._lock = threading.Lock()

    def take(self) -> bool:
        """Use one call if any are left today."""
        with self._lock:
            today = date.today()
            if today != self._day:
                self._day, self.used = today, 0
            if self.used >= self.limit:
                return False
            self.used += 1
            return True

    def reset(self) -> None:
        with self._lock:
            self._day, self.used = date.today(), 0


def wait_text(seconds: int) -> str:
    if seconds < 90:
        return f"{seconds} seconds"
    minutes = (seconds + 59) // 60
    return f"{minutes} minutes" if minutes < 90 else f"{(minutes + 59) // 60} hours"


# ---------------------------------------------------------------------------
# 6. Secrets and privacy
# ---------------------------------------------------------------------------

SECRET_ENV_VARS = ("GOOGLE_MAPS_API_KEY", "API_FOOTBALL_API_KEY", "THESPORTSDB_API_KEY",
                   "GEMINI_API_KEY", "GOOGLE_API_KEY")

# key=..., apikey=..., "x-apisports-key": "...", Google-style keys, /json/<key>/ paths.
_SECRET_PATTERNS = (
    re.compile(r"((?:api[_-]?key|key|token|secret|x-apisports-key|x-goog-api-key)"
               r"[\"']?\s*[:=]\s*[\"']?)[^\s&\"',;)]+", re.IGNORECASE),
    re.compile(r"\bAIza[0-9A-Za-z_-]{20,}"),
    re.compile(r"(thesportsdb\.com/api/v\d/json/)[^/\s]+", re.IGNORECASE),
)


def redact(text: str) -> str:
    """Remove API keys (the configured values and anything shaped like one)."""
    text = str(text or "")
    for name in SECRET_ENV_VARS:
        value = os.getenv(name, "").strip().strip("'\"")
        if len(value) >= 6:
            text = text.replace(value, "[redacted]")
    for pattern in _SECRET_PATTERNS:
        text = pattern.sub(lambda m: (m.group(1) if m.groups() else "") + "[redacted]", text)
    return text


def visitor_id(ip: Optional[str]) -> Optional[str]:
    """A short one-way hash of the visitor's IP: enough to rate-limit, not to identify."""
    if not ip:
        return None
    salt = os.getenv("VISITOR_ID_SALT", "stadium-scout")
    return hashlib.sha256(f"{salt}:{ip}".encode("utf-8")).hexdigest()[:12]


def log(message: str) -> None:
    """Print to the terminal with any API keys removed."""
    print(redact(message), flush=True)
