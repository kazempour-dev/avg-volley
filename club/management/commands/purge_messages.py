from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db.models.functions import Coalesce
from django.utils import timezone

from club.models import ContactRequest

KEEP = timedelta(days=365)


class Command(BaseCommand):
    help = "Delete contact requests answered more than 12 months ago, as the privacy policy promises."

    def handle(self, *args, **options):
        expired = ContactRequest.objects.annotate(closed=Coalesce("handled_at", "created_at")).filter(
            handled=True, closed__lt=timezone.now() - KEEP
        )
        count, _details = expired.delete()
        self.stdout.write(f"{count} expired messages deleted.")
