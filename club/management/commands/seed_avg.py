from datetime import time, timedelta

from django.conf import settings
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from club.models import ClubSettings, ClubStory, Match, Membership, Player, Season, Team, TrainingSession, Venue
from club.permissions import ANY_MANAGER
from club.services import create_revision, publish_revision


class Command(BaseCommand):
    help = "Load idempotent demonstration data (fictional) and the panel roles."

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("Demonstration data is never loaded when DEBUG=False.")
        for role in ANY_MANAGER:
            Group.objects.get_or_create(name=role)
        ClubSettings.objects.get_or_create(pk=1)
        avg = Team.objects.filter(is_avg=True).first() or Team.objects.create(name="AVG Genève", is_avg=True)
        rivals = [Team.objects.get_or_create(name=name)[0] for name in ("Léman Volley", "VBC Salève", "Rhône Smash")]
        venue, _ = Venue.objects.get_or_create(
            name="Salle des Asters",
            defaults={"address": "Rue des Asters 1, Genève", "directions_url": "https://maps.google.com/?q=Gen%C3%A8ve"},
        )
        today = timezone.localdate()
        season = Season.objects.filter(active=True).first() or Season.objects.create(
            name="Demo", active=True, starts_on=today - timedelta(days=120), ends_on=today + timedelta(days=200)
        )

        def match(slug, home, away, days, **extra):
            starts = timezone.localtime().replace(hour=19, minute=30, second=0, microsecond=0) + timedelta(days=days)
            return Match.objects.get_or_create(
                slug=slug,
                defaults={
                    "home_team": home,
                    "away_team": away,
                    "venue": venue,
                    "starts_at": starts,
                    "published": True,
                    **extra,
                },
            )[0]

        match("demo-next", avg, rivals[0], 5)
        match("demo-later", rivals[1], avg, 12)
        match("demo-cancelled", avg, rivals[2], 19, status=Match.Status.CANCELLED)
        results = (
            ("demo-result-1", avg, rivals[0], -28, [[25, 21], [22, 25], [25, 23], [21, 25], [15, 11]]),
            ("demo-result-2", rivals[1], avg, -21, [[25, 20], [25, 18], [23, 25], [25, 22]]),
            ("demo-result-3", avg, rivals[2], -7, [[25, 19], [25, 18], [27, 25]]),
        )
        for slug, home, away, days, scores in results:
            played = match(slug, home, away, days)
            if not played.published_revision_id:
                revision = create_revision(played, scores, None, played.version)
                publish_revision(revision, played.version + 1)

        squad = (
            ("Demo Setter", 4, "Setter"),
            ("Demo Libero", 7, "Libero"),
            ("Demo Middle", 9, "Middle blocker"),
            ("Demo Outside", 11, "Outside hitter"),
            ("Demo Opposite", 14, "Opposite"),
        )
        for name, number, position in squad:
            player, _ = Player.objects.get_or_create(name=name, defaults={
                "bio": f"{position}. Fictional sample profile.", "show_as": Player.ShowAs.FULL_NAME})
            Membership.objects.get_or_create(
                player=player, team=avg, season=season, defaults={"number": number, "position": position}
            )
        for title, audience, weekday, starts, ends in (
            ("Entraînement ouvert", "open", 1, time(19, 0), time(21, 0)),
            ("Entraînement équipe", "squad", 3, time(20, 0), time(22, 0)),
        ):
            TrainingSession.objects.get_or_create(
                title=title,
                defaults={"audience": audience, "weekday": weekday, "starts": starts, "ends": ends, "venue": venue},
            )
        ClubStory.objects.get_or_create(
            title="Bienvenue sur le nouveau site",
            defaults={"body": "Calendrier, résultats, équipe et entraînements au même endroit.", "published": True},
        )
        self.stdout.write(self.style.SUCCESS("Demonstration data is ready."))
