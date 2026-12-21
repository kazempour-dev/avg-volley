from django.contrib.auth.models import Group, User
from django.test import TestCase
from django_otp import DEVICE_ID_SESSION_KEY
from django_otp.plugins.otp_totp.models import TOTPDevice

from .models import ClubSettings


class ClubProfileTests(TestCase):
    def verified_manager(self):
        user = User.objects.create_user("club-profile-manager", password="test-password")
        Group.objects.create(name="Club manager").user_set.add(user)
        self.client.force_login(user)
        device = TOTPDevice.objects.create(user=user, confirmed=True, name="test")
        session = self.client.session
        session[DEVICE_ID_SESSION_KEY] = device.persistent_id
        session.save()
        return user

    def test_manager_edits_each_content_language_without_overwriting_others(self):
        self.verified_manager()
        response = self.client.post("/dashboard/club/edit/", {
            "name": "Afghan Volleyball Genève", "short_name": "AVG",
            "contact_email": "", "swiss_volley_url": "",
            "intro_fr": "Bonjour Genève", "intro_en": "Hello Geneva",
            "intro_de": "Hallo Genf", "intro_fa": "سلام ژنو",
        }, HTTP_HOST="panel.localhost")
        self.assertRedirects(response, "/dashboard/club/edit/?saved=1")
        club = ClubSettings.objects.get(pk=1)
        self.assertEqual(club.intro_fr, "Bonjour Genève")
        self.assertEqual(club.intro_fa, "سلام ژنو")
        self.assertContains(self.client.get("/en/", HTTP_HOST="public.localhost"), "Hello Geneva")
        self.assertContains(self.client.get("/fa/", HTTP_HOST="public.localhost"), "سلام ژنو")
