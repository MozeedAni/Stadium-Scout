"""Itinerary PDFs for Stadium Scout.

Turns the itinerary the visitor sees in the chat (Markdown) into a one-file
PDF they can download and keep. Read-only: nothing is stored on the server;
the PDF is built in memory and handed to the browser.

Uses fpdf2. Names like "Estádio do Dragão" need a Unicode font, so one is
looked for in this order: the PDF_FONT setting, DejaVu Sans (installed on
Hugging Face Spaces by packages.txt, and on most Linux systems), Arial
(macOS and Windows), Arial Unicode (older macOS). Without any of them the PDF still works,
with accents kept where Latin-1 allows and other characters simplified.

Try it on its own:

    python itinerary_pdf.py        # writes sample_itinerary.pdf
"""

from __future__ import annotations

import html
import os
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from fpdf import FPDF
from fpdf.fonts import FontFace

GREEN = (22, 101, 52)
GREY = (90, 98, 110)

# Regular, bold, italic, bold italic (a missing style reuses the regular file).
_FONT_SETS = [
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
     "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
     "/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf",
     "/usr/share/fonts/truetype/dejavu/DejaVuSans-BoldOblique.ttf"),
    ("/usr/share/fonts/dejavu/DejaVuSans.ttf",
     "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
     "/usr/share/fonts/dejavu/DejaVuSans-Oblique.ttf",
     "/usr/share/fonts/dejavu/DejaVuSans-BoldOblique.ttf"),
    ("/System/Library/Fonts/Supplemental/Arial.ttf",
     "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
     "/System/Library/Fonts/Supplemental/Arial Italic.ttf",
     "/System/Library/Fonts/Supplemental/Arial Bold Italic.ttf"),
    ("/System/Library/Fonts/Supplemental/Arial Unicode.ttf",),
    ("/Library/Fonts/Arial Unicode.ttf",),
    ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf",
     "C:/Windows/Fonts/ariali.ttf", "C:/Windows/Fonts/arialbi.ttf"),
]

# Plain stand-ins for characters the built-in (Latin-1) font can't draw.
_LATIN1_SWAPS = {"·": "-", "—": "-", "–": "-", "“": '"', "”": '"', "‘": "'", "’": "'",
                 "…": "...", "•": "-", "→": "->", "✓": "v"}


def _unicode_font() -> Optional[List[str]]:
    """Files for regular, bold, italic and bold italic, or None."""
    custom = os.getenv("PDF_FONT", "").strip()
    sets = ([(custom,)] if custom else []) + _FONT_SETS
    for files in sets:
        if Path(files[0]).is_file():
            regular = files[0]
            styles = list(files[1:]) + [None] * (4 - len(files))
            return [regular] + [f if f and Path(f).is_file() else regular for f in styles[:3]]
    return None


def _keep_drawable(text: str, unicode_font: bool) -> str:
    """Drop emoji (no PDF font here has them); without a Unicode font, keep to Latin-1."""
    text = "".join(ch for ch in text if ord(ch) < 0x1F000 and not 0x2600 <= ord(ch) < 0x2800
                   and unicodedata.category(ch) != "Cs" and ch != "\ufe0f")
    if unicode_font:
        return text
    for old, new in _LATIN1_SWAPS.items():
        text = text.replace(old, new)
    plain = []
    for ch in text:
        try:
            ch.encode("latin-1")
            plain.append(ch)
        except UnicodeEncodeError:
            plain.append(unicodedata.normalize("NFKD", ch).encode("latin-1", "ignore").decode("latin-1") or "?")
    return "".join(plain)


# ---------------------------------------------------------------------------
# Markdown (as the chat shows it) -> the small HTML subset fpdf2 draws
# ---------------------------------------------------------------------------

_LINK = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")
_BOLD = re.compile(r"\*\*(.+?)\*\*")
_ITALIC = re.compile(r"(?<![*\w])\*(?!\s)(.+?)(?<!\s)\*(?![*\w])")
_BULLET = re.compile(r"^\s*[-*•]\s+(.*)$")
_NUMBERED = re.compile(r"^\s*\d+[.)]\s+(.*)$")
_HEADING = re.compile(r"^\s*(#{1,6})\s+(.*)$")
_TABLE_ROW = re.compile(r"^\s*\|.*\|\s*$")
_TABLE_RULE = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(?:\|\s*:?-{2,}:?\s*)*\|?\s*$")
# Column widths (percent) for the itinerary's Time | Activity | Location & Logistics.
_THREE_COLUMNS = (16, 38, 46)


def _cells(row: str) -> List[str]:
    return [cell.strip() for cell in row.strip().strip("|").split("|")]


def _plain_cell(text: str) -> str:
    """Table cells are drawn as plain text: links keep their label, emphasis marks go."""
    text = _LINK.sub(lambda m: m[1], text)
    return text.replace("**", "").replace("__", "").replace("*", "")


def split_tables(markdown: str) -> List[tuple]:
    """The itinerary as ("html", html) and ("table", header, rows) pieces, in order."""
    pieces: List[tuple] = []
    lines = (markdown or "").splitlines()
    text: List[str] = []
    index = 0
    while index < len(lines):
        line = lines[index]
        following = lines[index + 1] if index + 1 < len(lines) else ""
        if _TABLE_ROW.match(line) and _TABLE_RULE.match(following) and "|" in following:
            if text:
                pieces.append(("html", markdown_to_html("\n".join(text))))
                text = []
            header, rows = _cells(line), []
            index += 2                      # the header and its |---| line
            while index < len(lines) and _TABLE_ROW.match(lines[index]):
                rows.append(_cells(lines[index]))
                index += 1
            pieces.append(("table", header, rows))
            continue
        text.append(line)
        index += 1
    if text:
        pieces.append(("html", markdown_to_html("\n".join(text))))
    return pieces


def _inline(text: str) -> str:
    links: List[str] = []

    def keep_link(match: "re.Match[str]") -> str:
        links.append(f'<a href="{html.escape(match[2], quote=True)}">{html.escape(match[1])}</a>')
        return f"\x00{len(links) - 1}\x00"

    text = html.escape(_LINK.sub(keep_link, text), quote=False)
    text = _BOLD.sub(r"<b>\1</b>", text)
    text = _ITALIC.sub(r"<i>\1</i>", text)
    return re.sub(r"\x00(\d+)\x00", lambda m: links[int(m[1])], text)


def markdown_to_html(markdown: str) -> str:
    parts: List[str] = []
    open_list = ""
    paragraph: List[str] = []

    def flush_paragraph() -> None:
        if paragraph:
            parts.append(f"<p>{'<br>'.join(paragraph)}</p>")
            paragraph.clear()

    def close_list() -> None:
        nonlocal open_list
        if open_list:
            parts.append(f"</{open_list}>")
            open_list = ""

    for line in (markdown or "").splitlines():
        bullet, numbered, heading = _BULLET.match(line), _NUMBERED.match(line), _HEADING.match(line)
        if bullet or numbered:
            flush_paragraph()
            kind = "ul" if bullet else "ol"
            if open_list != kind:
                close_list()
                parts.append(f"<{kind}>")
                open_list = kind
            parts.append(f"<li>{_inline((bullet or numbered)[1])}</li>")
            continue
        close_list()
        if not line.strip():
            flush_paragraph()
        elif heading:
            flush_paragraph()
            level = min(len(heading[1]) + 1, 4)  # "#" becomes h2: the page title is h1
            parts.append(f"<h{level}>{_inline(heading[2])}</h{level}>")
        else:
            paragraph.append(_inline(line.strip()))
    flush_paragraph()
    close_list()
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# The PDF
# ---------------------------------------------------------------------------

class _ItineraryPDF(FPDF):
    family = "helvetica"

    def footer(self) -> None:
        self.set_y(-14)
        self.set_font(self.family, size=8)
        self.set_text_color(*GREY)
        dot = "·" if self.family == "scout" else "-"  # the built-in font has no "·"
        self.cell(0, 6, f"Stadium Scout {dot} page {self.page_no()}/{{nb}}", align="C")


def build_pdf(itinerary: str, details: Optional[Dict[str, str]] = None) -> bytes:
    """The itinerary (chat Markdown) as PDF bytes.

    details: labelled facts shown under the title, e.g.
             {"Stadium": "Emirates Stadium", "Team": "Arsenal", "Date": "Sat 5 Dec 2026"}
    """
    pdf = _ItineraryPDF(format="A4")
    fonts = _unicode_font()
    if fonts:
        pdf.family = "scout"
        for style, path in zip(("", "B", "I", "BI"), fonts):
            pdf.add_font("scout", style=style, fname=path)
    unicode_font = bool(fonts)
    clean = lambda text: _keep_drawable(str(text or ""), unicode_font)

    pdf.set_title("Stadium Scout itinerary")
    pdf.set_author("Stadium Scout")
    pdf.set_margins(18, 18, 18)
    pdf.set_auto_page_break(True, margin=20)
    pdf.alias_nb_pages()
    pdf.add_page()

    pdf.set_font(pdf.family, "B", 20)
    pdf.set_text_color(*GREEN)
    pdf.cell(0, 10, clean("Your matchday itinerary"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font(pdf.family, size=9)
    pdf.set_text_color(*GREY)
    pdf.cell(0, 6, clean(f"Stadium Scout · made {datetime.now():%d %b %Y}"),
             new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)

    facts = [(k, v) for k, v in (details or {}).items() if v]
    if facts:
        pdf.set_text_color(30, 30, 30)
        for label, value in facts:
            pdf.set_font(pdf.family, "B", 10)
            pdf.cell(28, 6, clean(label))
            pdf.set_font(pdf.family, size=10)
            pdf.multi_cell(0, 6, clean(value), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(2)

    pdf.set_draw_color(*GREEN)
    pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
    pdf.ln(4)

    pdf.set_text_color(30, 30, 30)
    pdf.set_font(pdf.family, size=11)
    html_style = dict(
        font_family=pdf.family,
        li_prefix_color=GREEN,
        ul_bullet_char="•" if unicode_font else "-",
        tag_styles={
            "h2": FontFace(color=GREEN, size_pt=15, emphasis="BOLD"),
            "h3": FontFace(color=GREEN, size_pt=13, emphasis="BOLD"),
            "h4": FontFace(color=GREEN, size_pt=12, emphasis="BOLD"),
            "a": FontFace(color=GREEN, emphasis="UNDERLINE"),
        },
        warn_on_tags_not_matching=False,
    )
    for piece in split_tables(clean(itinerary)):
        if piece[0] == "html":
            pdf.write_html(piece[1], **html_style)
            continue
        header, rows = piece[1], piece[2]
        width = len(header)
        pdf.ln(2)
        pdf.set_font(pdf.family, size=9.5)
        with pdf.table(
            col_widths=_THREE_COLUMNS if width == 3 else None,
            text_align="LEFT",
            line_height=5,
            padding=(1.6, 2),
            borders_layout="HORIZONTAL_LINES",
            headings_style=FontFace(emphasis="BOLD", color=(255, 255, 255), fill_color=GREEN),
            first_row_as_headings=True,
        ) as table:
            for cells in [header] + rows:
                row = table.row()
                for cell in (cells + [""] * width)[:width]:
                    link = _LINK.search(cell)           # e.g. the cell's Directions link
                    row.cell(_plain_cell(cell), link=link[2] if link else None)
        pdf.set_font(pdf.family, size=11)
        pdf.ln(3)

    pdf.ln(4)
    pdf.set_font(pdf.family, "I", 8)
    pdf.set_text_color(*GREY)
    pdf.multi_cell(0, 4.5, clean(
        "Times are suggestions. Check kick-off times with the club and opening hours "
        "with each venue before you travel. Stadium Scout makes no bookings."))
    return bytes(pdf.output())


def file_name(stadium: str = "", day: str = "") -> str:
    """A safe download name, e.g. "stadium-scout-emirates-stadium-2026-12-05.pdf"."""
    words = unicodedata.normalize("NFKD", f"{stadium} {day}").encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", words.lower()).strip("-")[:60].strip("-")
    return f"stadium-scout-{slug}.pdf" if slug else "stadium-scout-itinerary.pdf"


if __name__ == "__main__":
    sample = (
        "**Matchday at the Emirates** — Arsenal vs Brentford\n\n"
        "A relaxed day in Highbury before an evening kick-off.\n\n"
        "| Time | Activity | Location & Logistics |\n"
        "|---|---|---|\n"
        "| 10:30 AM | Morning at the Arsenal Museum | Emirates Stadium |\n"
        "| **5:00 PM** | Dinner at The Tollington | 115 Hornsey Rd · book ahead |\n"
        "| 6:45 PM | Arrive at the stadium | Allow time for security |\n"
        "| 7:45 PM | Kick-off ⚽ | Emirates Stadium |\n\n"
        "Times are suggestions.\n\n"
        "**Nearby places found by Google Maps:**\n\n"
        "- **The Tollington** — 115 Hornsey Rd, London · 4.4/5  "
        "[Open in Google Maps](https://www.google.com/maps/search/?api=1&query=The+Tollington)\n"
    )
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "sample_itinerary.pdf")
    out.write_bytes(build_pdf(sample, {"Stadium": "Emirates Stadium, London", "Team": "Arsenal",
                                       "Date": "Saturday 5 December 2026 at 5pm"}))
    print(f"Wrote {out} ({out.stat().st_size // 1024} KB)")
