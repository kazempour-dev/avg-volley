"""The content pack and the Swiss Volley calendar."""
import re
from copy import deepcopy
from datetime import date
from unittest import mock

from django.core.management import CommandError, call_command
from django.db.models import Count
from django.test import TestCase
from django.utils import timezone

from ..models import ClubSettings, Match, Season, SiteText, Sponsor, Standing, Team, Venue
from ..selectors import season_record
from ..services import create_revision, publish_revision
from ..services.league import import_pack, load_pack, parse_calendar, sync_calendar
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
        Season.objects.update(standings_as_of=date(2026, 12, 1))
        self.assertNotIn("season_summary", self.client.get("/", **PUBLIC).context["texts"])

    def test_site_works_without_the_pack(self):
        for model in (SiteText, Standing, Sponsor):
            model.objects.all().delete()
        self.assertContains(self.client.get("/", **PUBLIC), ClubSettings.objects.get().name)
