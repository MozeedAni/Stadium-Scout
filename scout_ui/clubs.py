"""Clubs of the 2025-26 Premier League, La Liga, Serie A and Bundesliga, each
with its home stadium and its two main colours.

Used by the Plan form's "Random" buttons and for the team colour theme.
`stadium` includes the city so the map search geocodes it unambiguously.
Update this list when clubs are promoted or relegated.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Dict, Optional, Tuple

# (league, team, stadium with city, primary colour, secondary colour)
CLUBS: Tuple[Tuple[str, str, str, str, str], ...] = (
    # Premier League
    ("Premier League", "Arsenal FC", "Emirates Stadium, London", "#EF0107", "#FFFFFF"),
    ("Premier League", "Aston Villa", "Villa Park, Birmingham", "#670E36", "#95BFE5"),
    ("Premier League", "AFC Bournemouth", "Vitality Stadium, Bournemouth", "#DA291C", "#000000"),
    ("Premier League", "Brentford FC", "Gtech Community Stadium, London", "#E30613", "#FFFFFF"),
    ("Premier League", "Brighton & Hove Albion", "Amex Stadium, Brighton", "#0057B8", "#FFFFFF"),
    ("Premier League", "Burnley FC", "Turf Moor, Burnley", "#6C1D45", "#99D6EA"),
    ("Premier League", "Chelsea FC", "Stamford Bridge, London", "#034694", "#FFFFFF"),
    ("Premier League", "Crystal Palace", "Selhurst Park, London", "#1B458F", "#C4122E"),
    ("Premier League", "Everton FC", "Hill Dickinson Stadium, Liverpool", "#003399", "#FFFFFF"),
    ("Premier League", "Fulham FC", "Craven Cottage, London", "#FFFFFF", "#000000"),
    ("Premier League", "Leeds United", "Elland Road, Leeds", "#FFFFFF", "#1D428A"),
    ("Premier League", "Liverpool FC", "Anfield, Liverpool", "#C8102E", "#00B2A9"),
    ("Premier League", "Manchester City", "Etihad Stadium, Manchester", "#6CABDD", "#1C2C5B"),
    ("Premier League", "Manchester United", "Old Trafford, Manchester", "#DA291C", "#FBE122"),
    ("Premier League", "Newcastle United", "St James' Park, Newcastle", "#241F20", "#FFFFFF"),
    ("Premier League", "Nottingham Forest", "City Ground, Nottingham", "#DD0000", "#FFFFFF"),
    ("Premier League", "Sunderland AFC", "Stadium of Light, Sunderland", "#EB172B", "#FFFFFF"),
    ("Premier League", "Tottenham Hotspur", "Tottenham Hotspur Stadium, London", "#FFFFFF", "#132257"),
    ("Premier League", "West Ham United", "London Stadium, London", "#7A263A", "#1BB1E7"),
    ("Premier League", "Wolverhampton Wanderers", "Molineux Stadium, Wolverhampton", "#FDB913", "#231F20"),
    # La Liga
    ("La Liga", "Deportivo Alavés", "Estadio de Mendizorroza, Vitoria-Gasteiz", "#0761AF", "#FFFFFF"),
    ("La Liga", "Athletic Club", "San Mamés, Bilbao", "#EE2523", "#FFFFFF"),
    ("La Liga", "Atlético Madrid", "Estadio Metropolitano, Madrid", "#CB3524", "#272E61"),
    ("La Liga", "FC Barcelona", "Camp Nou, Barcelona", "#A50044", "#004D98"),
    ("La Liga", "Celta Vigo", "Estadio de Balaídos, Vigo", "#8AC3EE", "#FFFFFF"),
    ("La Liga", "Elche CF", "Estadio Manuel Martínez Valero, Elche", "#05642C", "#FFFFFF"),
    ("La Liga", "RCD Espanyol", "RCDE Stadium, Cornellà de Llobregat", "#007FC8", "#FFFFFF"),
    ("La Liga", "Getafe CF", "Coliseum, Getafe", "#005999", "#FFFFFF"),
    ("La Liga", "Girona FC", "Estadi Montilivi, Girona", "#CD2534", "#FFFFFF"),
    ("La Liga", "Levante UD", "Estadi Ciutat de València, Valencia", "#B4053F", "#004F9F"),
    ("La Liga", "RCD Mallorca", "Estadi Mallorca Son Moix, Palma", "#E20613", "#000000"),
    ("La Liga", "CA Osasuna", "Estadio El Sadar, Pamplona", "#D91A21", "#0A346F"),
    ("La Liga", "Rayo Vallecano", "Estadio de Vallecas, Madrid", "#FFFFFF", "#E53027"),
    ("La Liga", "Real Betis", "Estadio Benito Villamarín, Seville", "#00954C", "#FFFFFF"),
    ("La Liga", "Real Madrid", "Santiago Bernabéu Stadium, Madrid", "#FFFFFF", "#FEBE10"),
    ("La Liga", "Real Oviedo", "Estadio Carlos Tartiere, Oviedo", "#0057A3", "#FFFFFF"),
    ("La Liga", "Real Sociedad", "Reale Arena, San Sebastián", "#0067B1", "#FFFFFF"),
    ("La Liga", "Sevilla FC", "Estadio Ramón Sánchez-Pizjuán, Seville", "#FFFFFF", "#D81E05"),
    ("La Liga", "Valencia CF", "Estadio de Mestalla, Valencia", "#FFFFFF", "#F18E00"),
    ("La Liga", "Villarreal CF", "Estadio de la Cerámica, Villarreal", "#FFE667", "#005187"),
    # Serie A
    ("Serie A", "Atalanta", "Gewiss Stadium, Bergamo", "#1E71B8", "#000000"),
    ("Serie A", "Bologna FC", "Stadio Renato Dall'Ara, Bologna", "#A21C26", "#1A2F48"),
    ("Serie A", "Cagliari Calcio", "Unipol Domus, Cagliari", "#B11C29", "#002350"),
    ("Serie A", "Como 1907", "Stadio Giuseppe Sinigaglia, Como", "#004B93", "#FFFFFF"),
    ("Serie A", "US Cremonese", "Stadio Giovanni Zini, Cremona", "#C8102E", "#A7A9AC"),
    ("Serie A", "ACF Fiorentina", "Stadio Artemio Franchi, Florence", "#482E92", "#FFFFFF"),
    ("Serie A", "Genoa CFC", "Stadio Luigi Ferraris, Genoa", "#AD1919", "#001D45"),
    ("Serie A", "Hellas Verona", "Stadio Marcantonio Bentegodi, Verona", "#FFE600", "#002C5F"),
    ("Serie A", "Inter Milan", "San Siro, Milan", "#010E80", "#000000"),
    ("Serie A", "Juventus", "Allianz Stadium, Turin", "#000000", "#FFFFFF"),
    ("Serie A", "SS Lazio", "Stadio Olimpico, Rome", "#87D8F7", "#FFFFFF"),
    ("Serie A", "US Lecce", "Stadio Via del Mare, Lecce", "#F9D71C", "#D7141A"),
    ("Serie A", "AC Milan", "San Siro, Milan", "#FB090B", "#000000"),
    ("Serie A", "SSC Napoli", "Stadio Diego Armando Maradona, Naples", "#12A0D7", "#FFFFFF"),
    ("Serie A", "Parma Calcio", "Stadio Ennio Tardini, Parma", "#FFD200", "#1B3D8F"),
    ("Serie A", "Pisa SC", "Arena Garibaldi, Pisa", "#000000", "#0067B1"),
    ("Serie A", "AS Roma", "Stadio Olimpico, Rome", "#8E1F2F", "#F0BC42"),
    ("Serie A", "US Sassuolo", "Mapei Stadium, Reggio Emilia", "#00A752", "#000000"),
    ("Serie A", "Torino FC", "Stadio Olimpico Grande Torino, Turin", "#8A1E03", "#FFFFFF"),
    ("Serie A", "Udinese Calcio", "Bluenergy Stadium, Udine", "#000000", "#FFFFFF"),
    # Bundesliga
    ("Bundesliga", "FC Augsburg", "WWK Arena, Augsburg", "#BA3733", "#46714D"),
    ("Bundesliga", "Bayer Leverkusen", "BayArena, Leverkusen", "#E32221", "#000000"),
    ("Bundesliga", "FC Bayern Munich", "Allianz Arena, Munich", "#DC052D", "#0066B2"),
    ("Bundesliga", "Borussia Dortmund", "Signal Iduna Park, Dortmund", "#FDE100", "#000000"),
    ("Bundesliga", "Eintracht Frankfurt", "Deutsche Bank Park, Frankfurt", "#E1000F", "#000000"),
    ("Bundesliga", "SC Freiburg", "Europa-Park Stadion, Freiburg", "#E2001A", "#000000"),
    ("Bundesliga", "Hamburger SV", "Volksparkstadion, Hamburg", "#0A3F86", "#FFFFFF"),
    ("Bundesliga", "1. FC Heidenheim", "Voith-Arena, Heidenheim", "#E30613", "#003B79"),
    ("Bundesliga", "TSG Hoffenheim", "PreZero Arena, Sinsheim", "#1961B5", "#FFFFFF"),
    ("Bundesliga", "1. FC Köln", "RheinEnergieStadion, Cologne", "#ED1C24", "#FFFFFF"),
    ("Bundesliga", "1. FSV Mainz 05", "Mewa Arena, Mainz", "#ED1C24", "#FFFFFF"),
    ("Bundesliga", "Borussia Mönchengladbach", "Borussia-Park, Mönchengladbach", "#000000", "#00A84F"),
    ("Bundesliga", "RB Leipzig", "Red Bull Arena, Leipzig", "#DD0741", "#001F47"),
    ("Bundesliga", "FC St. Pauli", "Millerntor-Stadion, Hamburg", "#624839", "#FFFFFF"),
    ("Bundesliga", "VfB Stuttgart", "MHPArena, Stuttgart", "#E32219", "#FFFFFF"),
    ("Bundesliga", "Union Berlin", "Stadion An der Alten Försterei, Berlin", "#EB1923", "#FFFFFF"),
    ("Bundesliga", "Werder Bremen", "Weserstadion, Bremen", "#1D9053", "#FFFFFF"),
    ("Bundesliga", "VfL Wolfsburg", "Volkswagen Arena, Wolfsburg", "#65B32E", "#FFFFFF"),
)


def random_choices() -> Dict[str, list]:
    """What the Random buttons pick from: every team, and every distinct stadium
    (Milan's and Rome's clubs share one each)."""
    teams = [club[1] for club in CLUBS]
    stadiums = list(dict.fromkeys(club[2] for club in CLUBS))
    return {"teams": teams, "stadiums": stadiums}


# Words that don't tell clubs apart ("Arsenal FC" and "Arsenal" are the same club).
_FILLER = {"fc", "afc", "cf", "sc", "ac", "as", "ss", "ssc", "us", "acf", "cfc", "rcd", "ud",
           "ca", "tsg", "vfb", "vfl", "fsv", "sv", "calcio", "club", "de", "the", "1", "05", "1907"}
# Everyday names for clubs.
ALIASES = {
    "spurs": "Tottenham Hotspur", "man utd": "Manchester United", "man united": "Manchester United",
    "man city": "Manchester City", "wolves": "Wolverhampton Wanderers", "villa": "Aston Villa",
    "forest": "Nottingham Forest", "west ham": "West Ham United", "barca": "FC Barcelona",
    "atleti": "Atlético Madrid", "bayern": "FC Bayern Munich", "bvb": "Borussia Dortmund",
    "gladbach": "Borussia Mönchengladbach", "inter": "Inter Milan", "juve": "Juventus",
    "hsv": "Hamburger SV", "cologne": "1. FC Köln", "koln": "1. FC Köln",
}


def _key(name: str) -> str:
    plain = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode().lower()
    return " ".join(w for w in re.findall(r"[a-z0-9]+", plain) if w not in _FILLER)


def find_club(name: str) -> Optional[Tuple[str, str, str, str, str]]:
    """The club a visitor means by `name`, or None if it isn't one of these
    clubs or could be more than one ("Madrid", "Manchester")."""
    key = _key(name)
    if not key:
        return None
    alias = {_key(a): team for a, team in ALIASES.items()}.get(key)
    exact = [c for c in CLUBS if _key(c[1]) == key or c[1] == alias]
    if exact:
        return exact[0]
    partial = [c for c in CLUBS if re.search(rf"\b{re.escape(key)}\b", _key(c[1]))]
    return partial[0] if len(partial) == 1 else None
