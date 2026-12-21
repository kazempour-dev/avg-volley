from getpass import getpass

from django.conf import settings
from django.contrib.auth.models import Group, User
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Create/update a local manager with an explicit password; no password is embedded in source."

    def add_arguments(self, parser):
        parser.add_argument("--username", required=True)
        parser.add_argument("--role", choices=["Club manager", "Sports manager", "Media manager"], required=True)

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("Local manager creation is blocked when DEBUG=False.")
        password = getpass("Local manager password: ")
        if not password:
            raise CommandError("A non-empty password is required.")
        user, created = User.objects.get_or_create(username=options["username"], defaults={"is_staff": True})
        user.is_staff = True
        user.set_password(password)
        user.save()
        group, _ = Group.objects.get_or_create(name=options["role"])
        user.groups.add(group)
        self.stdout.write(self.style.SUCCESS(f"Local manager {'created' if created else 'updated'}: {user.username}"))
