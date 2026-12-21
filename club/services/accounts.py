"""Panel accounts. Nobody types a password for somebody else: each person gets
a one-time link, chooses a password and connects an authenticator app."""
from django.contrib.auth.models import Group, User
from django.contrib.auth.tokens import default_token_generator
from django.db import transaction
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from django_otp.plugins.otp_totp.models import TOTPDevice

from ..models import MfaRecoveryCode
from ..permissions import ADMINISTRATOR, ANY_MANAGER
from .audit import record


@transaction.atomic
def set_role(user, role):
    user.is_superuser = user.is_staff = role == ADMINISTRATOR
    user.save(update_fields=["is_superuser", "is_staff"])
    user.groups.remove(*Group.objects.filter(name__in=ANY_MANAGER))
    if role != ADMINISTRATOR:
        user.groups.add(Group.objects.get_or_create(name=role)[0])


@transaction.atomic
def create_account(username, role, actor=None):
    user = User.objects.create_user(username)
    set_role(user, role)
    record(actor, "account.create", username)
    return user


@transaction.atomic
def issue_access(user, actor=None):
    """Return a one-time path. Password, phone and older links stop working now."""
    user.set_unusable_password()
    user.is_active = True
    user.save(update_fields=["password", "is_active"])
    TOTPDevice.objects.filter(user=user).delete()
    MfaRecoveryCode.objects.filter(user=user).delete()
    record(actor, "account.link", user.username)
    return reverse("dashboard-access", kwargs={
        "uidb64": urlsafe_base64_encode(force_bytes(user.pk)), "token": default_token_generator.make_token(user),
    })


@transaction.atomic
def set_active(user, active, actor=None):
    """Switching an account off also ends its open sessions."""
    user.is_active = active
    user.save(update_fields=["is_active"])
    record(actor, "account.enable" if active else "account.disable", user.username)
