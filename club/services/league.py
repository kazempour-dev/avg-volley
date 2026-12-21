"""Bring league data into the site: the content pack and Swiss Volley.

With an API key the league delivers dates, halls, results and the table. Without
one, or while the API is down, its public calendar still delivers dates and
halls. Matches are recognised by `game_id`, so every run can be repeated. A
result entered by a person is never overwritten.
"""
import json
import logging
import re
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from urllib.request import Request, urlopen

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from ..models import ClubSettings, LeagueSync, Match, Season, SiteText, Sponsor, Standing, Team, Venue
from .fixtures import create_fixture, update_fixture
from .results import create_revision, publish_revision
from .swiss_volley import LeagueGame, LeagueUnavailable, fetch, read_games, read_tables

PACK_PATH = settings.BASE_DIR / "data" / "avg-content.json"
LANGUAGES = ("fr", "en", "de", "fa")
MAX_FEED_BYTES = 2_000_000
logger = logging.getLogger(__name__)


@dataclass
class Report:
    """What an import did, and what needs a person."""

    changes: list = field(default_factory=list)
    notices: list = field(default_factory=list)
    source: str = ""


def load_pack(path=PACK_PATH):
    with open(path, encoding="utf-8") as file:
        return json.load(file)


# --- Shared lookups ---------------------------------------------------------
def _team(league_name, own_name, league_id=None):
    """By league number, then by name; created when the league names a new one."""
    team = league_id and Team.objects.filter(league_id=league_id).first()
    if team:
        return team
    team = Team.objects.filter(Q(league_name=league_name) | Q(name=league_name)).first()
    is_own = league_name == own_name
    if team is None and is_own:
        team = Team.objects.filter(is_avg=True).first()
    if team is None:
        return Team.objects.create(name=league_name, league_name=league_name, league_id=league_id, is_avg=is_own)
    if not team.league_name or (league_id and not team.league_id):
        team.league_name = team.league_name or league_name
        team.league_id = team.league_id or league_id
        team.save(update_fields=["league_name", "league_id"])
    return team


def _learn_league_ids(match, game):
    """Known matches tell us each team's number, even if its name is spelt differently."""
    for team, league_id in ((match.home_team, game.home_id), (match.away_team, game.away_id)):
        if league_id and not team.league_id and not Team.objects.filter(league_id=league_id).exists():
            team.league_id = league_id
            team.save(update_fields=["league_id"])


def _find_match(game_id, home, away, starts_at):
    """By league number, else a match entered by hand for the same teams and day."""
    match = Match.objects.filter(game_id=game_id).first()
    if match is None:
        match = Match.objects.filter(
            game_id=None, home_team=home, away_team=away, starts_at__date=timezone.localdate(starts_at)
        ).first()
        if match:
            match.game_id = game_id
            match.save(update_fields=["game_id"])
    return match


def _create_match(game_id, home, away, venue, starts_at):
    return create_fixture(Match(
        game_id=game_id, home_team=home, away_team=away, venue=venue, starts_at=starts_at, published=True
    ), None)


# --- Content pack -----------------------------------------------------------
@transaction.atomic
def import_pack(pack, replace_texts=False):
    report = Report()
    own_name = pack["club"]["name_league"]
    _import_texts(pack, replace_texts, report)
    _import_links(pack, report)
    _import_season(pack["season_2026_2027"], own_name, report)
    _import_matches(pack, own_name, report)
    return report


def fill_fields(instance, values, replace, report):
    """Set empty fields; replace texts somebody already wrote only on request."""
    changed = []
    for name, value in values.items():
        current = getattr(instance, name)
        if current == value:
            continue
        if current and not replace:
            report.notices.append(f"kept existing {name} of “{instance}” (use --replace-texts to replace it)")
            continue
        setattr(instance, name, value)
        changed.append(name)
    if changed or instance._state.adding:
        instance.save()
        report.changes.append(f"{instance}: {', '.join(changed)}")


def _import_texts(pack, replace, report):
    content = pack["content"]
    club, _created = ClubSettings.objects.get_or_create(pk=1)
    fill_fields(club, {f"intro_{code}": content[code]["about"] for code in LANGUAGES}, replace, report)
    for key in SiteText.Key.values:
        item = SiteText.objects.filter(key=key).first() or SiteText(key=key)
        before = len(report.changes)
        fill_fields(item, {f"text_{code}": content[code][key] for code in LANGUAGES}, replace, report)
        if len(report.changes) > before:
            # The pack's texts describe the season as it was on that day.
            SiteText.objects.filter(pk=item.pk).update(updated_on=pack["season_2026_2027"]["standings_as_of"])


def _import_links(pack, report):
    sources = pack["_meta"]["sources"]
    club = ClubSettings.objects.get(pk=1)
    fill_fields(club, {"facebook_url": sources["facebook"], "swiss_volley_url": sources["game_center_team"]}, False, report)
    for item in pack["club"]["sponsors"]:
        handle = item["instagram"].lstrip("@")
        _sponsor, created = Sponsor.objects.get_or_create(
            name=item["name"], defaults={"website": f"https://www.instagram.com/{handle}/", "is_public": True}
        )
        if created:
            report.changes.append(f"partner {item['name']}")


def _import_season(data, own_name, report):
    starts, ends = (date.fromisoformat(data[name]) for name in ("season_start", "season_end"))
    season, created = Season.objects.get_or_create(
        name=f"{starts.year}/{ends:%y}", defaults={"starts_on": starts, "ends_on": ends, "active": True}
    )
    if created:
        report.changes.append(f"season {season}")
    season.league = season.league or data["league"]
    as_of = date.fromisoformat(data["standings_as_of"])
    if season.standings_as_of and season.standings_as_of > as_of:
        report.notices.append(f"kept the newer league table of {season.standings_as_of}")
        season.save()
        return
    season.standings_as_of = as_of
    season.save()
    for values in data["standings"]:
        row = dict(zip(data["standings_columns"], values, strict=True))
        sets_won, sets_lost = map(int, row["sets"].split(":"))
        Standing.objects.update_or_create(season=season, team=_team(row["team"], own_name), defaults={
            "rank": row["rank"], "played": row["played"], "wins": row["wins"], "losses": row["losses"],
            "sets_won": sets_won, "sets_lost": sets_lost, "points": row["points"],
        })


def _pack_venue(game, pack):
    """Our own hall in full; for away games the pack only names the town."""
    if game["home"] == pack["club"]["name_league"]:
        hall = pack["club"]["home_hall"]
        name, address, link = hall["name"], f"{hall['street']}, {hall['zip_city']}", hall["maps"]
    elif game["home"] in pack.get("venues_away", {}):
        name, address = pack["venues_away"][game["home"]].split(", ", 1)
        link = ""
    else:
        name = address = game["venue"]
        link = ""
    return Venue.objects.get_or_create(name=name, defaults={"address": address, "directions_url": link})[0]


def _import_matches(pack, own_name, report):
    season = pack["season_2026_2027"]
    for game in season["results"] + season["upcoming"]:
        home, away = _team(game["home"], own_name), _team(game["away"], own_name)
        starts_at = timezone.make_aware(datetime.fromisoformat(f"{game['date']}T{game['time']}"))
        match = _find_match(game["game_id"], home, away, starts_at)
        if match is None:
            match = _create_match(game["game_id"], home, away, _pack_venue(game, pack), starts_at)
            report.changes.append(f"match {game['game_id']} {match}")
        if "sets" not in game:
            continue
        scores = [[int(points) for points in pair.split(":")] for pair in game["sets"]]
        if match.result is None:
            revision = create_revision(match, scores, None, match.version)
            publish_revision(revision, match.version + 1)
            report.changes.append(f"result {game['game_id']} {game['score']}")
        elif [list(pair) for pair in match.result.sets] != scores:
            report.notices.append(f"match {game['game_id']} has a different result on the site; left unchanged")


# --- Swiss Volley calendar --------------------------------------------------
def fetch_calendar(url):
    if not url.startswith("https://"):
        raise ValueError("The calendar address must start with https://")
    request = Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; calendar-sync)"})
    with urlopen(request, timeout=20) as response:  # noqa: S310 - https only, checked above
        body = response.read(MAX_FEED_BYTES + 1)
    if len(body) > MAX_FEED_BYTES:
        raise ValueError("The calendar is unexpectedly large.")
    return body.decode("utf-8")


def _unescape(value):
    return re.sub(r"\\(.)", lambda found: "\n" if found[1] in "nN" else found[1], value)


def _start(value):
    if value.endswith("Z"):
        return datetime.strptime(value, "%Y%m%dT%H%M%S%z")
    return timezone.make_aware(datetime.strptime(value, "%Y%m%dT%H%M%S"))


def parse_calendar(text):
    """Return (games, problems); an event we cannot read never stops the others."""
    if "BEGIN:VCALENDAR" not in text:
        raise ValueError("The answer is not a calendar.")
    unfolded = re.sub(r"\r?\n[ \t]", "", text)
    games, problems = [], []
    for event in re.findall(r"BEGIN:VEVENT\r?\n(.*?)END:VEVENT", unfolded, re.S):
        event = event.split("BEGIN:VALARM")[0]
        fields = {
            name.partition(";")[0]: value
            for name, _colon, value in (line.partition(":") for line in event.splitlines())
        }
        try:
            lines = _unescape(fields["DESCRIPTION"]).split("\n")
            home, away = lines[0].split("|", 2)[2].split(" — ")
            details = dict(line.split(": ", 1) for line in lines[1:] if ": " in line)
            result = details.get("Résultat", "")
            games.append(LeagueGame(
                game_id=int(fields["UID"].removeprefix("game-")), home=home.strip(), away=away.strip(),
                starts_at=_start(fields["DTSTART"]), hall=details["Salle"].strip()[:120],
                address=_unescape(fields["LOCATION"]).strip()[:255],
                map_url=next((line for line in lines if line.startswith("https://")), "")[:200],
                result=result if re.fullmatch(r"\d-\d", result) else "",
            ))
        except (KeyError, IndexError, ValueError):
            problems.append(f"could not read calendar entry {fields.get('UID', '?')}")
    return games, problems


def _league_venue(game, current=None):
    """The real hall, completing a venue of which only the town was known."""
    venue = Venue.objects.filter(name=game.hall).first()
    if venue is None:
        venue = current or Venue()
        venue.name, venue.address, venue.directions_url = game.hall, game.address, game.map_url
        venue.save()
    return venue


def apply_calendar(text, pack):
    games, problems = parse_calendar(text)
    if not games:
        raise ValueError("The calendar holds no readable match.")
    report = sync_calendar(games, pack["club"]["name_league"])
    report.notices = problems + report.notices
    return report


# --- Synchronisation --------------------------------------------------------
def _match_for(game, own_name, report):
    match = Match.objects.select_related("home_team", "away_team").filter(game_id=game.game_id).first()
    if match:
        _learn_league_ids(match, game)
        return match
    home, away = _team(game.home, own_name, game.home_id), _team(game.away, own_name, game.away_id)
    match = _find_match(game.game_id, home, away, game.starts_at)
    if match is None:
        match = _create_match(game.game_id, home, away, _league_venue(game), game.starts_at)
        report.changes.append(f"new match {game.game_id} {match}")
    return match


def _follow_home_advantage(match, game, report):
    """Clubs sometimes swap who plays at home; scores would then be reversed."""
    if match.published_revision_id or not game.home_id or match.home_team.league_id != game.away_id:
        return match
    swapped = {"home_team": match.away_team, "away_team": match.home_team}
    report.changes.append(f"match {game.game_id} swapped home and away")
    return update_fixture(match.pk, swapped, None, match.version)


def _sync_result(match, game, report):
    """Publish the official result; one entered by a person is left alone."""
    current = match.result
    if not game.sets:
        if game.result and current is None:
            report.notices.append(f"match {game.game_id} {match} ended {game.result}: enter its set points in the panel")
        return
    if current is not None and current.sets == game.sets:
        return
    revision = match.published_revision
    if current is not None and (revision is None or revision.created_by_id):
        report.notices.append(f"match {game.game_id} {match}: Swiss Volley has a different result; left unchanged")
        return
    try:
        revision = create_revision(match, [list(pair) for pair in game.sets], None, match.version)
        publish_revision(revision, match.version + 1)
    except ValidationError as error:
        report.notices.append(f"match {game.game_id} {match}: result not usable ({' '.join(error.messages)})")
    else:
        report.changes.append(f"result {game.game_id} {match} {game.result}")


@transaction.atomic
def sync_calendar(games, own_name):
    """Add new matches; follow date, hall and result. The league decides."""
    report = Report()
    for game in games:
        match = _follow_home_advantage(_match_for(game, own_name, report), game, report)
        town_only = match.venue.name == match.venue.address
        finished = match.status == Match.Status.FINISHED
        if game.hall and (town_only or (not finished and match.venue.name != game.hall)):
            venue = _league_venue(game, match.venue if town_only else None)
            if venue.pk != match.venue_id:
                match = update_fixture(match.pk, {"venue": venue}, None, match.version)
            report.changes.append(f"match {game.game_id} is played at {venue}")
        if not finished and match.starts_at != game.starts_at:
            data = {"starts_at": game.starts_at}
            if match.status == Match.Status.POSTPONED:
                data["status"] = Match.Status.SCHEDULED
            match = update_fixture(match.pk, data, None, match.version)
            report.changes.append(f"match {game.game_id} moved to {timezone.localtime(game.starts_at):%Y-%m-%d %H:%M}")
        _sync_result(match, game, report)
    missing = Match.objects.filter(
        game_id__isnull=False, status=Match.Status.SCHEDULED, starts_at__gt=timezone.now()
    ).exclude(game_id__in=[game.game_id for game in games])
    report.notices += [f"match {match.game_id} {match} left the league calendar: please check" for match in missing]
    return report


@transaction.atomic
def sync_table(tables, games, own_id, own_name, report):
    """Replace the table of the current season by the league's."""
    season = Season.objects.filter(active=True).first()
    dated = [game for game in games if season
             and season.starts_on <= timezone.localdate(game.starts_at) <= season.ends_on]
    if not dated:
        report.notices.append("no match lies in the current season: create the new season in the panel")
        return
    now = timezone.now()
    # The group we play in now: that of the latest match, else of the next one.
    played = sorted((game for game in dated if game.starts_at <= now), key=lambda game: game.starts_at, reverse=True)
    ahead = sorted((game for game in dated if game.starts_at > now), key=lambda game: game.starts_at)
    groups = [tables.get(game.group_id, []) for game in played + ahead]
    rows = next((rows for rows in groups if own_id in {row.team_id for row in rows}), None)
    if rows is None:
        report.notices.append("Swiss Volley has no league table for our group yet")
        return
    fresh = {_team(own_name if row.team_id == own_id else row.name, own_name, row.team_id).pk: row.values for row in rows}
    fields = list(rows[0].values)
    current = {row.pop("team_id"): row for row in season.standings.values("team_id", *fields)}
    if fresh != current:
        season.standings.all().delete()
        Standing.objects.bulk_create([Standing(season=season, team_id=pk, **values) for pk, values in fresh.items()])
        report.changes.append("league table")
    season.standings_as_of = timezone.localdate()
    season.save(update_fields=["standings_as_of"])


def _sync_api(key, pack):
    club = pack["club"]
    own_id, own_name = club["swiss_volley_team_id"], club["name_league"]
    games, problems = read_games(fetch("/indoor/games?includeCup=1", key), own_id)
    if not games:
        raise LeagueUnavailable("Swiss Volley lists no match of our team for this key.")
    tables = read_tables(fetch("/indoor/ranking", key))
    games = [replace(game, home=own_name) if game.home_id == own_id else replace(game, away=own_name) for game in games]
    with transaction.atomic():
        report = sync_calendar(games, own_name)
        sync_table(tables, games, own_id, own_name, report)
    report.notices = problems + report.notices
    report.source = LeagueSync.Source.API
    return report


def _sync_public_calendar(pack):
    report = apply_calendar(fetch_calendar(pack["_meta"]["sources"]["ics_calendar"]), pack)
    report.source = LeagueSync.Source.CALENDAR
    return report


def _sync(pack):
    if not settings.SWISS_VOLLEY_KEY:
        return _sync_public_calendar(pack), ""
    try:
        return _sync_api(settings.SWISS_VOLLEY_KEY, pack), ""
    except (OSError, ValueError) as error:
        logger.warning("Swiss Volley API not usable, using the calendar: %s", error)
        report = _sync_public_calendar(pack)
        report.notices.insert(0, f"API: {error}")
        return report, str(error)


def sync_from_league():
    """Fetch and apply league data. Raises OSError or ValueError, changing nothing."""
    state = LeagueSync.objects.get_or_create(pk=1)[0]
    state.checked_at = timezone.now()
    try:
        report, state.error = _sync(load_pack())
    except (OSError, ValueError) as error:
        state.error = str(error)[:255]
        state.save()
        raise
    state.error, state.source, state.notices = state.error[:255], report.source, report.notices
    state.succeeded_at = state.checked_at
    state.save()
    return report
