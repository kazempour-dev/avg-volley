"""Who may use the panel. Only administrators come here."""
from django.contrib import messages
from django.contrib.auth.models import User
from django.db.models import Exists, OuterRef
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_http_methods, require_POST
from django_otp.plugins.otp_totp.models import TOTPDevice

from ..forms.accounts import AccountForm
from ..permissions import ADMINISTRATORS, role_labels, role_required
from ..services.accounts import create_account, issue_access, set_active


def _show_link(request, user):
    """Keep the link in the session, so that reloading the page never repeats it."""
    request.session["access_link"] = [user.username, request.build_absolute_uri(issue_access(user, request.user))]
    return redirect("dashboard-account-link")


@role_required(ADMINISTRATORS)
@require_http_methods(["GET", "POST"])
def account_list(request):
    form = AccountForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        return _show_link(request, create_account(**form.cleaned_data, actor=request.user))
    protected = TOTPDevice.objects.filter(user=OuterRef("pk"), confirmed=True)
    users = User.objects.annotate(protected=Exists(protected)).order_by("-is_active", "username")
    rows = [{"user": user, "roles": role_labels(user)} for user in users]
    return render(request, "club/panel/accounts.html", {"form": form, "rows": rows})


@role_required(ADMINISTRATORS)
def account_link(request):
    link = request.session.pop("access_link", None)
    if not link:
        return redirect("dashboard-accounts")
    return render(request, "club/panel/account_link.html", {"username": link[0], "link": link[1]})


@role_required(ADMINISTRATORS)
@require_POST
def account_change(request, pk):
    user = get_object_or_404(User, pk=pk)
    action = request.POST.get("action")
    if user == request.user:
        # At least one working administrator always remains.
        messages.error(request, _("You cannot change your own account here."))
    elif action == "link":
        return _show_link(request, user)
    elif action in ("enable", "disable"):
        set_active(user, action == "enable", request.user)
        messages.success(request, _("Saved."))
    else:
        raise Http404
    return redirect("dashboard-accounts")
