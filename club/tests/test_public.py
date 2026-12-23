from datetime import date, time, timedelta
from html.parser import HTMLParser
from unittest import mock

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from ..models import (
    ClubSettings,
    ClubStory,
    ContactRequest,
    MediaAsset,
    Membership,
    Player,
    Season,
    Sponsor,
    TrainingSession,
)
from .base import PUBLIC, STRAIGHT_SETS, ClubTestCase, image_upload

PAGES = ("/", "/matches/", "/players/", "/training/", "/news/", "/club/", "/contact/",
         "/standings/", "/gallery/", "/partners/", "/join/")


class ScoreboardParser(HTMLParser):
    """Collect the text of each body row of the first scoreboard."""

    def __init__(self):
        super().__init__()
        self.rows, self.inside = [], False

    def handle_starttag(self, tag, attrs):
        self.inside = True if tag == "tbody" else self.inside
        if tag == "tr" and self.inside:
            self.rows.append([])

    def handle_endtag(self, tag):
        self.inside = False if tag == "table" else self.inside

    def handle_data(self, data):
        if self.inside and self.rows and data.strip():
            self.rows[-1].append(data.strip())


class PageTests(ClubTestCase):
    def test_every_page_works_empty_and_filled_in_every_language(self):
        for filled in (False, True):
            if filled:
                self.publish(self.make_match("played", -3), STRAIGHT_SETS)
                season = Season.objects.create(
                    name="S", active=True, starts_on=date(2020, 1, 1), ends_on=date(2099, 1, 1))
                player = Player.objects.create(name="Ali", bio="Libero", show_as="full")
                Membership.objects.create(player=player, team=self.avg, season=season, number=4, position="Libero")
                TrainingSession.objects.create(
                    title="Open", weekday=1, starts=time(19), ends=time(21), venue=self.venue)
                ClubStory.objects.create(title="News", body="Text", published=True)
            for prefix in ("", "/en", "/de", "/fa"):
                for page in PAGES:
                    with self.subTest(page=prefix + page, filled=filled):
                        response = self.client.get(prefix + page, **PUBLIC)
                        self.assertEqual(response.status_code, 200)
                        self.assertNotContains(response, "/admin/")

    def test_scores_sit_beside_their_own_team_in_persian(self):
        """Regression: "3–0" was displayed as "0–3" in right-to-left pages."""
        self.publish(self.match, STRAIGHT_SETS)
        parser = ScoreboardParser()
        parser.feed(self.client.get("/fa/matches/avg-leman/", **PUBLIC).content.decode())
        self.assertEqual(parser.rows[:2], [
            ["AVG Genève", "25", "25", "25", "3"], ["Léman Volley", "17", "20", "18", "0"],
        ])

    def test_unpublished_match_and_story_are_hidden(self):
        self.make_match("secret", 3, published=False)
        story = ClubStory.objects.create(title="Draft", body="x")
        match = "/matches/secret/"
        for url in (match, f"{match}calendar/", f"{match}poster/invitation/", story.get_absolute_url()):
            self.assertEqual(self.client.get(url, **PUBLIC).status_code, 404, url)

    def test_next_match_skips_cancelled_and_postponed(self):
        for status in ("cancelled", "postponed"):
            self.make_match(status, 1, status=status)
        self.assertEqual(self.client.get("/", **PUBLIC).context["next_match"], self.match)

    def test_match_being_played_stays_on_the_home_page(self):
        self.match.starts_at = timezone.now() - timedelta(minutes=30)
        self.match.save()
        self.assertContains(self.client.get("/en/", **PUBLIC), "Being played now")

    def test_match_list_query_count_does_not_grow(self):
        def count_queries():
            with CaptureQueriesContext(connection) as captured:
                self.client.get("/matches/", **PUBLIC)
            return len(captured)

        for index in range(3):
            self.publish(self.make_match(f"m{index}", -index - 1), STRAIGHT_SETS)
        few = count_queries()
        for index in range(3, 12):
            self.publish(self.make_match(f"m{index}", -index - 1), STRAIGHT_SETS)
        self.assertEqual(count_queries(), few)

    def test_sponsors_show_without_any_story(self):
        Sponsor.objects.create(name="Boulangerie", is_public=True)
        self.assertContains(self.client.get("/", **PUBLIC), "Boulangerie")

    def test_introduction_follows_the_language(self):
        ClubSettings.objects.update_or_create(pk=1, defaults={"intro_en": "Hello Geneva", "intro_fa": "سلام ژنو"})
        self.assertContains(self.client.get("/en/", **PUBLIC), "Hello Geneva")
        self.assertContains(self.client.get("/fa/", **PUBLIC), "سلام ژنو")

    def test_footer_credits_the_developer_in_the_reader_language(self):
        languages = (("", "Site conçu"), ("en/", "Website designed"), ("de/", "Website gestaltet"), ("fa/", "طراحی و ساخت"))
        for prefix, words in languages:
            page = self.client.get(f"/{prefix}", **PUBLIC)
            self.assertContains(page, words)
            self.assertContains(page, f'href="https://kazempour.dev/{prefix}contact/"')

    def test_roster_shows_only_the_current_season(self):
        player = Player.objects.create(name="Seasonal", show_as="first")
        old = Season.objects.create(name="old", starts_on=date(2025, 8, 1), ends_on=date(2026, 6, 30), active=True)
        new = Season.objects.create(name="new", starts_on=date(2026, 8, 1), ends_on=date(2027, 6, 30), active=True)
        for season, number in ((old, 4), (new, 12)):
            Membership.objects.create(player=player, team=self.avg, season=season, number=number, position="Libero")
        old.refresh_from_db()
        self.assertFalse(old.active)
        self.assertEqual([m.number for m in self.client.get("/players/", **PUBLIC).context["memberships"]], [12])


class MediaTests(ClubTestCase):
    def asset(self, **extra):
        return MediaAsset.objects.create(**{
            "title": "t", "alt_text": "a", "is_public": True, "file": image_upload(), **extra})

    def test_media_appears_only_on_its_own_match(self):
        self.asset(title="general")
        mine = self.asset(match=self.match)
        other = self.make_match("other", 4)
        self.assertEqual(list(self.client.get("/matches/avg-leman/", **PUBLIC).context["assets"]), [mine])
        self.assertFalse(self.client.get(other.get_absolute_url(), **PUBLIC).context["assets"])
        self.assertEqual([a.title for a in self.client.get("/club/", **PUBLIC).context["gallery"]], ["general"])

    def test_active_content_is_downloaded_never_rendered(self):
        for name in ("page.html", "drawing.svg", "note.txt"):
            asset = self.asset(file=SimpleUploadedFile(name, b"<script>alert(1)</script>"))
            response = self.client.get(f"/media/assets/{asset.pk}/", **PUBLIC)
            self.assertEqual(response["Content-Type"], "application/octet-stream")
            self.assertIn("attachment", response["Content-Disposition"])
            b"".join(response.streaming_content)  # close() would also drop the PostgreSQL connection

    def test_video_uses_a_video_element(self):
        self.asset(match=self.match, file=SimpleUploadedFile("clip.mp4", b"\0\0\0\x18ftypmp42"))
        self.assertContains(self.client.get("/matches/avg-leman/", **PUBLIC), "<video")


class ContactTests(ClubTestCase):
    data = {"kind": "trial", "name": "Sara", "email": "sara@example.com", "message": "Tuesday?", "consent": "on"}

    def setUp(self):
        super().setUp()
        ClubSettings.objects.update_or_create(pk=1, defaults={"contact_email": "club@example.com"})

    def test_request_is_saved_and_emailed(self):
        response = self.client.post("/contact/", self.data, **PUBLIC)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(ContactRequest.objects.get().kind, "trial")
        self.assertEqual(mail.outbox[0].to, ["club@example.com"])
        self.assertEqual(mail.outbox[0].reply_to, ["sara@example.com"])

    def test_mail_outage_does_not_lose_the_request(self):
        with mock.patch("club.services.notifications.EmailMessage.send", side_effect=OSError), self.assertLogs("club"):
            self.assertEqual(self.client.post("/contact/", self.data, **PUBLIC).status_code, 302)
        self.assertEqual(ContactRequest.objects.count(), 1)

    def test_bots_are_ignored_silently(self):
        self.client.post("/contact/", self.data | {"website": "http://spam"}, **PUBLIC)
        self.assertFalse(ContactRequest.objects.exists())

    def test_flooding_is_limited_per_address(self):
        statuses = [self.client.post("/contact/", self.data, **PUBLIC).status_code for _ in range(6)]
        self.assertEqual(statuses, [302] * 5 + [429])
        other = self.client.post("/contact/", self.data, headers={"X-Real-IP": "10.0.0.9"}, **PUBLIC)
        self.assertEqual(other.status_code, 302)

    def test_trial_link_preselects_the_topic(self):
        self.assertContains(self.client.get("/contact/?kind=trial", **PUBLIC), '<option value="trial" selected>')


class TrainingTests(ClubTestCase):
    def test_hours_are_isolated_from_text_direction(self):
        """Regression: Persian pages displayed 19:00–21:00 as 21:00–19:00."""
        TrainingSession.objects.create(title="Open", weekday=1, starts=time(19), ends=time(21), venue=self.venue)
        for page in ("/fa/", "/fa/training/"):
            self.assertContains(self.client.get(page, **PUBLIC), '<bdi dir="ltr">19:00–21:00</bdi>')

    def test_next_occurrence(self):
        session = TrainingSession(weekday=1, starts=time(19), ends=time(21))  # Tuesdays
        zone = timezone.get_current_timezone()
        for now, expected in (
            ("2027-03-01T12:00", "2027-03-02"),  # Monday
            ("2027-03-02T20:00", "2027-03-02"),  # during the session
            ("2027-03-02T21:00", "2027-03-09"),  # just finished
        ):
            moment = timezone.datetime.fromisoformat(now).replace(tzinfo=zone)
            result = session.next_occurrence(moment)
            self.assertEqual((result.date().isoformat(), result.hour), (expected, 19))
