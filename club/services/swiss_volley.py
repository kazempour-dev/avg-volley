"""Read-only client of the official Swiss Volley API.

The key belongs to the club: Volley Manager > Administration > Club >
Webservice/API. It is sent as the `Authorization` header and never logged.
"""
import json
from dataclasses import dataclass
from datetime import datetime
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import HTTPRedirectHandler, Request, build_opener

from django.utils import timezone

BASE_URL = "https://api.volleyball.ch"
MAX_BYTES = 5_000_000


class LeagueUnavailable(ValueError):
    """The league did not give us usable data; nothing may be changed."""


@dataclass(frozen=True)
class LeagueGame:
    game_id: int
    home: str
    away: str
    starts_at: datetime
    hall: str
    address: str
    map_url: str
    result: str = ""  # "3-1", or empty before the match
    sets: tuple = ()  # ((25, 20), ...); only the API knows them
    home_id: int | None = None
    away_id: int | None = None
    group_id: int | None = None


@dataclass(frozen=True)
class TableRow:
    team_id: int
    name: str
    values: dict  # the number fields of Standing


class _NoRedirect(HTTPRedirectHandler):
    """An unknown key is answered with a redirect to the login page."""

    def redirect_request(self, *args, **kwargs):
        return None


def fetch(path, key):
    request = Request(BASE_URL + path, headers={"Authorization": key, "Accept": "application/json"})
    try:
        with build_opener(_NoRedirect).open(request, timeout=20) as response:
            body = response.read(MAX_BYTES + 1)
    except HTTPError as error:
        if error.code in (301, 302, 303, 401):
            raise LeagueUnavailable("Swiss Volley does not accept the API key.") from error
        raise LeagueUnavailable(f"Swiss Volley answered with HTTP {error.code}.") from error
    if len(body) > MAX_BYTES:
        raise LeagueUnavailable("The answer of Swiss Volley is unexpectedly large.")
    try:
        data = json.loads(body)
    except ValueError as error:
        raise LeagueUnavailable("The answer of Swiss Volley is not JSON.") from error
    if not isinstance(data, list):
        raise LeagueUnavailable("The answer of Swiss Volley has an unknown form.")
    return data


def _sets(raw):
    """[{"home": 25, "away": 20}, ...], empty before the match; some versions number the sets."""
    if isinstance(raw, dict):
        raw = [raw[number] for number in sorted(raw, key=int)]
    pairs = [(int(item["home"] or 0), int(item["away"] or 0)) for item in raw or []]
    return tuple(pair for pair in pairs if pair != (0, 0))


def _game(raw):
    home, away, hall = raw["teams"]["home"], raw["teams"]["away"], raw.get("hall") or {}
    street = " ".join(str(hall.get(name) or "") for name in ("street", "number")).strip()
    town = " ".join(str(hall.get(name) or "") for name in ("zip", "city")).strip()
    summary = raw.get("resultSummary")
    summary = summary if isinstance(summary, dict) else {}
    won = [int(summary.get(name) or 0) for name in ("wonSetsHomeTeam", "wonSetsAwayTeam")]
    plus_code = hall.get("plusCode")
    return LeagueGame(
        game_id=int(raw["gameId"]), home=home["caption"].strip(), away=away["caption"].strip(),
        starts_at=timezone.make_aware(datetime.fromisoformat(raw["playDate"])),
        hall=(hall.get("caption") or "").strip()[:120], address=", ".join(filter(None, (street, town)))[:255],
        map_url=f"https://maps.google.com/?q={quote(plus_code)}" if plus_code else "",
        result=f"{won[0]}-{won[1]}" if 3 in won else "", sets=_sets(raw.get("setResults")) if 3 in won else (),
        home_id=int(home["teamId"]), away_id=int(away["teamId"]),
        group_id=int((raw.get("group") or {}).get("groupId") or 0) or None,
    )


def read_games(data, team_id):
    """Return (games of our team, problems); one bad entry never stops the others."""
    games, problems = [], []
    for raw in data:
        try:
            game = _game(raw)
        except (KeyError, TypeError, ValueError, AttributeError):
            problems.append(f"could not read match {raw.get('gameId', '?') if isinstance(raw, dict) else '?'}")
            continue
        if team_id in (game.home_id, game.away_id):
            games.append(game)
    return games, problems


def read_tables(data):
    """Complete league tables by group number."""
    tables = {}
    for group in data:
        try:
            rows = [TableRow(int(row["teamId"]), row["teamCaption"].strip(), {
                "rank": int(row["rank"]), "played": int(row["games"]), "points": int(row["points"]),
                "wins": int(row["wins"]), "losses": int(row["defeats"]),
                "sets_won": int(row["setsWon"]), "sets_lost": int(row["setsLost"]),
            }) for row in group["ranking"]]
            tables[int(group["groupId"])] = rows
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
    return tables
