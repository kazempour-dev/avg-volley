from datetime import timedelta
from django.contrib.auth.models import Group
from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone
from club.models import Match, Team, Venue
from club.services import create_revision, publish_revision

class Command(BaseCommand):
    help = "Create non-secret acceptance data and authorization groups."
    def handle(self, *args, **kwargs):
        if not settings.DEBUG:
            self.stdout.write("Production settings detected: demo data was not created.")
            return
        for name in ("Club manager", "Sports manager", "Media manager"):
            Group.objects.get_or_create(name=name)
        avg, _ = Team.objects.get_or_create(name="AVG Genève", defaults={"is_avg": True})
        rival, _ = Team.objects.get_or_create(name="Volleyballgemeinschaft Genève Internationale", defaults={"is_avg": False})
        venue, _ = Venue.objects.get_or_create(name="Salle des Asters", defaults={"address":"Rue des Asters 1, Genève", "directions_url":"https://maps.google.com"})
        match, _ = Match.objects.get_or_create(slug="avg-five-set-demo", defaults={"home_team":avg,"away_team":rival,"venue":venue,"starts_at":timezone.now()-timedelta(days=1),"published":False})
        if not match.revisions.exists():
            revision = create_revision(match, [[25,21],[22,25],[25,23],[21,25],[15,11]], None, match.version)
            publish_revision(revision, match.version)
        self.stdout.write(self.style.SUCCESS(f"Prepared roles and sample match {match.pk}. Create a manager with createsuperuser; no default password is created."))
