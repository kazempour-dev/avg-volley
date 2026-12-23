"""Documents, photos, consent, membership form and contact emails."""
from datetime import timedelta
from io import StringIO
from pathlib import Path
from unittest import mock

from django.core import mail
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from django.utils import timezone, translation

from ..documents import placeholders, render, title_of
from ..models import (
    AuditLog,
    ClubDocument,
    ClubSettings,
    ContactRequest,
    MediaAsset,
    MembershipApplication,
    Player,
    StaffMember,
)
from ..services.content import WITHOUT_PEOPLE
from .base import PANEL, PUBLIC, ClubTestCase, image_upload

LANGUAGES = {"fr": "", "en": "/en", "de": "/de", "fa": "/fa"}


def publish_documents():
    for slug in ClubDocument.Slug.values:
        ClubDocument.objects.update_or_create(slug=slug, defaults={"body_fr": f"# T {slug}\n\nTexte", "published": True})


class RenderTests(TestCase):
    def test_markdown_is_safe_and_lists_need_no_blank_line(self):
        table = "| a | b |\n|---|---|\n| 1 | 2 |"
        html = render(f"# Title\n\nButs :\n1. un\n2. deux\n\n<script>alert(1)</script> & [date]\n\n{table}")
        self.assertEqual(html.count("<li>"), 2)
        self.assertNotIn("<script>", html)
        self.assertNotIn("Title", html)
        self.assertIn("&amp; <mark>[date]</mark>", html)
        self.assertIn("<table>", html)

    def test_links_are_not_placeholders(self):
        self.assertEqual(placeholders("[date] and [site](https://a.ch)"), ["[date]"])
        self.assertEqual(title_of("*x*\n# Statuts\n"), "Statuts")


class ImportedContentTests(ClubTestCase):
    def setUp(self):
        super().setUp()
        call_command("import_avg_content", "--replace-texts", stdout=StringIO())

    def test_nothing_unconfirmed_is_public(self):
        self.assertFalse(ClubDocument.objects.filter(published=True).exists())
        self.assertFalse(StaffMember.objects.filter(is_public=True).exists())
        public = MediaAsset.objects.filter(is_public=True).values_list("source_name", flat=True)
        self.assertEqual(set(public), WITHOUT_PEOPLE)
        coach = StaffMember.objects.get().name
        for page in ("/", "/club/", "/players/", "/gallery/"):
            self.assertNotContains(self.client.get(page, **PUBLIC), coach)
        for slug in ClubDocument.Slug.values:
            self.assertEqual(self.client.get(f"/documents/{slug}/", **PUBLIC).status_code, 404)
        self.assertIsNone(self.client.get("/join/", **PUBLIC).context["form"])

    def test_second_import_changes_nothing(self):
        output = StringIO()
        call_command("import_avg_content", stdout=output)
        self.assertIn("0 changes", output.getvalue())

    def test_drafts_are_refused_outside_development(self):
        with override_settings(DEBUG=False), self.assertRaises(CommandError):
            call_command("import_avg_content", "--show-drafts", stdout=StringIO())

    def test_photos_are_webp_with_text_in_every_language(self):
        photo = MediaAsset.objects.get(source_name="2025-09-30_trophies.jpg")
        self.assertTrue(photo.file.name.endswith(".webp"))
        self.assertTrue(photo.width and photo.height)
        for prefix, caption in (("", "Les trophées"), ("/en", "The trophies"), ("/de", "Die Pokale"), ("/fa", "جام‌ها")):
            self.assertContains(self.client.get(f"{prefix}/gallery/", **PUBLIC), caption)

    def test_a_photo_missing_from_the_folder_is_skipped_with_a_notice(self):
        MediaAsset.objects.filter(source_name="logo-avg.jpg").delete()
        output = StringIO()
        real = Path.exists
        with mock.patch.object(Path, "exists", lambda path: path.name != "logo-avg.jpg" and real(path)):
            call_command("import_avg_content", stdout=output)
        self.assertIn("logo-avg.jpg is not in data/media", output.getvalue())
        self.assertFalse(MediaAsset.objects.filter(source_name="logo-avg.jpg").exists())

    def test_every_translation_has_the_sections_of_the_french_text(self):
        for document in ClubDocument.objects.exclude(slug="statuts"):
            for code in ("en", "de", "fa"):
                text = getattr(document, f"body_{code}")
                self.assertEqual(text.count("\n## "), document.body_fr.count("\n## "), (document.slug, code))
                self.assertEqual(len(placeholders(text)), len(placeholders(document.body_fr)), (document.slug, code))


class DocumentTests(ClubTestCase):
    def test_placeholders_block_publication(self):
        self.sign_in("Club manager")
        data = {"slug": "conditions", "body_fr": "# T\n\nLe [date]", "published": "on"}
        response = self.client.post("/dashboard/documents/new/", data, **PANEL)
        self.assertIn("published", response.context["form"].errors)
        self.client.post("/dashboard/documents/new/", data | {"body_fr": "# T\n\nLe 1er mai"}, **PANEL)
        self.assertContains(self.client.get("/documents/conditions/", **PUBLIC), "1er mai")
        self.assertContains(self.client.get("/en/", **PUBLIC), "/en/documents/conditions/")

    def test_translations_say_that_french_is_binding(self):
        ClubDocument.objects.create(slug="conditions", body_fr="# T\n\nA", body_en="# U\n\nB", published=True)
        self.assertContains(self.client.get("/en/documents/conditions/", **PUBLIC), "Only the French version is binding")
        self.assertContains(self.client.get("/fa/documents/conditions/", **PUBLIC), 'lang="fr" dir="ltr"')


class ConsentTests(ClubTestCase):
    def test_player_card_shows_only_what_was_agreed(self):
        player = Player(name="Ali Karimi", photo=image_upload())
        self.assertEqual((player.show_as, player.public_photo), ("hidden", None))
        player.show_as = "first"
        self.assertEqual(player.public_name, "Ali")


class ApplicationTests(ClubTestCase):
    def setUp(self):
        super().setUp()
        publish_documents()
        ClubSettings.objects.update_or_create(pk=1, defaults={"contact_email": "club@example.com"})
        today = timezone.localdate()
        self.adult = today - timedelta(days=365 * 25)
        self.child = today - timedelta(days=365 * 12)
        self.data = {
            "category": "active", "last_name": "Karimi", "first_name": "Sara", "birth_date": self.adult.isoformat(),
            "address": "Rue 1", "postal_code": "1207", "city": "Genève", "phone": "079", "email": "sara@example.com",
            "accept_rules": "on", "insured": "on", "privacy": "on",
        }

    def send(self, **changes):
        return self.client.post("/en/join/", self.data | changes, **PUBLIC)

    def test_application_is_saved_and_mail_holds_no_personal_data(self):
        self.assertEqual(self.send().status_code, 302)
        application = MembershipApplication.objects.get()
        self.assertFalse(application.photo_consent or application.name_consent)
        club, visitor = mail.outbox
        self.assertNotIn("Karimi", club.subject + club.body)
        self.assertIn("http://panel.localhost/dashboard/applications/", club.body)
        self.assertEqual(visitor.to, ["sara@example.com"])

    def test_declarations_are_required(self):
        for name in ("accept_rules", "insured", "privacy"):
            self.assertIn(name, self.send(**{name: ""}).context["form"].errors)

    def test_minors_need_a_guardian(self):
        errors = self.send(birth_date=self.child.isoformat()).context["form"].errors
        self.assertEqual(set(errors), {"category", "guardian_name", "guardian_phone", "guardian_email"})
        guardian = {"guardian_name": "P", "guardian_phone": "1", "guardian_email": "p@example.com"}
        self.assertEqual(self.send(birth_date=self.child.isoformat(), category="junior", **guardian).status_code, 302)
        self.assertIn("category", self.send(category="junior").context["form"].errors)

    def test_bots_and_floods(self):
        self.send(website="spam")
        self.assertFalse(MembershipApplication.objects.exists())
        self.assertEqual([self.send().status_code for _ in range(6)], [302] * 5 + [429])

    def test_form_closes_without_its_documents(self):
        ClubDocument.objects.filter(slug="statuts").update(published=False)
        self.send()
        self.assertFalse(MembershipApplication.objects.exists())

    def test_only_club_managers_read_applications_and_history_has_no_name(self):
        self.send()
        application = MembershipApplication.objects.get()
        self.sign_in("Sports manager")
        self.assertEqual(self.client.get("/dashboard/applications/", **PANEL).status_code, 403)
        self.client.logout()
        self.sign_in("Club manager")
        self.assertContains(self.client.get("/dashboard/applications/", **PANEL), "Karimi")
        self.assertEqual(self.client.get(f"/dashboard/applications/{application.pk}/edit/", **PANEL).status_code, 200)
        self.client.post(f"/dashboard/applications/{application.pk}/delete/", **PANEL)
        self.assertFalse(MembershipApplication.objects.exists())
        self.assertFalse(AuditLog.objects.filter(detail__contains="Karimi").exists())


class ContactMailTests(ClubTestCase):
    data = {"kind": "join", "name": "Sara", "email": "sara@example.com", "message": "Secret text", "consent": "on"}

    @override_settings(CONTACT_RECIPIENTS=["a@example.com", "b@example.com"])
    def test_recipients_from_settings_and_confirmation_in_the_visitors_language(self):
        self.client.post("/fa/contact/", self.data, **PUBLIC)
        club, visitor = mail.outbox
        self.assertEqual((club.to, club.reply_to), (["a@example.com", "b@example.com"], ["sara@example.com"]))
        with translation.override("fa"):
            self.assertIn(translation.gettext("We received your message"), visitor.subject)
        self.assertNotIn("Secret text", visitor.body)

    def test_consent_is_required_and_old_topics_are_gone(self):
        form = self.client.post("/contact/", self.data | {"consent": "", "kind": "volunteer"}, **PUBLIC).context["form"]
        self.assertEqual(set(form.errors), {"consent", "kind"})
        self.assertFalse(ContactRequest.objects.exists())


class RetentionTests(ClubTestCase):
    def test_answered_messages_expire_after_a_year(self):
        now = timezone.now()
        for name, handled, days in (("old", True, 366), ("recent", True, 300), ("open", False, 900)):
            item = ContactRequest.objects.create(
                kind="other", name=name, email="a@b.ch", message="x", handled=handled,
                handled_at=now - timedelta(days=days) if handled else None)
            ContactRequest.objects.filter(pk=item.pk).update(created_at=now - timedelta(days=1000))
        call_command("purge_messages", stdout=StringIO())
        self.assertEqual(set(ContactRequest.objects.values_list("name", flat=True)), {"recent", "open"})


class SyncButtonTests(ClubTestCase):
    def test_button_reports_success_and_failure(self):
        self.sign_in("Sports manager")
        self.assertEqual(self.client.get("/dashboard/matches/sync/", **PANEL).status_code, 405)
        with mock.patch("club.services.league.fetch_calendar", side_effect=OSError), self.assertLogs("club", "ERROR"):
            response = self.client.post("/en/dashboard/matches/sync/", follow=True, **PANEL)
        self.assertContains(response, "Nothing was changed")
