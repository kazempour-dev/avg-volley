"""Panel sign-in: password, then TOTP; one-time codes when the phone is lost."""
import hashlib
import secrets

import segno
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth.views import PasswordResetConfirmView
from django.db import transaction
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_http_methods, require_POST
from django_otp import login as otp_login
from django_otp.plugins.otp_totp.models import TOTPDevice

from ..models import MfaRecoveryCode
from ..permissions import ANY_MANAGER, role_required
from ..services import record

RECOVERY_CODES = 8


def _digest(value):
    return hashlib.sha256(value.strip().upper().encode()).hexdigest()


def _new_recovery_codes(user):
    MfaRecoveryCode.objects.filter(user=user, used_at__isnull=True).delete()
    codes = [secrets.token_urlsafe(9).upper() for _index in range(RECOVERY_CODES)]
    MfaRecoveryCode.objects.bulk_create([MfaRecoveryCode(user=user, digest=_digest(code)) for code in codes])
    return codes


def _password_user(request):
    return authenticate(request, username=request.POST.get("username"), password=request.POST.get("password"))


@require_http_methods(["GET", "POST"])
def sign_in(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    error = None
    if request.method == "POST":
        user = _password_user(request)
        if user:
            login(request, user)
            return redirect("dashboard-two-factor")
        error = _("Wrong username or password.")
    return render(request, "club/panel/login.html", {"error": error})


@login_required
@require_http_methods(["GET", "POST"])
def two_factor(request):
    device = TOTPDevice.objects.filter(user=request.user, confirmed=True).first()
    setup = device is None
    if setup:
        device, _created = TOTPDevice.objects.get_or_create(
            user=request.user, confirmed=False, defaults={"name": "Panel authenticator"}
        )
    error = None
    if request.method == "POST":
        if device.verify_token(request.POST.get("token", "").replace(" ", "")):
            if setup:
                device.confirmed = True
                device.save(update_fields=["confirmed"])
                request.session["new_recovery_codes"] = _new_recovery_codes(request.user)
                record(request.user, "account.two_factor_setup")
            otp_login(request, device)
            return redirect("dashboard-recovery-codes" if setup else "dashboard")
        error = _("This code is not valid. Wait for the next one and try again.")
    qr_code = segno.make(device.config_url).svg_data_uri(scale=5, border=3, light="#fff") if setup else None
    return render(request, "club/panel/two_factor.html", {
        "device": device, "setup": setup, "error": error, "qr_code": qr_code,
    })


@login_required
def recovery_codes(request):
    codes = request.session.pop("new_recovery_codes", None)
    if not codes:
        return redirect("dashboard")
    return render(request, "club/panel/recovery_codes.html", {"codes": codes})


@require_http_methods(["GET", "POST"])
def recover(request):
    """Password plus a one-time code replaces a lost authenticator."""
    error = None
    if request.method == "POST":
        user = _password_user(request)
        if user and _consume_code(user, request.POST.get("recovery_code", "")):
            login(request, user)
            record(user, "account.recovered")
            messages.success(request, _("Code accepted. Now connect your new authenticator app."))
            return redirect("dashboard-two-factor")
        error = _("These details were not accepted.")
    return render(request, "club/panel/recover.html", {"error": error})


@transaction.atomic
def _consume_code(user, code):
    # The conditional UPDATE lets only one of two simultaneous requests win.
    used = MfaRecoveryCode.objects.filter(user=user, digest=_digest(code), used_at__isnull=True).update(
        used_at=timezone.now()
    )
    if used:
        TOTPDevice.objects.filter(user=user).delete()
    return bool(used)


@require_POST
def sign_out(request):
    logout(request)
    return redirect("dashboard-login")


class AccessView(PasswordResetConfirmView):
    """The one-time link of an account: choose a password, then sign in."""

    template_name = "club/panel/access.html"
    success_url = reverse_lazy("dashboard-login")

    def form_valid(self, form):
        response = super().form_valid(form)
        logout(self.request)
        record(self.user, "account.password")
        messages.success(self.request, _("Your password is set. Now sign in with it."))
        return response


@role_required(ANY_MANAGER)
@require_http_methods(["GET", "POST"])
def my_account(request):
    form = PasswordChangeForm(request.user, request.POST or None)
    if request.method == "POST" and form.is_valid():
        update_session_auth_hash(request, form.save())
        record(request.user, "account.password")
        messages.success(request, _("Password changed. Other devices were signed out."))
        return redirect("dashboard-account")
    return render(request, "club/panel/account.html", {
        "form": form, "codes_left": MfaRecoveryCode.objects.filter(user=request.user, used_at__isnull=True).count(),
    })


@role_required(ANY_MANAGER)
@require_POST
def renew_recovery_codes(request):
    request.session["new_recovery_codes"] = _new_recovery_codes(request.user)
    record(request.user, "account.codes")
    return redirect("dashboard-recovery-codes")
