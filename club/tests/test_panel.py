from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from ..models import (
    AuditLog,
    ClubSettings,
    ClubStory,
    ContactRequest,
    Match,
    MediaAsset,
    Player,
    Sponsor,
    Team,
    TrainingSession,
    Venue,
)
from ..panel import RESOURCES
from ..services import create_revision
from .base import PANEL, PUBLIC, STRAIGHT_SETS, ClubTestCase, image_upload


class MatchManagementTests(ClubTestCase):
    def setUp(self):
        super().setUp()
        self.sign_in("Sports manager")

    def form(self, **extra):
        return {"home_team": self.avg.pk, "away_team": self.other.pk, "venue": self.venue.pk,
                "starts_at": "2027-07-01T19:00", **extra}

    def test_upcoming_match_can_be_published_directly(self):
        """Regression: a new match stayed hidden until it had a result."""
        self.client.post("/dashboard/matches/new/", self.form(published="on"), **PANEL)
        match = Match.objects.exclude(pk=self.match.pk).get()
        self.assertEqual(match.slug, "avg-geneve-leman-volley-2027-07-01")
        self.assertEqual(match.starts_at.isoformat(), "2027-07-01T17:00:00+00:00")
        self.assertEqual(self.client.get(match.get_absolute_url(), **PUBLIC).status_code, 200)

    def test_two_matches_on_one_day_get_different_addresses(self):
        for _ in range(2):
            self.client.post("/dashboard/matches/new/", self.form(), **PANEL)
        self.assertEqual(Match.objects.count(), 3)

    def test_same_team_twice_is_refused(self):
        response = self.client.post("/dashboard/matches/new/", self.form(away_team=self.avg.pk), **PANEL)
        self.assertIn("away_team", response.context["form"].errors)

    def test_postpone_and_stale_edit(self):
        url = f"/dashboard/matches/{self.match.pk}/edit/"
        self.assertContains(self.client.get(url, **PANEL), 'type="datetime-local"')
        data = self.form(status="postponed", published="on", version=1)
        self.assertEqual(self.client.post(url, data, **PANEL).status_code, 302)
        self.match.refresh_from_db()
        self.assertEqual((self.match.status, self.match.version), ("postponed", 2))
        self.assertTrue(self.client.post(url, data, **PANEL).context["form"].non_field_errors())

    def test_status_finished_requires_a_result(self):
        url = f"/dashboard/matches/{self.match.pk}/edit/"
        response = self.client.post(url, self.form(status="finished", version=1), **PANEL)
        self.assertIn("status", response.context["form"].errors)

    def test_score_preview_publish(self):
        data = {"version": self.match.version}
        for number, (home, away) in enumerate(STRAIGHT_SETS, 1):
            data |= {f"home_{number}": home, f"away_{number}": away}
        preview = self.client.post(f"/dashboard/matches/{self.match.pk}/score/", data, **PANEL).url
        self.assertFalse(self.client.get("/", **PUBLIC).context["results"])
        self.client.post(preview, {"version": 2}, **PANEL)
        self.assertContains(self.client.get(preview, **PANEL), "http://public.localhost/matches/avg-leman/")
        self.assertEqual(self.client.get("/", **PUBLIC).context["results"][0], self.match)
        correction = self.client.get(f"/dashboard/matches/{self.match.pk}/score/", **PANEL)
        self.assertContains(correction, 'value="17"')

    def test_publishing_without_a_version_is_refused_politely(self):
        revision = create_revision(self.match, STRAIGHT_SETS, None, self.match.version)
        url = f"/dashboard/matches/{self.match.pk}/preview/{revision.number}/"
        self.assertEqual(self.client.post(url, {}, **PANEL).status_code, 302)
        self.match.refresh_from_db()
        self.assertIsNone(self.match.published_revision)


class ResourceTests(ClubTestCase):
    def setUp(self):
        super().setUp()
        self.sign_in("Club manager")

    def test_create_edit_delete_and_history(self):
        self.client.post("/dashboard/stories/new/", {"title": "One", "body": "Text", "published": "on"}, **PANEL)
        story = ClubStory.objects.get()
        self.assertIsNotNone(story.published_at)
        self.client.post(f"/dashboard/stories/{story.pk}/edit/", {"title": "Two", "body": "Text"}, **PANEL)
        story.refresh_from_db()
        self.assertEqual((story.title, story.published), ("Two", False))
        delete = f"/dashboard/stories/{story.pk}/delete/"
        self.client.get(delete, **PANEL)
        self.assertTrue(ClubStory.objects.exists())
        self.client.post(delete, **PANEL)
        self.assertFalse(ClubStory.objects.exists())
        actions = set(AuditLog.objects.values_list("action", flat=True))
        self.assertEqual(actions, {"stories.create", "stories.update", "stories.delete"})

    def test_venue_in_use_is_kept(self):
        self.client.post(f"/dashboard/venues/{self.venue.pk}/delete/", **PANEL)
        self.assertTrue(Venue.objects.filter(pk=self.venue.pk).exists())

    def test_invalid_addresses_are_404_not_500(self):
        for path in ("unknown/", "venues/999/edit/", "venues/abc/edit/"):
            self.assertEqual(self.client.get(f"/dashboard/{path}", **PANEL).status_code, 404, path)

    def test_training_must_end_after_it_starts(self):
        data = {"title": "T", "audience": "open", "weekday": 1, "starts": "21:00", "ends": "19:00", "venue": self.venue.pk}
        self.assertIn("ends", self.client.post("/dashboard/trainings/new/", data, **PANEL).context["form"].errors)
        self.client.post("/dashboard/trainings/new/", data | {"ends": "22:00", "is_public": "on"}, **PANEL)
        self.assertEqual(TrainingSession.objects.count(), 1)
        self.assertContains(self.client.get("/training/", **PUBLIC), "21:00–22:00")

    def test_inbox_marks_messages(self):
        contact = ContactRequest.objects.create(kind="trial", name="Sara", email="s@example.com", message="Hi")
        self.assertContains(self.client.get("/dashboard/inbox/", **PANEL), "Sara")
        self.client.post(f"/dashboard/inbox/{contact.pk}/toggle/", **PANEL)
        contact.refresh_from_db()
        self.assertTrue(contact.handled)


class UploadTests(ClubTestCase):
    def setUp(self):
        super().setUp()
        self.sign_in("Club manager")

    def test_editing_without_a_new_file_keeps_the_old_one(self):
        """Regression: saving failed whenever a photo or logo already existed."""
        player = Player.objects.create(name="Old", photo=image_upload())
        self.client.post(f"/dashboard/players/{player.pk}/edit/", {"name": "New", "show_as": "hidden"}, **PANEL)
        photo = player.photo.name
        player.refresh_from_db()
        self.assertEqual((player.name, player.photo.name), ("New", photo))
        club, _ = ClubSettings.objects.get_or_create(pk=1)
        club.logo = image_upload()
        club.save()
        data = {"name": "Renamed", "short_name": "AVG", "intro_fa": "سلام"}
        self.assertRedirects(self.client.post("/dashboard/club/edit/", data, **PANEL), "/dashboard/club/edit/",
                             fetch_redirect_response=False)
        club.refresh_from_db()
        self.assertEqual((club.name, bool(club.logo)), ("Renamed", True))

    def test_photos_are_resized_and_lose_their_metadata(self):
        exif = Image.Exif()
        exif[0x010E] = "secret place"
        upload = image_upload("p.jpg", (3000, 1500), "JPEG", exif=exif)
        self.client.post("/dashboard/players/new/", {"name": "P", "show_as": "hidden", "photo": upload}, **PANEL)
        with Image.open(Player.objects.get().photo.path) as image:
            self.assertEqual((image.format, image.size), ("WEBP", (1600, 800)))
            self.assertFalse(image.getexif())

    def test_disguised_files_are_refused(self):
        script = b"<script>alert(1)</script>"
        base = {"title": "t", "alt_text": "a", "is_public": "on"}
        types = {"x.html": "text/html", "x.png": "image/png", "x.mp4": "video/mp4", "x.svg": "image/svg+xml"}
        for name, content_type in types.items():
            upload = SimpleUploadedFile(name, script, content_type=content_type)
            response = self.client.post("/dashboard/media/new/", base | {"file": upload}, **PANEL)
            self.assertIn("file", response.context["form"].errors, name)
        self.assertFalse(MediaAsset.objects.exists())

    def test_unusual_image_formats_are_refused(self):
        stream = BytesIO()
        Image.new("RGB", (5, 5)).save(stream, "GIF")
        upload = SimpleUploadedFile("x.png", stream.getvalue(), content_type="image/png")
        response = self.client.post("/dashboard/sponsors/new/", {"name": "S", "logo": upload}, **PANEL)
        self.assertIn("logo", response.context["form"].errors)
        self.assertFalse(Sponsor.objects.exists())

    def test_team_form(self):
        self.client.post("/dashboard/teams/new/", {"name": "VBC Test"}, **PANEL)
        self.assertTrue(Team.objects.filter(name="VBC Test", is_avg=False).exists())


class OverviewTests(ClubTestCase):
    def test_filters_and_search(self):
        self.sign_in("Club manager")
        late = self.make_match("late", days=-1)
        filters = {"": {self.match, late}, "upcoming": {self.match}, "waiting": {late}, "finished": set()}
        for show, expected in filters.items():
            page = self.client.get("/dashboard/matches/", {"show": show}, **PANEL)
            self.assertEqual(set(page.context["matches"]), expected, show)
        found = self.client.get("/dashboard/teams/", {"q": "léman"}, **PANEL).context["rows"]
        self.assertEqual([row["item"] for row in found], [self.other])
        for kind, resource in RESOURCES.items():
            self.assertEqual(self.client.get(f"/dashboard/{kind}/", {"q": "2026"}, **PANEL).status_code, 200, resource.slug)

    def test_history_speaks_plainly(self):
        self.sign_in("Club manager")
        self.client.post("/dashboard/teams/new/", {"name": "VBC Test"}, **PANEL)
        page = self.client.get("/en/dashboard/history/", **PANEL)
        self.assertContains(page, "Teams · Added")
        self.assertNotContains(page, "teams.create")

    def test_translations_with_errors_are_unfolded(self):
        self.sign_in("Club manager")
        url = "/en/dashboard/honours/new/"
        self.assertNotContains(self.client.get(url, **PANEL), 'class="others" open')
        data = {"year": 2026, "text_fr": "ok", "text_en": "x" * 300}
        self.assertContains(self.client.post(url, data, **PANEL), 'class="others" open')
