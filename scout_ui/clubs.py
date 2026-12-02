"""Clubs for the Plan form's "Random" buttons: the 2025-26 Premier League,
La Liga, Serie A and Bundesliga, each with its home stadium.

`stadium` includes the city so the map search geocodes it unambiguously.
Update this list when clubs are promoted or relegated.
"""

from __future__ import annotations

from typing import Dict, Tuple

# (league, team, stadium with city)
CLUBS: Tuple[Tuple[str, str, str], ...] = (
    # Premier League
    ("Premier League", "Arsenal FC", "Emirates Stadium, London"),
    ("Premier League", "Aston Villa", "Villa Park, Birmingham"),
    ("Premier League", "AFC Bournemouth", "Vitality Stadium, Bournemouth"),
    ("Premier League", "Brentford FC", "Gtech Community Stadium, London"),
    ("Premier League", "Brighton & Hove Albion", "Amex Stadium, Brighton"),
    ("Premier League", "Burnley FC", "Turf Moor, Burnley"),
    ("Premier League", "Chelsea FC", "Stamford Bridge, London"),
    ("Premier League", "Crystal Palace", "Selhurst Park, London"),
    ("Premier League", "Everton FC", "Hill Dickinson Stadium, Liverpool"),
    ("Premier League", "Fulham FC", "Craven Cottage, London"),
    ("Premier League", "Leeds United", "Elland Road, Leeds"),
    ("Premier League", "Liverpool FC", "Anfield, Liverpool"),
    ("Premier League", "Manchester City", "Etihad Stadium, Manchester"),
    ("Premier League", "Manchester United", "Old Trafford, Manchester"),
    ("Premier League", "Newcastle United", "St James' Park, Newcastle"),
    ("Premier League", "Nottingham Forest", "City Ground, Nottingham"),
    ("Premier League", "Sunderland AFC", "Stadium of Light, Sunderland"),
    ("Premier League", "Tottenham Hotspur", "Tottenham Hotspur Stadium, London"),
    ("Premier League", "West Ham United", "London Stadium, London"),
    ("Premier League", "Wolverhampton Wanderers", "Molineux Stadium, Wolverhampton"),
    # La Liga
    ("La Liga", "Deportivo Alavés", "Estadio de Mendizorroza, Vitoria-Gasteiz"),
    ("La Liga", "Athletic Club", "San Mamés, Bilbao"),
    ("La Liga", "Atlético Madrid", "Estadio Metropolitano, Madrid"),
    ("La Liga", "FC Barcelona", "Camp Nou, Barcelona"),
    ("La Liga", "Celta Vigo", "Estadio de Balaídos, Vigo"),
    ("La Liga", "Elche CF", "Estadio Manuel Martínez Valero, Elche"),
    ("La Liga", "RCD Espanyol", "RCDE Stadium, Cornellà de Llobregat"),
    ("La Liga", "Getafe CF", "Coliseum, Getafe"),
    ("La Liga", "Girona FC", "Estadi Montilivi, Girona"),
    ("La Liga", "Levante UD", "Estadi Ciutat de València, Valencia"),
    ("La Liga", "RCD Mallorca", "Estadi Mallorca Son Moix, Palma"),
    ("La Liga", "CA Osasuna", "Estadio El Sadar, Pamplona"),
    ("La Liga", "Rayo Vallecano", "Estadio de Vallecas, Madrid"),
    ("La Liga", "Real Betis", "Estadio Benito Villamarín, Seville"),
    ("La Liga", "Real Madrid", "Santiago Bernabéu Stadium, Madrid"),
    ("La Liga", "Real Oviedo", "Estadio Carlos Tartiere, Oviedo"),
    ("La Liga", "Real Sociedad", "Reale Arena, San Sebastián"),
    ("La Liga", "Sevilla FC", "Estadio Ramón Sánchez-Pizjuán, Seville"),
    ("La Liga", "Valencia CF", "Estadio de Mestalla, Valencia"),
    ("La Liga", "Villarreal CF", "Estadio de la Cerámica, Villarreal"),
    # Serie A
    ("Serie A", "Atalanta", "Gewiss Stadium, Bergamo"),
    ("Serie A", "Bologna FC", "Stadio Renato Dall'Ara, Bologna"),
    ("Serie A", "Cagliari Calcio", "Unipol Domus, Cagliari"),
    ("Serie A", "Como 1907", "Stadio Giuseppe Sinigaglia, Como"),
    ("Serie A", "US Cremonese", "Stadio Giovanni Zini, Cremona"),
    ("Serie A", "ACF Fiorentina", "Stadio Artemio Franchi, Florence"),
    ("Serie A", "Genoa CFC", "Stadio Luigi Ferraris, Genoa"),
    ("Serie A", "Hellas Verona", "Stadio Marcantonio Bentegodi, Verona"),
    ("Serie A", "Inter Milan", "San Siro, Milan"),
    ("Serie A", "Juventus", "Allianz Stadium, Turin"),
    ("Serie A", "SS Lazio", "Stadio Olimpico, Rome"),
    ("Serie A", "US Lecce", "Stadio Via del Mare, Lecce"),
    ("Serie A", "AC Milan", "San Siro, Milan"),
    ("Serie A", "SSC Napoli", "Stadio Diego Armando Maradona, Naples"),
    ("Serie A", "Parma Calcio", "Stadio Ennio Tardini, Parma"),
    ("Serie A", "Pisa SC", "Arena Garibaldi, Pisa"),
    ("Serie A", "AS Roma", "Stadio Olimpico, Rome"),
    ("Serie A", "US Sassuolo", "Mapei Stadium, Reggio Emilia"),
    ("Serie A", "Torino FC", "Stadio Olimpico Grande Torino, Turin"),
    ("Serie A", "Udinese Calcio", "Bluenergy Stadium, Udine"),
    # Bundesliga
    ("Bundesliga", "FC Augsburg", "WWK Arena, Augsburg"),
    ("Bundesliga", "Bayer Leverkusen", "BayArena, Leverkusen"),
    ("Bundesliga", "FC Bayern Munich", "Allianz Arena, Munich"),
    ("Bundesliga", "Borussia Dortmund", "Signal Iduna Park, Dortmund"),
    ("Bundesliga", "Eintracht Frankfurt", "Deutsche Bank Park, Frankfurt"),
    ("Bundesliga", "SC Freiburg", "Europa-Park Stadion, Freiburg"),
    ("Bundesliga", "Hamburger SV", "Volksparkstadion, Hamburg"),
    ("Bundesliga", "1. FC Heidenheim", "Voith-Arena, Heidenheim"),
    ("Bundesliga", "TSG Hoffenheim", "PreZero Arena, Sinsheim"),
    ("Bundesliga", "1. FC Köln", "RheinEnergieStadion, Cologne"),
    ("Bundesliga", "1. FSV Mainz 05", "Mewa Arena, Mainz"),
    ("Bundesliga", "Borussia Mönchengladbach", "Borussia-Park, Mönchengladbach"),
    ("Bundesliga", "RB Leipzig", "Red Bull Arena, Leipzig"),
    ("Bundesliga", "FC St. Pauli", "Millerntor-Stadion, Hamburg"),
    ("Bundesliga", "VfB Stuttgart", "MHPArena, Stuttgart"),
    ("Bundesliga", "Union Berlin", "Stadion An der Alten Försterei, Berlin"),
    ("Bundesliga", "Werder Bremen", "Weserstadion, Bremen"),
    ("Bundesliga", "VfL Wolfsburg", "Volkswagen Arena, Wolfsburg"),
)


def random_choices() -> Dict[str, list]:
    """What the Random buttons pick from: every team, and every distinct stadium
    (Milan's and Rome's clubs share one each)."""
    teams = [team for _, team, _ in CLUBS]
    stadiums = list(dict.fromkeys(stadium for _, _, stadium in CLUBS))
    return {"teams": teams, "stadiums": stadiums}
