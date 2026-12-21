"""Seed only the database selected through AVG_DB_PATH for browser checks."""
import os
from datetime import timedelta
from django.contrib.auth.models import Group, User
from django.core.management.base import BaseCommand
from django.utils import timezone
from club.models import Match, Season, Team, Venue
from club.services import create_revision, publish_revision


class Command(BaseCommand):
    help = "Creates deterministic browser fixtures in the isolated E2E database."

    def handle(self, *args, **options):
        password = os.environ.get("AVG_BROWSER_PASSWORD")
        if not password:
            raise RuntimeError("AVG_BROWSER_PASSWORD is required for the isolated browser sandbox.")
        manager, _ = User.objects.get_or_create(username="browser_manager")
        manager.set_password(password); manager.save()
        Group.objects.get_or_create(name="Sports manager")[0].user_set.add(manager)
        avg, _ = Team.objects.get_or_create(name="AVG GenÃ¨ve", defaults={"is_avg": True})
        avg.is_avg = True; avg.save(update_fields=["is_avg"])
        away, _ = Team.objects.get_or_create(name="LÃ©man Volley")
        venue, _ = Venue.objects.get_or_create(name="Salle test", defaults={"address": "Rue test 1", "directions_url": "https://maps.example.test/initial"})
        Season.objects.get_or_create(name="Browser sandbox 2026", defaults={"starts_on": timezone.now().date(), "ends_on": timezone.now().date() + timedelta(days=200), "active": True})
        match, created = Match.objects.get_or_create(slug="browser-sandbox", defaults={"home_team": avg, "away_team": away, "venue": venue, "starts_at": timezone.now() - timedelta(days=1), "status": Match.Status.FINISHED, "published": True})
        if created or not match.published_revision_id:
            revision = create_revision(match, [[25, 20], [20, 25], [25, 21], [20, 25], [15, 11]], manager, match.version)
            match.refresh_from_db()
            publish_revision(revision, match.version)
        self.stdout.write("Browser sandbox ready.")
