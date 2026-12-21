from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from club.services.league import apply_calendar, load_pack, sync_from_league


class Command(BaseCommand):
    help = "Update matches from the Swiss Volley calendar named in data/avg-content.json."

    def add_arguments(self, parser):
        parser.add_argument("--file", type=Path, help="read a saved .ics file instead of the internet")

    def handle(self, *args, **options):
        try:
            if options["file"]:
                report = apply_calendar(options["file"].read_text(encoding="utf-8"), load_pack())
            else:
                report = sync_from_league()
        except (OSError, ValueError) as error:
            raise CommandError(f"Calendar not available, nothing was changed: {error}") from error
        for line in report.changes:
            self.stdout.write(f"+ {line}")
        for line in report.notices:
            self.stdout.write(self.style.WARNING(f"! {line}"))
        self.stdout.write(self.style.SUCCESS(f"League calendar checked: {len(report.changes)} changes."))
