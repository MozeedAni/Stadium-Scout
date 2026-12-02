"""Chat rendering: turns the message list into the avatar-and-bubble transcript,
including the "Proposed Google Maps Search" card with its Approve / Reject
buttons.

All text that comes from the visitor, the model or the web is HTML-escaped
here before it reaches the page.
"""

from __future__ import annotations

import html
import re
from typing import Any, Dict, List, Optional

import match_schedule as schedule  # kick-off times in the stadium's time zone

from . import art

# Fourth line of the proposal card: what the read-only web research covers.
RESEARCH_SCOPE = "Stadium visitor information and team context."

ONLINE_LABELS = {
    "online": "Online",
    "offline": "Offline",
    "warning": "Model missing",
    "checking": "Connecting",
}


# ---------------------------------------------------------------------------
# A small, safe Markdown renderer (bold, italics, links, lists, code)
# ---------------------------------------------------------------------------

_BULLET = re.compile(r"^(\s*)[-*+•]\s+(.*)$")
_NUMBER = re.compile(r"^(\s*)(\d{1,3})[.)]\s+(.*)$")
_HEADING = re.compile(r"^\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$")
_RULE = re.compile(r"^\s{0,3}([-*_])(?:\s*\1){2,}\s*$")
_FENCE = re.compile(r"^\s*(?:```|~~~)")
_CODE = re.compile(r"`([^`\n]+)`")
_LINK = re.compile(r"\[([^\]\n]+)\]\((\S+?)\)")
_BARE_URL = re.compile(r"(?<![\w/=\"'])https?://[^\s<>\"']+", re.IGNORECASE)
_SAFE_URL = re.compile(r"^https?://", re.IGNORECASE)
_HEX_COLOUR = re.compile(r"^#[0-9a-fA-F]{6}$")
_STASH = re.compile("\x00(\\d+)\x00")
_TABLE_ROW = re.compile(r"^\s*\|.*\|\s*$")
_TABLE_RULE = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(?:\|\s*:?-{2,}:?\s*)*\|?\s*$")


def _anchor(url: str, label_html: str) -> str:
    return (
        f'<a href="{html.escape(url, quote=True)}" target="_blank" '
        f'rel="noopener noreferrer">{label_html}</a>'
    )


def _emphasis(escaped: str) -> str:
    escaped = re.sub(r"\*\*(?=\S)(.+?)(?<=\S)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"(?<!\w)__(?=\S)(.+?)(?<=\S)__(?!\w)", r"<strong>\1</strong>", escaped)
    escaped = re.sub(
        r"(?<![\w*])\*(?=[^\s*])(.+?)(?<=[^\s*])\*(?![\w*])", r"<em>\1</em>", escaped
    )
    escaped = re.sub(
        r"(?<![\w_])_(?=[^\s_])(.+?)(?<=[^\s_])_(?![\w_])", r"<em>\1</em>", escaped
    )
    return escaped


def _inline(text: str) -> str:
    """Escape one line of text and apply inline Markdown."""
    stash: List[str] = []

    def keep(fragment: str) -> str:
        stash.append(fragment)
        return f"\x00{len(stash) - 1}\x00"

    def code(match: "re.Match[str]") -> str:
        return keep(f"<code>{html.escape(match.group(1))}</code>")

    def link(match: "re.Match[str]") -> str:
        label, url = match.group(1), match.group(2)
        if not _SAFE_URL.match(url):
            return match.group(0)
        return keep(_anchor(url, _emphasis(html.escape(label, quote=False))))

    def bare(match: "re.Match[str]") -> str:
        url = match.group(0)
        trailing = ""
        while url and url[-1] in ".,;:!?)]*_":
            if url[-1] == ")" and url.count("(") >= url.count(")"):
                break
            trailing = url[-1] + trailing
            url = url[:-1]
        return keep(_anchor(url, html.escape(url, quote=False))) + trailing

    text = _CODE.sub(code, text)
    text = _LINK.sub(link, text)
    text = _BARE_URL.sub(bare, text)
    text = _emphasis(html.escape(text, quote=False))
    return _STASH.sub(lambda match: stash[int(match.group(1))], text)


def _lines_html(lines: List[str]) -> str:
    return "<br>".join(_inline(line) for line in lines)


def _list_html(tag: str, start: int, items: List[Dict[str, Any]]) -> str:
    rows = []
    for item in items:
        inner = _lines_html(item["lines"])
        if item["sub"]:
            sub_rows = "".join(f"<li>{_lines_html(sub)}</li>" for sub in item["sub"])
            inner += f"<{item['sub_tag']}>{sub_rows}</{item['sub_tag']}>"
        rows.append(f"<li>{inner}</li>")
    start_attr = f' start="{start}"' if tag == "ol" and start != 1 else ""
    return f"<{tag}{start_attr}>{''.join(rows)}</{tag}>"


def _cells(row: str) -> List[str]:
    return [cell.strip() for cell in row.strip().strip("|").split("|")]


def _table_html(header: List[str], rows: List[List[str]]) -> str:
    """A Markdown table; rows are padded or cut to the header's width."""
    width = len(header)
    head = "".join(f"<th>{_inline(cell)}</th>" for cell in header)
    body = "".join(
        "<tr>" + "".join(f"<td>{_inline(cell)}</td>"
                         for cell in (row + [""] * width)[:width]) + "</tr>"
        for row in rows)
    return (f'<div class="ss-table"><table><thead><tr>{head}</tr></thead>'
            f"<tbody>{body}</tbody></table></div>")


def render_markdown(text: str) -> str:
    """Convert a reply written in simple Markdown into safe HTML."""
    lines = (text or "").replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    out: List[str] = []
    paragraph: List[str] = []
    items: List[Dict[str, Any]] = []
    state = {"tag": "", "start": 1, "indent": 0, "gap": False}
    fence: Optional[List[str]] = None
    table: Optional[Dict[str, Any]] = None
    source = lines.split("\n")

    def close_paragraph() -> None:
        if paragraph:
            out.append(f"<p>{_lines_html(paragraph)}</p>")
            paragraph.clear()

    def close_list() -> None:
        if items:
            out.append(_list_html(state["tag"], state["start"], items))
            items.clear()
        state["gap"] = False

    for index, raw in enumerate(source):
        if table is not None:
            if table["skip"]:            # the |---| line under the header
                table["skip"] = False
                continue
            if _TABLE_ROW.match(raw):
                table["rows"].append(_cells(raw))
                continue
            out.append(_table_html(table["header"], table["rows"]))
            table = None
        if fence is not None:
            if _FENCE.match(raw):
                out.append(f"<pre><code>{html.escape(chr(10).join(fence))}</code></pre>")
                fence = None
            else:
                fence.append(raw)
            continue
        if _FENCE.match(raw):
            close_paragraph()
            close_list()
            fence = []
            continue
        if not raw.strip():
            close_paragraph()
            state["gap"] = bool(items)
            continue

        following = source[index + 1] if index + 1 < len(source) else ""
        if _TABLE_ROW.match(raw) and _TABLE_RULE.match(following) and "|" in following:
            close_paragraph()
            close_list()
            table = {"header": _cells(raw), "rows": [], "skip": True}
            continue

        if _RULE.match(raw):
            close_paragraph()
            close_list()
            out.append("<hr>")
            continue

        bullet, number = _BULLET.match(raw), _NUMBER.match(raw)
        marker = bullet or number
        if marker:
            close_paragraph()
            tag = "ul" if bullet else "ol"
            indent = len(marker.group(1).expandtabs(4))
            content = marker.group(2) if bullet else marker.group(3)
            if items and indent >= state["indent"] + 2:
                parent = items[-1]            # one level of nesting
                if not parent["sub"]:
                    parent["sub_tag"] = tag
                parent["sub"].append([content])
            else:
                if items and tag != state["tag"]:
                    close_list()
                if not items:
                    state.update(tag=tag, indent=indent,
                                 start=int(number.group(2)) if number else 1)
                items.append({"lines": [content], "sub": [], "sub_tag": "ul"})
            state["gap"] = False
            continue

        heading = _HEADING.match(raw)
        if heading:
            close_paragraph()
            close_list()
            out.append(f"<h4>{_inline(heading.group(1))}</h4>")
            continue

        indented = raw[:1] == "\t" or raw[:2] == "  "
        if items and (indented or not state["gap"]):
            # Continuation of the current list item.
            target = items[-1]["sub"][-1] if items[-1]["sub"] else items[-1]["lines"]
            target.append(raw.strip())
            state["gap"] = False
            continue

        close_list()
        paragraph.append(raw.strip())

    if table is not None:
        out.append(_table_html(table["header"], table["rows"]))
    if fence is not None:
        out.append(f"<pre><code>{html.escape(chr(10).join(fence))}</code></pre>")
    close_paragraph()
    close_list()
    return "".join(out)


def _plain_html(text: str) -> str:
    """Visitor messages are shown exactly as typed (no Markdown)."""
    lines = (text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    return "<p>" + "<br>".join(html.escape(line, quote=False) for line in lines) + "</p>"


# ---------------------------------------------------------------------------
# Proposal card (the human approval gate)
# ---------------------------------------------------------------------------

_VERDICTS = {
    "approving": ("approved", art.ICON_CHECK, "Approved · searching Google Maps…"),
    "approved": ("approved", art.ICON_CHECK, "Approved · Google Maps search run"),
    "rejected": ("rejected", art.ICON_CROSS, "Rejected · no Google Maps search was run"),
    "cancelled": ("rejected", art.ICON_CROSS, "Cancelled · no Google Maps search was run"),
    "replaced": ("rejected", art.ICON_CROSS, "Replaced by a newer search · not run"),
}


def _proposal_html(search: Dict[str, Any], state: str) -> str:
    """`state` is pending, locked, approving, approved or rejected."""
    radius = search.get("radius_miles", "")
    unit = "mile" if str(radius) == "1" else "miles"
    rows = [
        ("Stadium", html.escape(str(search.get("stadium", "")), quote=False)),
        ("Team", html.escape(str(search.get("team", "")), quote=False)),
        ("Radius", f"{html.escape(str(radius), quote=False)} {unit}"),
        ("Research", RESEARCH_SCOPE),
    ]
    match = search.get("match")
    if isinstance(match, dict) and match.get("event"):
        when = f" · {match['when']}" if match.get("when") else ""
        rows.insert(2, ("Match", html.escape(f"{match['event']}{when}", quote=False)))
    details = "".join(f"<li><strong>{label}:</strong> {value}</li>" for label, value in rows)

    if state in _VERDICTS:
        tone, icon, label = _VERDICTS[state]
        footer = (
            f'<p class="ss-proposal__verdict ss-proposal__verdict--{tone}">{icon}'
            f"<span>{label}</span></p>"
        )
    else:
        disabled = " disabled" if state == "locked" else ""
        footer = (
            '<div class="ss-proposal__actions">'
            f'<button type="button" class="ss-btn ss-btn--approve" data-ss-action="approve"'
            f"{disabled}>{art.ICON_CHECK}<span>Approve</span></button>"
            f'<button type="button" class="ss-btn ss-btn--reject" data-ss-action="reject"'
            f"{disabled}>{art.ICON_CROSS}<span>Reject</span></button>"
            "</div>"
        )
    return (
        '<div class="ss-proposal">'
        '<p class="ss-proposal__title">Proposed Google Maps Search:</p>'
        f'<ul class="ss-proposal__list">{details}</ul>{footer}</div>'
    )


def last_assistant_index(messages: List[Dict[str, Any]]) -> int:
    return max(
        (i for i, message in enumerate(messages or []) if message.get("role") != "user"),
        default=-1,
    )


def stamp_proposal(
    messages: List[Dict[str, Any]],
    search: Optional[Dict[str, Any]],
    decision: str,
    index: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """Record the visitor's decision on the assistant message that proposed the
    search (by default the latest one), so the transcript keeps showing what was
    approved, rejected or replaced."""
    messages = list(messages or [])
    if index is None:
        index = last_assistant_index(messages)
    if not search or not 0 <= index < len(messages):
        return messages
    messages[index] = {
        **messages[index],
        "proposal": {
            "stadium": search.get("stadium", ""),
            "team": search.get("team", ""),
            "radius_miles": search.get("radius_miles", ""),
            "match": search.get("match"),
            "decision": decision,
        },
    }
    return messages


# ---------------------------------------------------------------------------
# Match fixtures (from match_schedule.py)
# ---------------------------------------------------------------------------

def _fixture_card(fixture: Dict[str, Any]) -> str:
    esc = lambda value: html.escape(str(value or ""), quote=True)
    kickoff = schedule.local_kickoff(fixture)
    if kickoff is not None:
        day = (f'<span>{kickoff:%a}</span><b>{kickoff.day}</b><span>{kickoff:%b}</span>')
        zone = "local time" if schedule.is_local_time(fixture) else "UTC"
        clock = f"{kickoff:%H:%M} {zone}" if fixture.get("time_known") else "Time TBC"
    else:
        day, clock = '<b>?</b><span>TBC</span>', "Date TBC"
    if fixture.get("score") and not fixture.get("upcoming"):
        clock = f"Full time {fixture['score']}"
    meta = " · ".join(p for p in (clock, fixture.get("competition")) if p)
    place = esc(fixture.get("place") or "Venue not listed")
    if fixture.get("maps_url"):
        place = (f'<a href="{esc(fixture["maps_url"])}" target="_blank" '
                 f'rel="noopener noreferrer">{place}</a>')
    label = f"{fixture.get('home', '')} vs {fixture.get('away', '')}"
    action = (
        '<button type="button" class="ss-btn ss-btn--approve ss-fixture__plan" '
        f'data-ss-action="plan-fixture" data-event-id="{esc(fixture.get("id"))}" '
        f'data-label="{esc(label)}">{art.ICON_PIN}<span>Plan this trip</span></button>'
        if fixture.get("upcoming") and fixture.get("venue") else
        '<span class="ss-fixture__done">Played</span>' if not fixture.get("upcoming") else ""
    )
    return (
        '<div class="ss-fixture">'
        f'<div class="ss-fixture__date" aria-hidden="true">{day}</div>'
        '<div class="ss-fixture__body">'
        f'<p class="ss-fixture__teams">{esc(fixture.get("home"))} <i>vs</i> '
        f'{esc(fixture.get("away"))}</p>'
        f'<p class="ss-fixture__meta">{esc(meta)}</p>'
        f'<p class="ss-fixture__venue">{art.ICON_PIN}{place}</p>'
        f"</div>{action}</div>"
    )


def _fixtures_html(message: Dict[str, Any]) -> str:
    fixtures = message.get("fixtures") or []
    title = html.escape(str(message.get("fixtures_title") or "Fixtures"), quote=False)
    cards = "".join(_fixture_card(f) for f in fixtures)
    source = html.escape(str(message.get("fixtures_source") or "TheSportsDB"), quote=False)
    local = [schedule.is_local_time(f) for f in fixtures]
    times = ("kick-off times in each stadium's local time" if all(local) else
             "kick-off times in UTC" if not any(local) else
             "kick-off times in local time, or UTC where marked")
    note = "".join(
        f"<p>{_inline(line)}</p>"
        for line in str(message.get("content") or "").split("\n\n")[1:]
        if "cancelled" in line
    )
    return (
        f'<div class="ss-md"><p><strong>{title}</strong></p></div>'
        f'<div class="ss-fixtures">{cards}</div>'
        f'<p class="ss-fixtures__source">Schedule from {source} · {times}</p>'
        f'<div class="ss-md">{note}</div>'
    )


# ---------------------------------------------------------------------------
# Itinerary PDF (from itinerary_pdf.py, built when the itinerary is written)
# ---------------------------------------------------------------------------

def _pdf_html(message: Dict[str, Any]) -> str:
    """"Keep your itinerary" prompt with a Download PDF button. The PDF travels
    in the page (base64) and app.js saves it, so no file is kept on the server."""
    esc = lambda value: html.escape(str(value or ""), quote=True)
    return (
        '<div class="ss-pdf">'
        '<p class="ss-pdf__text"><strong>Keep your itinerary:</strong> '
        "download it as a PDF to take with you on the day.</p>"
        '<button type="button" class="ss-btn ss-btn--approve ss-pdf__download" '
        f'data-ss-action="download-pdf" data-file="{esc(message.get("pdf_name"))}" '
        f'data-pdf="{esc(message.get("pdf"))}">{art.ICON_DOWNLOAD}<span>Download PDF</span></button>'
        "</div>"
    )


# ---------------------------------------------------------------------------
# Transcript
# ---------------------------------------------------------------------------

_TYPING = (
    '<div class="ss-typing" role="status" aria-label="Stadium Scout is working">'
    "<i></i><i></i><i></i></div>"
)

_NEW_SESSION = (
    '<div class="ss-chatlog__notice">'
    '<button type="button" class="ss-btn ss-btn--ghost" data-ss-action="new-session">'
    f"{art.ICON_REFRESH}Start a new session</button></div>"
)


def _row(role: str, inner: str, *, proposal: bool = False, fresh: bool = False,
         typing: bool = False, avatar_url: str = "") -> str:
    classes = [f"ss-msg ss-msg--{role}"]
    if fresh:
        classes.append("ss-msg--fresh")
    if typing:
        classes.append("ss-msg--typing")
    bubble = "ss-bubble ss-bubble--proposal" if proposal else "ss-bubble"
    avatar = art.ICON_USER if role == "user" else ""
    if role == "user" and avatar_url:
        # The club crest sits over the default icon; if it fails to load,
        # app.js removes it and the icon shows again.
        avatar += (f'<img class="ss-avatar__crest" src="{html.escape(avatar_url, quote=True)}" '
                   'alt="" loading="lazy" referrerpolicy="no-referrer">')
    return (
        f'<div class="{" ".join(classes)}">'
        f'<div class="ss-avatar ss-avatar--{role}" aria-hidden="true">{avatar}</div>'
        f'<div class="{bubble}">{inner}</div></div>'
    )


def render_chat(
    messages: List[Dict[str, Any]],
    pending: Optional[Dict[str, Any]] = None,
    *,
    typing: bool = False,
    decision: str = "",
    exhausted: bool = False,
    status: str = "",
    fresh: int = 1,
    avatar_url: str = "",
    theme: str = "",
) -> str:
    """Render the conversation.

    pending    the queued Google Maps search (if any); its card is attached to
               the most recent assistant message.
    typing     show the "working" dots as a last assistant row.
    decision   "approving" while an approved search is running.
    exhausted  the session hit a limit: offer a "Start a new session" button.
    status     short status line for screen readers.
    fresh      how many trailing messages fade in (the rest stay still).
    avatar_url the visitor's club crest (already checked against trusted hosts).
    theme      "accent light pale deep" hex colours of the visitor's team
               (scout_ui/theme.py), or "" for the default green.
    """
    messages = list(messages or [])
    last_bot = last_assistant_index(messages)
    rows = []
    for index, message in enumerate(messages):
        is_user = message.get("role") == "user"
        content = message.get("content")
        text = content if isinstance(content, str) else str(content or "")
        is_fresh = index >= len(messages) - fresh

        if is_user:
            rows.append(_row("user", f'<div class="ss-md">{_plain_html(text)}</div>',
                             fresh=is_fresh, avatar_url=avatar_url))
            continue

        card = ""
        stamped = message.get("proposal")
        if stamped:
            card = _proposal_html(stamped, stamped.get("decision", "approved"))
        elif pending and index == last_bot:
            card = _proposal_html(pending, decision or ("locked" if typing else "pending"))
        if message.get("fixtures"):
            body = _fixtures_html(message)
        else:
            body = f'<div class="ss-md">{render_markdown(text)}</div>'
        if message.get("pdf"):
            body += _pdf_html(message)
        rows.append(_row("bot", body + card, proposal=bool(card or message.get("fixtures")),
                         fresh=is_fresh))

    if typing:
        rows.append(_row("bot", _TYPING, fresh=True, typing=True))
    elif exhausted:
        rows.append(_NEW_SESSION)
    if status:
        rows.append(f'<p class="ss-sr-only" role="status">{html.escape(status)}</p>')
    shades = theme.split()
    theme_attr = (f' data-ss-theme="{html.escape(" ".join(shades), quote=True)}"'
                  if len(shades) == 4 and all(_HEX_COLOUR.match(c) for c in shades) else "")
    return f'<div class="ss-chatlog ss-root"{theme_attr}>{"".join(rows)}</div>'


def render_online(state: str = "checking", detail: str = "") -> str:
    """The status pill in the header (Online / Offline / Model missing)."""
    state = state if state in ONLINE_LABELS else "checking"
    title = f' title="{html.escape(detail, quote=True)}"' if detail else ""
    return (
        f'<div class="ss-online ss-online--{state} ss-root" role="status"{title}>'
        '<span class="ss-online__dot" aria-hidden="true"></span>'
        f'<span class="ss-online__label">{ONLINE_LABELS[state]}</span></div>'
    )
