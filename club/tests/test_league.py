"""The content pack and the Swiss Volley calendar."""
import re
from copy import deepcopy
from datetime import date
from io import BytesIO
from unittest import mock
from urllib.error import HTTPError

from django.contrib.auth.models import User
from django.core.management import CommandError, call_command
from django.db.models import Count
from django.test import TestCase, override_settings
from django.utils import timezone

from ..models import ClubSettings, LeagueSync, Match, Season, SiteText, Sponsor, Standing, Team, Venue
from ..selectors import season_record
from ..services import create_revision, publish_revision
from ..services.league import import_pack, load_pack, parse_calendar, sync_calendar
from ..services.swiss_volley import LeagueUnavailable, fetch
from .base import PUBLIC, STRAIGHT_SETS

OWN = "Afghan Volley Genève"


def event(game_id=418209, starts="20270114T204500", result="-", hall="Collège de Candolle"):
    """One entry as the league writes it, folded in the middle of a word."""
    return (
        f"BEGIN:VEVENT\r\nUID:game-{game_id}\r\nSUMMARY:SNVB M - {OWN} (2L M)\r\n"
        f"DESCRIPTION:#{game_id} | 14.01.2027 20:45 | SNVB M — Afghan Volley Gen\r\n ève\\n\\nRésultat: {result}\\n\\n"
        f"Ligue: #7247 | 2L M\\n\\nSalle: {hall}\\nAdresse: Av. Mirany\\, 1225 Chêne-Bourg\\n"
        "https://maps.google.com/?q=8FR8&hl=fr\r\nLOCATION:Av. Mirany\\, 1225 Chêne-Bourg\r\n"
        f"DTSTART;TZID=Europe/Zurich:{starts}\r\nBEGIN:VALARM\r\nDESCRIPTION:reminder\r\nEND:VALARM\r\nEND:VEVENT\r\n"
    )


def calendar(*events):
    return "BEGIN:VCALENDAR\r\n" + "".join(events) + "END:VCALENDAR\r\n"


class LeagueTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.pack = load_pack()
        import_pack(cls.pack, replace_texts=True)

    def sync(self, *events):
        games, problems = parse_calendar(calendar(*events))
        self.assertEqual(problems, [])
        return sync_calendar(games, OWN)


class ImportTests(LeagueTestCase):
    def test_everything_arrives_and_agrees_with_the_league_table(self):
        self.assertEqual((Match.objects.count(), Standing.objects.count(), Team.objects.count()), (12, 7, 7))
        ours = Standing.objects.get(team__is_avg=True)
        record = season_record(Season.objects.get(active=True))
        self.assertEqual((record.wins, record.losses), (ours.wins, ours.losses))
        results = [match.result for match in Match.objects.filter(status="finished")]
        self.assertEqual(sum(r.home_sets + r.away_sets for r in results), ours.sets_won + ours.sets_lost)
        first = timezone.localtime(Match.objects.get(game_id=418170).starts_at)
        self.assertEqual(f"{first:%Y-%m-%d %H:%M}", "2026-09-18 20:30")

    def test_second_run_changes_nothing(self):
        def state():
            return (list(Match.objects.values_list("pk", "version")), Team.objects.count(), Venue.objects.count(),
                    Match.objects.aggregate(n=Count("revisions"))["n"], Sponsor.objects.count())
        before = state()
        report = import_pack(self.pack)
        self.assertEqual((report.changes, report.notices, state()), ([], [], before))

    def test_work_done_in_the_panel_is_kept(self):
        SiteText.objects.filter(key="tagline").update(text_fr="Allez AVG")
        Team.objects.filter(name="Lancy 1 M").update(name="Lancy")
        match = Match.objects.get(game_id=418170)
        publish_revision(create_revision(match, STRAIGHT_SETS, None, match.version), match.version + 1)
        report = import_pack(self.pack)
        self.assertEqual(SiteText.objects.get(key="tagline").text_fr, "Allez AVG")
        self.assertEqual(Team.objects.count(), 7)
        self.assertEqual(Match.objects.get(game_id=418170).result.sets, tuple(map(tuple, STRAIGHT_SETS)))
        self.assertEqual(len(report.notices), 2)

    def test_an_impossible_score_imports_nothing(self):
        pack = deepcopy(self.pack)
        pack["club"]["sponsors"].append({"name": "Other", "instagram": "@other"})
        pack["season_2026_2027"]["results"].append(
            pack["season_2026_2027"]["results"][0] | {"game_id": 1, "date": "2026-09-19", "sets": ["25:24", "25:1", "25:1"]})
        with self.assertRaises(Exception):  # noqa: B017 - any failure must roll back
            import_pack(pack)
        self.assertFalse(Sponsor.objects.filter(name="Other").exists())


class SyncTests(LeagueTestCase):
    def test_town_is_completed_and_repeat_is_silent(self):
        venues = Venue.objects.count()
        self.sync(event())
        venue = Match.objects.get(game_id=418209).venue
        self.assertEqual((venue.name, venue.address), ("Collège de Candolle", "Av. Mirany, 1225 Chêne-Bourg"))
        self.assertEqual(Venue.objects.count(), venues)
        self.assertEqual(self.sync(event()).changes, [])

    def test_new_and_moved_matches(self):
        Match.objects.filter(game_id=418209).update(status="postponed")
        self.sync(event(starts="20270121T200000"), event(418300, "20270305T203000"))
        moved = Match.objects.get(game_id=418209)
        self.assertEqual((f"{timezone.localtime(moved.starts_at):%d %H:%M}", moved.status), ("21 20:00", "scheduled"))
        self.assertTrue(Match.objects.get(game_id=418300).published)

    def test_match_entered_by_hand_is_adopted(self):
        Match.objects.filter(game_id=418209).update(game_id=None)
        self.sync(event())
        self.assertEqual(Match.objects.count(), 12)

    def test_results_and_missing_matches_are_reported_not_guessed(self):
        report = self.sync(event(result="1-3"))
        self.assertIn("1-3", report.notices[0])
        self.assertIsNone(Match.objects.get(game_id=418209).result)
        with mock.patch("django.utils.timezone.now", return_value=timezone.make_aware(
                timezone.datetime(2026, 12, 21))):
            self.assertIn("418209", self.sync(event(418300, "20270305T203000")).notices[-1])

    def test_unreadable_entry_does_not_stop_the_others(self):
        games, problems = parse_calendar(calendar("BEGIN:VEVENT\r\nUID:game-1\r\nEND:VEVENT\r\n", event()))
        self.assertEqual((len(games), len(problems)), (1, 1))

    def test_unreachable_calendar_changes_nothing(self):
        for failure in (OSError("down"), ValueError("not a calendar")):
            with mock.patch("club.services.league.fetch_calendar", side_effect=failure):
                with self.assertRaises(CommandError):
                    call_command("sync_svrg")


def api_game(game_id=418209, home=("SNVB M", 500), away=("Afghan VBC", 14137), sets=(), starts="2027-01-14 20:45:00"):
    """One match in the form of api.volleyball.ch (checked against real answers)."""
    won = [sum(pair[side] > pair[1 - side] for pair in sets) for side in (0, 1)]
    return {
        "gameId": game_id, "playDate": starts, "group": {"groupId": 30036},
        "teams": {"home": {"teamId": home[1], "caption": home[0]}, "away": {"teamId": away[1], "caption": away[0]}},
        "hall": {"caption": "Collège de Candolle", "street": "Av. Mirany", "number": "", "zip": "1225",
                 "city": "Chêne-Bourg", "plusCode": "8FR8+22"},
        "setResults": [{"home": home_points, "away": away_points} for home_points, away_points in sets],
        "resultSummary": {"wonSetsHomeTeam": won[0], "wonSetsAwayTeam": won[1]} if sets else [],
    }


def api_row(rank, team_id, name):
    return {"rank": rank, "teamId": team_id, "teamCaption": name, "games": 9, "points": 30 - rank, "wins": 7,
            "defeats": 2, "setsWon": 21, "setsLost": 8}


@override_settings(SWISS_VOLLEY_KEY="secret-key")
class ApiTests(LeagueTestCase):
    LOST = ((25, 20), (25, 20), (25, 20))
    TABLE = [{"groupId": 1, "ranking": [api_row(1, 9, "Elsewhere")]},
             {"groupId": 30036, "ranking": [api_row(1, 14137, "Afghan VBC"), api_row(2, 500, "SNVB (M)")]}]

    def run_api(self, *games, table=None):
        answers = {"/indoor/games?includeCup=1": list(games), "/indoor/ranking": self.TABLE if table is None else table}
        with mock.patch("club.services.league.fetch", side_effect=lambda path, key: answers[path]):
            call_command("sync_svrg", stdout=mock.Mock())
        return LeagueSync.objects.get()

    def result(self):
        return Match.objects.get(game_id=418209).result

    def test_result_and_table_arrive_by_themselves(self):
        teams = Team.objects.count()
        state = self.run_api(api_game(sets=self.LOST), api_game(1, ("X", 1), ("Y", 2)))
        self.assertEqual((state.source, state.error), ("api", ""))
        self.assertEqual(self.result().sets, self.LOST)
        table = list(Standing.objects.values_list("team__is_avg", "rank", "points"))
        self.assertEqual(table, [(True, 1, 29), (False, 2, 28)])
        self.assertEqual(Season.objects.get(active=True).standings_as_of, timezone.localdate())
        # Known teams were recognised although the API spells them differently.
        self.assertEqual((Team.objects.count(), Match.objects.filter(game_id=1).exists()), (teams, False))
        self.assertContains(self.client.get("/", **PUBLIC), "is-ours")

    def test_numbered_sets_are_understood_too(self):
        numbered = {str(n): {"home": str(h), "away": str(a)} for n, (h, a) in enumerate(self.LOST, 1)}
        self.run_api(api_game(sets=self.LOST) | {"setResults": numbered})
        self.assertEqual(self.result().sets, self.LOST)

    def test_repeating_changes_nothing(self):
        self.run_api(api_game(sets=self.LOST))

        def state():
            return list(Match.objects.values_list("pk", "version")), list(Standing.objects.values_list("pk"))
        before = state()
        self.run_api(api_game(sets=self.LOST))
        self.assertEqual(state(), before)

    def test_official_correction_replaces_only_official_results(self):
        self.run_api(api_game(sets=self.LOST))
        corrected = ((25, 21), *self.LOST[1:])
        self.run_api(api_game(sets=corrected))
        self.assertEqual(self.result().sets, corrected)
        match = Match.objects.get(game_id=418209)
        person = User.objects.create_user("person")
        publish_revision(create_revision(match, STRAIGHT_SETS, person, match.version), match.version + 1, person)
        state = self.run_api(api_game(sets=corrected))
        self.assertEqual(self.result().sets, tuple(map(tuple, STRAIGHT_SETS)))
        self.assertIn("different result", " ".join(state.notices))

    def test_unfinished_and_impossible_scores_are_not_published(self):
        self.run_api(api_game(sets=((25, 20), (25, 20))))
        self.assertIsNone(self.result())
        state = self.run_api(api_game(sets=((26, 20), (25, 20), (25, 20))))
        self.assertIsNone(self.result())
        self.assertIn("not usable", " ".join(state.notices))

    def test_swapped_home_advantage(self):
        self.run_api(api_game())
        self.run_api(api_game(home=("Afghan VBC", 14137), away=("SNVB M", 500), sets=self.LOST))
        match = Match.objects.get(game_id=418209)
        self.assertTrue(match.home_team.is_avg and match.avg_won)

    def test_table_of_another_season_is_kept_out(self):
        before = list(Standing.objects.values_list("pk"))
        state = self.run_api(api_game(500001, starts="2027-10-14 20:45:00"))
        self.assertEqual(list(Standing.objects.values_list("pk")), before)
        self.assertIn("new season", " ".join(state.notices))

    def test_calendar_takes_over_while_the_api_fails(self):
        with (mock.patch("club.services.league.fetch", side_effect=LeagueUnavailable("key refused")),
              mock.patch("club.services.league.fetch_calendar", return_value=calendar(event(starts="20270121T200000")))):
            call_command("sync_svrg", stdout=mock.Mock())
        state = LeagueSync.objects.get()
        self.assertEqual((state.source, state.error), ("calendar", "key refused"))
        self.assertEqual(timezone.localtime(Match.objects.get(game_id=418209).starts_at).day, 21)

    def test_client_refuses_anything_but_the_expected_answer(self):
        with mock.patch("club.services.swiss_volley.build_opener") as opener:
            opener.return_value.open.side_effect = HTTPError("u", 302, "login", {}, None)
            with self.assertRaisesMessage(LeagueUnavailable, "does not accept the API key"):
                fetch("/indoor/games", "bad")
            for body in (b"<html>", b'{"errors": []}'):
                opener.return_value.open.side_effect = None
                opener.return_value.open.return_value.__enter__.return_value = BytesIO(body)
                with self.assertRaises(LeagueUnavailable):
                    fetch("/indoor/games", "key")
            self.assertEqual(opener.return_value.open.call_args.args[0].get_header("Authorization"), "key")


class PageTests(LeagueTestCase):
    def test_home_in_every_language(self):
        content = self.pack["content"]
        for code, prefix in {"fr": "", "en": "/en", "de": "/de", "fa": "/fa"}.items():
            response = self.client.get(f"{prefix}/", **PUBLIC)
            body = re.sub("[\u2066\u2069]", "", response.content.decode())
            for key in ("tagline", "season_summary", "join", "sponsor_thanks"):
                self.assertIn(content[code][key].replace("'", "&#x27;"), body)
            self.assertContains(response, 'class="is-ours"', count=1)
            self.assertEqual([m.game_id for m in response.context["results"]], [418207, 418202, 418201])
            self.assertContains(self.client.get(f"{prefix}/club/", **PUBLIC), content[code]["about"].replace("'", "&#x27;"))

    def test_score_inside_persian_text_is_isolated(self):
        """Regression: a 3-2 win was displayed as 2-3."""
        self.assertContains(self.client.get("/fa/", **PUBLIC), "\u2066۳-۲\u2069")

    def test_outdated_summary_disappears(self):
        SiteText.objects.update(updated_on=date(2026, 12, 1))
        self.assertNotIn("season_summary", self.client.get("/", **PUBLIC).context["texts"])

    def test_site_works_without_the_pack(self):
        for model in (SiteText, Standing, Sponsor):
            model.objects.all().delete()
        self.assertContains(self.client.get("/", **PUBLIC), ClubSettings.objects.get().name)
