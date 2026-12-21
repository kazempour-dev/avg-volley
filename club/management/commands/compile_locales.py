"""Compile the repository's Django gettext catalogs without gettext binaries."""

from pathlib import Path

import polib
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Compile locale/*/LC_MESSAGES/*.po into Django .mo files."

    def handle(self, *args, **options):
        roots = [Path(path) for path in settings.LOCALE_PATHS]
        catalogs = [po for root in roots for po in root.glob("*/LC_MESSAGES/*.po")]
        if not catalogs:
            raise CommandError("No Django .po catalogs found in LOCALE_PATHS.")
        for po_path in catalogs:
            po = polib.pofile(str(po_path))
            mo_path = po_path.with_suffix(".mo")
            po.save_as_mofile(str(mo_path))
            self.stdout.write(f"compiled {po_path.relative_to(settings.BASE_DIR)}")
