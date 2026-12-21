from datetime import timedelta
from django.core.management.base import BaseCommand
from django.utils import timezone
from club.models import ClubSettings, Match, SetScore, Team, Venue

class Command(BaseCommand):
    help = "Load idempotent AVG demonstration data."
    def handle(self, *args, **kwargs):
        ClubSettings.objects.get_or_create(pk=1, defaults={"contact_email":"contact@example.invalid", "swiss_volley_url":"https://www.volleyball.ch"})
        avg, _ = Team.objects.get_or_create(name="AVG Genève", defaults={"is_avg":True})
        rival, _ = Team.objects.get_or_create(name="Léman Volley")
        venue, _ = Venue.objects.get_or_create(name="Salle des Asters", defaults={"address":"Rue des Asters 1, Genève", "directions_url":"https://maps.google.com"})
        upcoming, _ = Match.objects.get_or_create(slug="avg-geneve-leman", defaults={"home_team":avg,"away_team":rival,"venue":venue,"starts_at":timezone.now()+timedelta(days=7),"published":True})
        past, _ = Match.objects.get_or_create(slug="leman-avg-geneve", defaults={"home_team":rival,"away_team":avg,"venue":venue,"starts_at":timezone.now()-timedelta(days=7),"status":"finished","published":True,"report":"Demonstration result."})
        if not past.sets.exists():
            for n,h,a in [(1,25,21),(2,22,25),(3,19,25),(4,23,25)]: SetScore.objects.create(match=past,number=n,home_score=h,away_score=a)
        self.stdout.write(self.style.SUCCESS("AVG sample data is ready."))
