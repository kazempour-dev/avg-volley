"""Management panel. Every view names the roles allowed to use it."""
import logging

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db.models import ProtectedError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_http_methods, require_POST

from ..forms.panel import ClubSettingsForm, MatchForm, ScoreForm
from ..models import AuditLog, ClubSettings, ContactRequest, Match, MatchRevision, MembershipApplication
from ..origins import public_url
from ..panel import RESOURCES
from ..permissions import ANY_MANAGER, CLUB_MANAGERS, CONTENT_EDITORS, SPORT_EDITORS, has_role, role_required
from ..selectors import next_match
from ..services import create_fixture, create_revision, publish_revision, record, update_fixture
from ..services.league import sync_from_league

PER_PAGE = 25
logger = logging.getLogger(__name__)


def _matches():
    return Match.objects.select_related("home_team", "away_team", "venue", "published_revision").prefetch_related("sets")


# --- Overview ---------------------------------------------------------------

@role_required(ANY_MANAGER)
def overview(request):
    sports = has_role(request.user, SPORT_EDITORS)
    return render(request, "club/panel/overview.html", {
        "next_match": next_match(),
        "can_edit_sport": sports,
        "awaiting_score": Match.objects.none() if not sports else _matches().filter(
            status=Match.Status.SCHEDULED, starts_at__lt=timezone.now()).order_by("-starts_at")[:5],
        "unpublished": Match.objects.none() if not sports else _matches().filter(published=False).order_by("starts_at")[:5],
        "open_requests": ContactRequest.objects.filter(handled=False).count() if sports else 0,
        "open_applications": MembershipApplication.objects.filter(handled=False).count()
        if has_role(request.user, CLUB_MANAGERS) else 0,
        "history": AuditLog.objects.select_related("actor")[:8] if sports else [],
        "resources": [resource for resource in RESOURCES.values() if has_role(request.user, resource.roles)],
    })


@role_required(ANY_MANAGER)
def guide(request):
    return render(request, "club/panel/help.html")


# --- Matches ----------------------------------------------------------------

@role_required(SPORT_EDITORS)
def matches(request):
    page = Paginator(_matches().order_by("-starts_at"), PER_PAGE).get_page(request.GET.get("page"))
    return render(request, "club/panel/matches.html", {"matches": page, "public_origin": public_url(request, "")})


@role_required(SPORT_EDITORS)
@require_POST
def match_sync(request):
    """Fetch new dates and halls from the Swiss Volley calendar now."""
    try:
        report = sync_from_league()
    except (OSError, ValueError):
        logger.exception("Swiss Volley calendar not available")
        messages.error(request, _("The Swiss Volley calendar cannot be reached. Nothing was changed."))
    else:
        record(request.user, "match.sync", f"{len(report.changes)} changes")
        messages.success(request, f"{_("Swiss Volley calendar checked. Changes:")} {len(report.changes)}")
        for line in report.notices:
            messages.warning(request, line)
    return redirect("dashboard-matches")


@role_required(SPORT_EDITORS)
@require_http_methods(["GET", "POST"])
def match_create(request):
    form = MatchForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        create_fixture(form.save(commit=False), request.user)
        messages.success(request, _("Match saved."))
        return redirect("dashboard-matches")
    return render(request, "club/panel/form.html", {
        "form": form, "heading": _("New match"), "back_url": reverse("dashboard-matches"),
    })


@role_required(SPORT_EDITORS)
@require_http_methods(["GET", "POST"])
def match_edit(request, pk):
    match = get_object_or_404(_matches(), pk=pk)
    form = MatchForm(request.POST or None, instance=match)
    if request.method == "POST" and form.is_valid():
        try:
            update_fixture(pk, form.cleaned_data, request.user, form.cleaned_data["version"])
        except ValidationError as error:
            form.add_error(None, error)
        else:
            messages.success(request, _("Match saved."))
            return redirect("dashboard-matches")
    return render(request, "club/panel/form.html", {
        "form": form, "heading": _("Edit match"), "subject": str(get_object_or_404(_matches(), pk=pk)),
        "back_url": reverse("dashboard-matches"),
    })


@role_required(SPORT_EDITORS)
@require_http_methods(["GET", "POST"])
def match_score(request, pk):
    match = get_object_or_404(_matches(), pk=pk)
    form = ScoreForm(request.POST or None, initial=ScoreForm.initial_from(match))
    if request.method == "POST" and form.is_valid():
        try:
            revision = create_revision(match, form.rows(), request.user, form.cleaned_data["version"])
        except ValidationError as error:
            form.add_error(None, error)
        else:
            return redirect("dashboard-preview", pk=match.pk, revision=revision.number)
    return render(request, "club/panel/score.html", {"form": form, "match": match})


@role_required(ANY_MANAGER)
@require_http_methods(["GET", "POST"])
def match_preview(request, pk, revision):
    draft = get_object_or_404(
        MatchRevision.objects.select_related("match__home_team", "match__away_team"), match=pk, number=revision
    )
    can_publish = has_role(request.user, SPORT_EDITORS)
    if request.method == "POST":
        if not can_publish:
            raise PermissionDenied
        version = request.POST.get("version", "")
        try:
            publish_revision(draft, int(version) if version.isdigit() else -1, request.user)
        except ValidationError as error:
            messages.error(request, " ".join(error.messages))
        else:
            messages.success(request, _("The result is now public."))
        return redirect("dashboard-preview", pk=pk, revision=revision)
    match = get_object_or_404(_matches(), pk=pk)
    return render(request, "club/panel/preview.html", {
        "match": match, "draft": draft, "can_publish": can_publish, "assets": draft.media_assets.all(),
        "is_live": match.published_revision_id == draft.pk,
        "public_url": public_url(request, match.get_absolute_url()),
    })


# --- Generic resources ------------------------------------------------------

def _resource_or_404(request, kind):
    resource = RESOURCES.get(kind)
    if resource is None:
        raise Http404
    if not has_role(request.user, resource.roles):
        raise PermissionDenied
    return resource


@role_required(ANY_MANAGER)
def resource_list(request, kind):
    resource = _resource_or_404(request, kind)
    page = Paginator(resource.queryset(), PER_PAGE).get_page(request.GET.get("page"))
    rows = [{
        "item": item, "summary": resource.summary(item),
        "hidden": bool(resource.public_flag) and not getattr(item, resource.public_flag),
    } for item in page]
    return render(request, "club/panel/resource_list.html", {"resource": resource, "rows": rows, "page": page})


@role_required(ANY_MANAGER)
@require_http_methods(["GET", "POST"])
def resource_edit(request, kind, pk=None):
    resource = _resource_or_404(request, kind)
    item = get_object_or_404(resource.model, pk=pk) if pk else None
    subject = str(item) if item else ""
    form = resource.form(request.POST or None, request.FILES or None, instance=item)
    if request.method == "POST" and form.is_valid():
        saved = form.save()
        record(request.user, f"{kind}.{'update' if item else 'create'}", resource.audit_name(saved))
        messages.success(request, _("Saved."))
        return redirect(resource.list_url)
    return render(request, "club/panel/form.html", {
        "form": form, "heading": _("Edit") if item else resource.add_label, "subject": subject,
        "back_url": resource.list_url,
        "delete_url": reverse("dashboard-resource-delete", kwargs={"kind": kind, "pk": pk}) if pk else None,
    })


@role_required(ANY_MANAGER)
@require_http_methods(["GET", "POST"])
def resource_delete(request, kind, pk):
    resource = _resource_or_404(request, kind)
    item = get_object_or_404(resource.model, pk=pk)
    if request.method == "POST":
        name = resource.audit_name(item)
        try:
            item.delete()
        except ProtectedError:
            messages.error(request, _("This is still used by a match or a training session, so it cannot be deleted."))
        else:
            record(request.user, f"{kind}.delete", name)
            messages.success(request, _("Deleted."))
        return redirect(resource.list_url)
    return render(request, "club/panel/confirm_delete.html", {"item": item, "back_url": resource.list_url})


# --- Club profile and inbox -------------------------------------------------

@role_required(CONTENT_EDITORS)
@require_http_methods(["GET", "POST"])
def club_edit(request):
    club, _created = ClubSettings.objects.get_or_create(pk=1)
    form = ClubSettingsForm(request.POST or None, request.FILES or None, instance=club)
    if request.method == "POST" and form.is_valid():
        form.save()
        record(request.user, "club.update")
        messages.success(request, _("Saved."))
        return redirect("dashboard-club-edit")
    return render(request, "club/panel/form.html", {"form": form, "heading": _("Club profile")})


@role_required(SPORT_EDITORS)
def inbox(request):
    page = Paginator(ContactRequest.objects.all(), PER_PAGE).get_page(request.GET.get("page"))
    return render(request, "club/panel/inbox.html", {"page": page})


@role_required(SPORT_EDITORS)
@require_POST
def inbox_toggle(request, pk):
    contact = get_object_or_404(ContactRequest, pk=pk)
    contact.handled = not contact.handled
    contact.handled_at = timezone.now() if contact.handled else None
    contact.save(update_fields=["handled", "handled_at"])
    return redirect("dashboard-inbox")
