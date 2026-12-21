from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from club.services.content import import_content
from club.services.league import PACK_PATH, import_pack, load_pack


class Command(BaseCommand):
    help = "Load the club content in data/: texts, season, matches, documents, photos. Safe to repeat."

    def add_arguments(self, parser):
        parser.add_argument("--file", type=Path, default=PACK_PATH)
        parser.add_argument("--replace-texts", action="store_true", help="also replace texts already on the site")

        parser.add_argument("--show-drafts", action="store_true",
                            help="local preview only: publish unfinished documents and unconfirmed photos")

    def handle(self, *args, **options):
        pack = load_pack(options["file"])
        try:
            with transaction.atomic():
                report = import_pack(pack, options["replace_texts"])
                more = import_content(pack, options["replace_texts"], options["show_drafts"])
        except ValueError as error:
            raise CommandError(error) from error
        report.changes += more.changes
        report.notices += more.notices
        for line in report.changes:
            self.stdout.write(f"+ {line}")
        for line in report.notices:
            self.stdout.write(self.style.WARNING(f"! {line}"))
        self.stdout.write(self.style.SUCCESS(f"Content imported: {len(report.changes)} changes."))
