"""Shared fixtures. PUBLIC/PANEL select the host, as nginx does in production."""
import shutil
import tempfile
from datetime import timedelta
from io import BytesIO

from django.contrib.auth.models import Group, User
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from django_otp import DEVICE_ID_SESSION_KEY
from django_otp.plugins.otp_totp.models import TOTPDevice
from PIL import Image

from ..models import Match, Team, Venue
from ..services import create_revision, publish_revision

PUBLIC = {"HTTP_HOST": "public.localhost"}
PANEL = {"HTTP_HOST": "panel.localhost"}
FIVE_SETS = [[25, 20], [20, 25], [25, 22], [18, 25], [15, 12]]
STRAIGHT_SETS = [[25, 17], [25, 20], [25, 18]]
PASSWORD = "safe-test-password"


def image_upload(name="photo.png", size=(40, 30), image_format="PNG", **save_options):
    stream = BytesIO()
    Image.new("RGB", size, "teal").save(stream, image_format, **save_options)
    return SimpleUploadedFile(name, stream.getvalue(), content_type="image/png")


class ClubTestCase(TestCase):
    def setUp(self):
        media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, media, ignore_errors=True)
        override = override_settings(MEDIA_ROOT=media)
        override.enable()
        self.addCleanup(override.disable)
        cache.clear()
        self.avg = Team.objects.create(name="AVG Genève", is_avg=True)
        self.other = Team.objects.create(name="Léman Volley")
        self.venue = Venue.objects.create(name="Salle des Asters", address="Rue 1, Genève")
        self.match = self.make_match("avg-leman", days=2)

    def make_match(self, slug, days, **extra):
        return Match.objects.create(**{
            "slug": slug, "home_team": self.avg, "away_team": self.other, "venue": self.venue,
            "starts_at": timezone.now() + timedelta(days=days), "published": True, **extra,
        })

    def make_user(self, role=None, username="manager"):
        user = User.objects.create_user(username, password=PASSWORD)
        if role:
            user.groups.add(Group.objects.get_or_create(name=role)[0])
        return user

    def verify_session(self, user):
        """Give the browser session a real confirmed OTP device."""
        device = TOTPDevice.objects.create(user=user, confirmed=True, name="test")
        session = self.client.session
        session[DEVICE_ID_SESSION_KEY] = device.persistent_id
        session.save()
        return device

    def sign_in(self, role):
        user = self.make_user(role, username=role.replace(" ", "-").lower())
        self.client.force_login(user)
        self.verify_session(user)
        return user

    def publish(self, match, rows):
        match.refresh_from_db()
        revision = create_revision(match, rows, None, match.version)
        publish_revision(revision, match.version + 1)
        match.refresh_from_db()
        return revision
