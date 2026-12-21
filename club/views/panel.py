"""Management panel. Every view names the roles allowed to use it."""
import logging
from urllib.parse import quote

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db.models import ProtectedError, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_http_methods, require_POST

from ..forms.panel import ClubSettingsForm, MatchForm, ScoreForm
from ..guide import topic_for, topics
from ..models import AuditLog, ClubSettings, ContactRequest, LeagueSync, Match, MatchRevision
from ..origins import public_url
from ..panel import RESOURCES, open_items
from ..permissions import ANY_MANAGER, CLUB_MANAGERS, CONTENT_EDITORS, SPORT_EDITORS, has_role, role_required
from ..selectors import current_season, finished_matches, next_match, standings
from ..services import create_fixture, create_revision, publish_revision, record, update_fixture
from ..services.league import sync_from_league

PER_PAGE = 25
logger = logging.getLogger(__name__)


def _matches():
    return Match.objects.select_related("home_team", "away_team", "venue", "published_revision").prefetch_related("sets")


# --- Overview ---------------------------------------------------------------

def _awaiting_score():
    return _matches().filter(status=Match.Status.SCHEDULED, starts_at__lt=timezone.now() - Match.DURATION)


def _league_state():
    return {"league": LeagueSync.objects.first(), "league_automatic": bool(settings.SWISS_VOLLEY_KEY)}


@role_required(ANY_MANAGER)
def overview(request):
    sports = has_role(request.user, SPORT_EDITORS)
    waiting = open_items(request.user)
    context = {
        "sports": sports, "waiting": waiting, "quick": [topic for topic in topics(request.user) if topic.quick],
        "newcomer": not AuditLog.objects.filter(actor=request.user).exclude(action__startswith="account.").exists(),
        "next_match": next_match(), "last_match": finished_matches().first(),
        "our_row": next((row for row in standings(current_season()) if row.team.is_avg), None),
    }
    if sports:
        context |= _league_state() | {
            "awaiting_score": _awaiting_score().order_by("-starts_at")[:5],
            "unpublished": _matches().filter(published=False).order_by("starts_at")[:5],
            "history": AuditLog.objects.select_related("actor")[:5],
        }
        context["all_done"] = not (context["awaiting_score"] or context["unpublished"] or any(waiting.values()))
    return render(request, "club/panel/overview.html", context)


@role_required(ANY_MANAGER)
def guide(request):
    return render(request, "club/panel/help.html", {"topics": topics(request.user)})


@role_required(CLUB_MANAGERS)
def history(request):
    page = Paginator(AuditLog.objects.select_related("actor"), PER_PAGE).get_page(request.GET.get("page"))
    return render(request, "club/panel/history.html", {"page": page})


# --- Matches ----------------------------------------------------------------

@role_required(SPORT_EDITORS)
def matches(request):
    show = request.GET.get("show", "")
    found = {
        "upcoming": _matches().filter(starts_at__gt=timezone.now()).order_by("starts_at"),
        "waiting": _awaiting_score().order_by("-starts_at"),
        "finished": _matches().filter(status=Match.Status.FINISHED).order_by("-starts_at"),
    }.get(show, _matches().order_by("-starts_at"))
    page = Paginator(found, PER_PAGE).get_page(request.GET.get("page"))
    return render(request, "club/panel/matches.html", {
        "matches": page, "show": show, "public_origin": public_url(request, ""), "topic": topic_for("matches"),
        "filters": [("", _("All matches")), ("upcoming", _("Upcoming")), ("waiting", _("Result missing")),
                    ("finished", _("Finished"))],
    } | _league_state())


@role_required(SPORT_EDITORS)
@require_POST
def match_sync(request):
    """Ask Swiss Volley now instead of waiting for the next automatic run."""
    try:
        report = sync_from_league()
    except (OSError, ValueError):
        logger.exception("Swiss Volley not available")
        messages.error(request, _("Swiss Volley cannot be reached. Nothing was changed."))
    else:
        record(request.user, "match.sync", f"{len(report.changes)} changes")
        messages.success(request, f"{_("Swiss Volley checked. Changes:")} {len(report.changes)}")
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
        "form": form, "heading": _("New match"), "back_url": reverse("dashboard-matches"), "topic": topic_for("match-new"),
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
        "back_url": reverse("dashboard-matches"), "topic": topic_for("match-edit"),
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
    return render(request, "club/panel/score.html", {"form": form, "match": match, "topic": topic_for("score")})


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
    query = request.GET.get("q", "").strip()[:80]
    found = resource.queryset()
    if query:
        found = found.filter(Q.create([(f"{name}__icontains", query) for name in resource.search], connector=Q.OR))
    page = Paginator(found, PER_PAGE).get_page(request.GET.get("page"))
    rows = [{
        "item": item, "summary": resource.summary(item),
        "hidden": bool(resource.public_flag) and not getattr(item, resource.public_flag),
    } for item in page]
    return render(request, "club/panel/resource_list.html", {
        "resource": resource, "rows": rows, "page": page, "query": query, "query_url": quote(query),
        "topic": topic_for(kind),
        "searchable": bool(query) or page.paginator.count > 8,
    })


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
        "back_url": resource.list_url, "topic": topic_for(kind),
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
    return render(request, "club/panel/form.html", {
        "form": form, "heading": _("Club profile"), "topic": topic_for("club"),
    })


@role_required(SPORT_EDITORS)
def inbox(request):
    page = Paginator(ContactRequest.objects.all(), PER_PAGE).get_page(request.GET.get("page"))
    return render(request, "club/panel/inbox.html", {"page": page, "topic": topic_for("inbox")})


@role_required(SPORT_EDITORS)
@require_POST
def inbox_toggle(request, pk):
    contact = get_object_or_404(ContactRequest, pk=pk)
    contact.handled = not contact.handled
    contact.handled_at = timezone.now() if contact.handled else None
    contact.save(update_fields=["handled", "handled_at"])
    return redirect("dashboard-inbox")
