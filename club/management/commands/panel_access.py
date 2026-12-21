from django.conf import settings
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.utils import translation

from club.permissions import ADMINISTRATOR, ANY_MANAGER
from club.services.accounts import create_account, issue_access, set_role


class Command(BaseCommand):
    help = "Create or recover a panel account and print its one-time link (valid for three days)."

    def add_arguments(self, parser):
        parser.add_argument("username")
        parser.add_argument("--role", choices=sorted(ANY_MANAGER | {ADMINISTRATOR}), help="needed for a new account")
        parser.add_argument("--language", choices=[code for code, _name in settings.LANGUAGES], default="fr")

    def handle(self, *args, username, role, language, **options):
        user = User.objects.filter(username=username).first()
        if user is None:
            if not role:
                raise CommandError(f"There is no account {username}. To create it, add --role.")
            user = create_account(username, role)
        elif role:
            set_role(user, role)
        with translation.override(language):
            path = issue_access(user)
        scheme = "http" if settings.DEBUG else "https"
        self.stdout.write(f"{scheme}://{settings.PANEL_HOSTS[0]}{path}")
