---
title: Stadium Scout
emoji: ⚽
colorFrom: green
colorTo: gray
sdk: gradio
sdk_version: 6.33.0
python_version: "3.11"
app_file: milestone2_rewritten.py
pinned: false
---

# Stadium-Scout
AI agent for soccer stadium itineraries. This branch (`gemini-hf-spaces`)
uses the Google Gemini API instead of a local Ollama model, so it can run on
Hugging Face Spaces.

## Run locally

    python3 -m venv .venv
    .venv/bin/pip install -r requirements.txt
    .venv/bin/python milestone2_rewritten.py

Put your keys in a `.env` file (it is git-ignored):

    GEMINI_API_KEY=...          # https://aistudio.google.com/apikey
    GOOGLE_MAPS_API_KEY=...
    API_FOOTBALL_API_KEY=...    # optional: game checks
    THESPORTSDB_API_KEY=...     # optional: defaults to the free test key

Optional settings: `GEMINI_MODEL` (default `gemini-3.8-flash`),
`GEMINI_THINKING_LEVEL` (`minimal`, `low`, `medium`, `high`; default `low`;
empty uses the model's default), `GEMINI_MAX_OUTPUT_TOKENS` (default 4096, room for a full-day table),
`GEMINI_TIMEOUT_SECONDS` (default 60), `MAX_GEOCODES_PER_DAY` (default 300:
Google geocoding used to find each stadium's time zone; each place is looked
up once and reused).

## Deploy to Hugging Face Spaces

1. Create a new Space with the **Gradio** SDK.
2. In the Space's **Settings → Variables and secrets**, add `GEMINI_API_KEY`,
   `GOOGLE_MAPS_API_KEY` and (optionally) `API_FOOTBALL_API_KEY` as
   **Secrets**. Also add a `VISITOR_ID_SALT` secret (any random string).
3. Upload the code with the `hf` CLI (it handles the images for you). The
   excludes keep your local key files and virtualenv off the Space:

       hf auth login
       hf upload YOUR_USERNAME/stadium-scout . --repo-type=space \
         --exclude "*.env" ".env" ".venv/*" "__pycache__/*" "*.bak" \
                   ".idea/*" ".claude/*" "milestone1/*" "Stadium Scout Git/*" "*.docx"

The YAML block at the top of this file tells Spaces to run
`milestone2_rewritten.py` with Gradio 6.33. `packages.txt` installs the
DejaVu font, which the itinerary PDF uses for accented names.

## Full-day itineraries

The itinerary is a full day, morning to night, written as a table with
**Time | Activity | Location & Logistics** columns. Python builds the day's
times (`matchday_timeline()` / `visit_timeline()` in `stadium_fixtures.py`)
around the confirmed kick-off, or around the stadium visit on a non-matchday;
the model fills each slot with real places.

Each approved Maps search makes two Places Nearby Search requests: food and
drink (closest first) and things to do such as museums, parks and attractions
(most popular first). They ask only for Pro-tier fields (name, address, type,
map link). Opening hours, prices and ratings are left out on purpose, because
any one of them bills the whole request at Google's Enterprise rate.

Each table row that moves to a new stop gets a **Directions** link from the
previous stop (`directions.py`). These are plain Google Maps URLs built from
the names and addresses the app already has, so they make no API request and
cost nothing; Google Maps shows the route and travel time when opened.

## Itinerary PDF

After an itinerary is written, the chat offers it as a PDF ("Download PDF").
The PDF is made in memory (`itinerary_pdf.py`, fpdf2) and saved by the
browser; nothing is stored on the server. Try it alone with
`python itinerary_pdf.py`.
