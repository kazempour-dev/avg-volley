from datetime import timedelta
from io import BytesIO
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone
from django.conf import settings
from django.contrib.auth.models import Group, User
from PIL import Image
from .models import Match, MatchRevision, SetScore, Team, Venue, MediaAsset, MfaRecoveryCode
from .services import create_revision, publish_revision, validate_match_result
from .dashboard_forms import ScoreForm
from .presentation import status_label

class MatchFlowTests(TestCase):
    def verify_panel_session(self, user):
        """Test only: make the browser session carry a real registered OTP device."""
        from django_otp import DEVICE_ID_SESSION_KEY
        from django_otp.plugins.otp_totp.models import TOTPDevice
        device = TOTPDevice.objects.create(user=user, confirmed=True, name="test")
        session = self.client.session
        session[DEVICE_ID_SESSION_KEY] = device.persistent_id
        session.save()
        return device
    def setUp(self):
        self.avg = Team.objects.create(name="AVG Genève", is_avg=True); self.other = Team.objects.create(name="Léman Volley")
        self.venue = Venue.objects.create(name="Salle des Asters", address="Genève")
        self.match = Match.objects.create(slug="avg-leman", home_team=self.avg, away_team=self.other, venue=self.venue, starts_at=timezone.now()+timedelta(days=2), published=True)
    def test_public_match_and_calendar_work(self):
        self.assertEqual(self.client.get(self.match.get_absolute_url()).status_code, 200)
        response = self.client.get(f"/matches/{self.match.slug}/calendar/")
        self.assertEqual(response.status_code, 200); self.assertIn(b"BEGIN:VCALENDAR", response.content)
    def test_valid_five_set_result(self):
        for number, home, away in [(1,25,21),(2,23,25),(3,25,19),(4,22,25),(5,15,13)]: SetScore.objects.create(match=self.match, number=number, home_score=home, away_score=away)
        validate_match_result(self.match)
    def test_invalid_set_is_rejected(self):
        score = SetScore(match=self.match, number=1, home_score=25, away_score=24)
        with self.assertRaises(ValidationError): score.full_clean()

    def test_invalid_set_error_stays_on_the_edited_persian_fields(self):
        form = ScoreForm({"version": 0, "home_1": 25, "away_1": 24,
                          "home_2": 25, "away_2": 20, "home_3": 25, "away_3": 21}, language="fa")
        self.assertFalse(form.is_valid())
        self.assertIn("ست 1", " ".join(form.errors["home_1"]))
        self.assertEqual(form.data["away_1"], 24)

    def test_status_storage_values_have_four_localized_presentation_labels(self):
        self.assertEqual(status_label("finished", "fr"), "Terminé")
        self.assertEqual(status_label("finished", "en"), "Finished")
        self.assertEqual(status_label("finished", "de"), "Beendet")
        self.assertEqual(status_label("finished", "fa"), "پایان‌یافته")
        self.assertEqual(status_label("cancelled", "fa"), "لغوشده")

    def test_cancelled_detail_and_poster_use_the_localized_status_without_mutating_storage(self):
        self.match.status = Match.Status.CANCELLED
        self.match.save(update_fields=["status"])
        response = self.client.get(f"/fa/matches/{self.match.slug}/")
        self.assertContains(response, "لغوشده")
        poster = Image.open(BytesIO(self.client.get(f"/fa/matches/{self.match.slug}/poster/invitation/").content))
        self.assertEqual(poster.info["avg_status"], "cancelled")
        self.assertEqual(poster.info["avg_status_label"], "لغوشده")
        self.match.refresh_from_db()
        self.assertEqual(self.match.status, Match.Status.CANCELLED)

    def test_draft_does_not_change_public_result_until_publish(self):
        user = User.objects.create_user("sport", password="safe-test-password")
        first = create_revision(self.match, [[25,20],[20,25],[25,22],[18,25],[15,12]], user, self.match.version)
        self.match.refresh_from_db()
        publish_revision(first, self.match.version)
        self.match.refresh_from_db(); self.assertEqual(self.match.published_revision_id, first.id)
        second = create_revision(self.match, [[25,17],[25,20],[25,18]], user, self.match.version)
        self.match.refresh_from_db(); self.assertEqual(self.match.published_revision_id, first.id)
        self.assertEqual(second.computed_home_sets, 3)

    def test_stale_editor_is_rejected(self):
        user = User.objects.create_user("editor", password="safe-test-password")
        old_version = self.match.version
        create_revision(self.match, [[25,20],[20,25],[25,22],[18,25],[15,12]], user, old_version)
        with self.assertRaises(ValidationError):
            create_revision(self.match, [[25,20],[25,20],[25,20]], user, old_version)

    def test_public_result_poster_stays_on_published_revision_until_republish(self):
        """A draft must not alter the home card or downloadable result PNG."""
        user = User.objects.create_user("poster-editor", password="safe-test-password")
        published = create_revision(self.match, [[25,20], [20,25], [25,22], [18,25], [15,12]], user, self.match.version)
        self.match.refresh_from_db()
        publish_revision(published, self.match.version)
        before = self.client.get(f"/matches/{self.match.slug}/poster/result/")
        self.assertEqual(Image.open(BytesIO(before.content)).info["avg_score"], "3 – 2")

        self.match.refresh_from_db()
        draft = create_revision(self.match, [[25,17], [25,20], [25,18]], user, self.match.version)
        self.assertContains(self.client.get("/"), "3–2")
        still_before = self.client.get(f"/matches/{self.match.slug}/poster/result/")
        self.assertEqual(Image.open(BytesIO(still_before.content)).info["avg_score"], "3 – 2")

        self.match.refresh_from_db()
        self.match.refresh_from_db()
        publish_revision(draft, self.match.version)
        self.assertContains(self.client.get("/"), "3–0")
        after = Image.open(BytesIO(self.client.get(f"/matches/{self.match.slug}/poster/result/").content))
        self.assertEqual(after.info["avg_score"], "3 – 0")
        self.assertEqual(after.info["avg_revision"], str(draft.number))

    def test_public_language_markup_and_translation_follow_locale(self):
        fa = self.client.get("/fa/")
        self.assertContains(fa, '<html lang="fa" dir="rtl">', html=False)
        self.assertContains(fa, "مسابقه‌ها")
        de = self.client.get("/de/")
        self.assertContains(de, 'lang="de"')
        self.assertContains(de, "Spiele")

    def test_public_canonical_hreflang_and_sitemap_never_use_panel_host(self):
        response = self.client.get(f"/fa/matches/{self.match.slug}/", HTTP_HOST="public.localhost")
        self.assertContains(response, 'rel="canonical" href="http://public.localhost/fa/matches/avg-leman/"', html=False)
        self.assertContains(response, 'hreflang="de" href="http://public.localhost/de/matches/avg-leman/"', html=False)
        sitemap = self.client.get("/sitemap.xml", HTTP_HOST="public.localhost")
        self.assertContains(sitemap, "http://public.localhost/matches/avg-leman/", html=False)
        self.assertNotContains(sitemap, "panel.localhost", html=False)

    def test_score_form_uses_the_selected_language_for_both_teams(self):
        from .dashboard_forms import ScoreForm
        fa = ScoreForm(language="fa", initial={"version": 1})
        fr = ScoreForm(language="fr", initial={"version": 1})
        self.assertIn("میزبان", fa.fields["home_1"].label)
        self.assertIn("میهمان", fa.fields["away_1"].label)
        self.assertIn("Domicile", fr.fields["home_1"].label)
        self.assertIn("Extérieur", fr.fields["away_1"].label)

    def test_membership_number_is_scoped_to_its_season(self):
        from .models import Season, Player, Membership
        from datetime import date
        player = Player.objects.create(name="Seasonal player")
        old = Season.objects.create(name="2025-26", starts_on=date(2025, 8, 1), ends_on=date(2026, 6, 30))
        new = Season.objects.create(name="2026-27", starts_on=date(2026, 8, 1), ends_on=date(2027, 6, 30), active=True)
        Membership.objects.create(player=player, team=self.avg, season=old, number=4, position="Setter")
        Membership.objects.create(player=player, team=self.avg, season=new, number=12, position="Libero")
        self.assertEqual(Membership.objects.get(player=player, season=old).number, 4)
        self.assertEqual(Membership.objects.get(player=player, season=new).number, 12)

    def test_roster_dashboard_requires_a_manager_role(self):
        user = User.objects.create_user("viewer", password="safe-test-password")
        self.client.force_login(user)
        self.assertEqual(self.client.get("/dashboard/roster/").status_code, 403)
        group = Group.objects.create(name="Sports manager")
        user.groups.add(group)
        self.assertEqual(self.client.get("/dashboard/roster/").status_code, 200)

    def test_host_surfaces_hide_private_routes_and_keep_session_host_only(self):
        public = {"HTTP_HOST": "public.localhost"}
        panel = {"HTTP_HOST": "panel.localhost"}
        self.assertEqual(self.client.get("/dashboard/login/", **public).status_code, 404)
        self.assertEqual(self.client.get("/admin/", **public).status_code, 404)
        self.assertEqual(self.client.get("/", **panel).status_code, 404)
        self.assertEqual(self.client.get("/dashboard/login/", **panel).status_code, 200)
        user = User.objects.create_user("panel-only", password="safe-test-password")
        Group.objects.create(name="Sports manager").user_set.add(user)
        self.client.force_login(user)
        self.assertEqual(self.client.get("/dashboard/", **panel).status_code, 302)
        self.verify_panel_session(user)
        self.assertEqual(self.client.get("/dashboard/", **panel).status_code, 200)
        self.assertIsNone(settings.SESSION_COOKIE_DOMAIN)

    def test_localized_panel_requires_otp_after_password_login(self):
        user = User.objects.create_user("localized-manager", password="test-password")
        Group.objects.create(name="Sports manager").user_set.add(user)
        self.client.force_login(user)
        for path in ("/fa/dashboard/", "/en/dashboard/", "/de/dashboard/", "/fa/admin/"):
            response = self.client.get(path, HTTP_HOST="panel.localhost")
            self.assertEqual(response.status_code, 302, path)
            self.assertIn("/dashboard/two-factor/", response.url)

    def test_private_media_requires_manager_and_public_media_requires_published_revision(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        user = User.objects.create_user("media-manager", password="safe-test-password")
        Group.objects.create(name="Media manager").user_set.add(user)
        draft = create_revision(self.match, [[25, 20], [25, 19], [25, 18]], user, self.match.version)
        asset = MediaAsset.objects.create(title="draft", alt_text="draft asset", is_public=True, revision=draft,
            file=SimpleUploadedFile("draft.txt", b"private browser fixture", content_type="text/plain"))
        url = f"/media/assets/{asset.pk}/"
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(user)
        self.assertEqual(self.client.get(url, HTTP_HOST="panel.localhost").status_code, 404)
        self.verify_panel_session(user)
        self.assertEqual(self.client.get(url, HTTP_HOST="panel.localhost").status_code, 200)
        self.match.refresh_from_db()
        publish_revision(draft, self.match.version)
        self.client.logout()
        self.assertEqual(self.client.get(url, HTTP_HOST="public.localhost").status_code, 200)

    def test_recovery_code_is_consumed_once(self):
        from django_otp.plugins.otp_totp.models import TOTPDevice
        user = User.objects.create_user("recovery-manager", password="safe-test-password")
        Group.objects.create(name="Sports manager").user_set.add(user)
        TOTPDevice.objects.create(user=user, confirmed=True, name="test")
        code = "LOCAL-ONE-TIME-CODE"
        MfaRecoveryCode.objects.create(user=user, digest=__import__("hashlib").sha256(code.encode()).hexdigest())
        wrong_password = self.client.post("/dashboard/recover/", {"username": user.username, "password": "wrong", "recovery_code": code}, HTTP_HOST="panel.localhost")
        self.assertContains(wrong_password, "not accepted", status_code=200)
        first = self.client.post("/dashboard/recover/", {"username": user.username, "password": "safe-test-password", "recovery_code": code}, HTTP_HOST="panel.localhost")
        self.assertEqual(first.status_code, 302)
        self.client.logout()
        second = self.client.post("/dashboard/recover/", {"username": user.username, "password": "safe-test-password", "recovery_code": code}, HTTP_HOST="panel.localhost")
        self.assertContains(second, "not accepted", status_code=200)

    def test_home_card_uses_published_revision_not_legacy_sets(self):
        user = User.objects.create_user("card-editor", password="safe-test-password")
        revision = create_revision(self.match, [[25,19],[25,18],[25,17]], user, self.match.version)
        self.match.refresh_from_db()
        publish_revision(revision, self.match.version)
        response = self.client.get("/")
        self.assertContains(response, "3–0")
