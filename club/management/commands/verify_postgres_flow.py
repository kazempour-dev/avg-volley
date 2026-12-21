"""Create isolated QA data and prove concurrent revision handling on PostgreSQL."""

import hashlib
import json
import threading
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections, connection
from django.utils import timezone

from club.models import Match, Player, Team, Venue
from club.services import create_revision, publish_revision


class Command(BaseCommand):
    help = "Runs the PostgreSQL-only concurrent-score fixture used by the QA PowerShell runner."

    def add_arguments(self, parser):
        parser.add_argument(
            "--verify-evidence",
            help="Read-only verification of an already-restored QA database using its flow.json.",
        )
        parser.add_argument(
            "--source-media-root",
            help="Source media directory to hash against the restored AVG_MEDIA_ROOT.",
        )

    def handle(self, *args, **options):
        if connection.vendor != "postgresql":
            raise CommandError("This QA command must run with PostgreSQL.")
        if options["verify_evidence"]:
            self.verify_restored(options["verify_evidence"], options["source_media_root"])
            return
        if options["source_media_root"]:
            raise CommandError("--source-media-root is only valid with --verify-evidence.")
        self.create_fixture()

    @staticmethod
    def sha256(path):
        digest = hashlib.sha256()
        with path.open("rb") as source:
            for chunk in iter(lambda: source.read(64 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    def verify_restored(self, evidence_name, source_media_root):
        """Compare an existing restored database and media tree without writing data."""
        if not source_media_root:
            raise CommandError("--source-media-root is required for read-only restore verification.")
        try:
            evidence = json.loads(Path(evidence_name).read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError) as exc:
            raise CommandError(f"Cannot read QA evidence: {exc}") from exc
        required = ("match_slug", "score", "revision_count", "photo")
        missing = [name for name in required if name not in evidence]
        if missing:
            raise CommandError(f"QA evidence is missing: {', '.join(missing)}")
        try:
            match = Match.objects.select_related("published_revision").get(slug=evidence["match_slug"])
        except Match.DoesNotExist as exc:
            raise CommandError("restored match is missing") from exc
        revision = match.published_revision
        if revision is None:
            raise CommandError("restored match has no published revision")
        actual_score = f"{revision.computed_home_sets}-{revision.computed_away_sets}"
        actual_count = match.revisions.count()
        if actual_score != evidence["score"]:
            raise CommandError(f"published score differs: {actual_score} != {evidence['score']}")
        if actual_count != evidence["revision_count"]:
            raise CommandError(f"revision count differs: {actual_count} != {evidence['revision_count']}")
        source_file = Path(source_media_root) / evidence["photo"]
        restored_file = Path(settings.MEDIA_ROOT) / evidence["photo"]
        if not source_file.is_file():
            raise CommandError("source media file is missing")
        if not restored_file.is_file():
            raise CommandError("restored media file is missing")
        source_hash = self.sha256(source_file)
        restored_hash = self.sha256(restored_file)
        if source_hash != restored_hash:
            raise CommandError("restored media SHA-256 differs from source")
        self.stdout.write(
            json.dumps(
                {
                    "database": connection.settings_dict["NAME"],
                    "vendor": connection.vendor,
                    "match_slug": match.slug,
                    "published_score": actual_score,
                    "revision_count": actual_count,
                    "photo": evidence["photo"],
                    "source_sha256": source_hash,
                    "restored_sha256": restored_hash,
                    "verified_read_only": True,
                },
                ensure_ascii=False,
            )
        )

    def create_fixture(self):
        suffix = timezone.now().strftime("%H%M%S%f")
        editor = User.objects.create_user(f"qa_editor_{suffix}")
        home = Team.objects.create(name=f"QA Home {suffix}", is_avg=True)
        away = Team.objects.create(name=f"QA Away {suffix}")
        venue = Venue.objects.create(name=f"QA Venue {suffix}", address="Local QA address")
        player = Player.objects.create(name=f"QA Player {suffix}")
        player.photo.save("qa-photo.txt", ContentFile(b"AVG QA media restore evidence"), save=True)
        match = Match.objects.create(
            slug=f"qa-concurrent-{suffix}",
            home_team=home,
            away_team=away,
            venue=venue,
            starts_at=timezone.now() + timedelta(days=1),
        )
        initial_version = match.version
        barrier = threading.Barrier(2)
        outcomes = []
        lock = threading.Lock()

        def save(rows):
            close_old_connections()
            local_match = Match.objects.get(pk=match.pk)
            try:
                barrier.wait(timeout=10)
                revision = create_revision(local_match, rows, editor, initial_version)
                result = ("saved", revision.pk)
            except Exception as exc:  # the exact database/domain outcome is evidence
                result = (exc.__class__.__name__, str(exc))
            finally:
                close_old_connections()
            with lock:
                outcomes.append(result)

        first = threading.Thread(target=save, args=([[25, 20], [25, 21], [25, 22]],))
        second = threading.Thread(target=save, args=([[25, 17], [25, 18], [25, 19]],))
        first.start()
        second.start()
        first.join(15)
        second.join(15)
        if first.is_alive() or second.is_alive():
            raise CommandError("Concurrent revision test timed out.")
        saved = [item for item in outcomes if item[0] == "saved"]
        if len(saved) != 1:
            raise CommandError(f"Expected one saved revision, got {outcomes!r}")
        revision = Match.objects.get(pk=match.pk).revisions.get(pk=saved[0][1])
        published = publish_revision(revision, Match.objects.get(pk=match.pk).version)
        published.refresh_from_db()
        photo_file = Path(settings.MEDIA_ROOT) / player.photo.name
        payload = {
            "database": connection.settings_dict["NAME"],
            "vendor": connection.vendor,
            "match_slug": published.slug,
            "revision": revision.number,
            "score": f"{revision.computed_home_sets}-{revision.computed_away_sets}",
            "revision_count": published.revisions.count(),
            "outcomes": outcomes,
            "photo": player.photo.name,
            "photo_sha256": self.sha256(photo_file),
        }
        self.stdout.write(json.dumps(payload, ensure_ascii=False))
