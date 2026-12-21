from datetime import timedelta
import hashlib
import secrets
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required, user_passes_test
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db.models import Q
from django.http import FileResponse, Http404, HttpResponse
from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import get_language
from django.views.decorators.http import require_http_methods
from django.views.decorators.http import require_POST
from django.conf import settings
from django_otp import login as otp_login
from django_otp.plugins.otp_totp.models import TOTPDevice
from urllib.parse import urlsplit, urlunsplit
from .dashboard_forms import ClubSettingsForm, ClubStoryForm, MatchCreateForm, MediaAssetForm, ScoreForm, SeasonForm, PlayerForm, MembershipForm, SponsorForm, TeamForm, VenueForm
from .forms import ContactRequestForm
from .models import ClubSettings, ClubStory, Match, MatchRevision, Season, Player, Membership, Sponsor, Team, Venue, MediaAsset, MfaRecoveryCode
from .services import create_revision, publish_revision
from .presentation import status_label

UI_COPY = {
    "fr": {"draft": "BROUILLON PRIVÉ", "guide": "Saisissez 3 à 5 sets complets. Un set normal demande 25 points et deux points d'écart; le cinquième demande 15 points.", "save": "Enregistrer le brouillon et prévisualiser", "preview": "Prévisualisation", "publish": "Publier le résultat", "published": "Résultat publié.", "invalid": "Résultat invalide.", "players": "Joueurs", "seasons": "Saisons", "add_player": "Ajouter un joueur", "add_season": "Ajouter une saison", "membership": "Ajouter à l'effectif", "roster": "Effectif"},
    "en": {"draft": "PRIVATE DRAFT", "guide": "Enter 3 to 5 complete sets. A regular set requires 25 points and a two-point lead; the fifth requires 15.", "save": "Save draft and preview", "preview": "Preview", "publish": "Publish result", "published": "Result published.", "invalid": "Invalid result.", "players": "Players", "seasons": "Seasons", "add_player": "Add player", "add_season": "Add season", "membership": "Add to roster", "roster": "Roster"},
    "de": {"draft": "PRIVATER ENTWURF", "guide": "Geben Sie 3 bis 5 vollständige Sätze ein. Reguläre Sätze benötigen 25 Punkte und zwei Punkte Vorsprung; der fünfte 15.", "save": "Entwurf speichern und Vorschau öffnen", "preview": "Vorschau", "publish": "Ergebnis veröffentlichen", "published": "Ergebnis veröffentlicht.", "invalid": "Ungültiges Ergebnis.", "players": "Spieler", "seasons": "Saisons", "add_player": "Spieler hinzufügen", "add_season": "Saison hinzufügen", "membership": "Zum Kader hinzufügen", "roster": "Kader"},
    "fa": {"draft": "پیش‌نویس خصوصی", "guide": "۳ تا ۵ ست کامل وارد کنید. ست عادی به ۲۵ امتیاز و دو امتیاز اختلاف نیاز دارد؛ ست پنجم به ۱۵ امتیاز.", "save": "ذخیرهٔ پیش‌نویس و پیش‌نمایش", "preview": "پیش‌نمایش", "publish": "انتشار نتیجه", "published": "نتیجه منتشر شد.", "invalid": "نتیجه نامعتبر است.", "players": "بازیکنان", "seasons": "فصل‌ها", "add_player": "افزودن بازیکن", "add_season": "افزودن فصل", "membership": "افزودن به فهرست", "roster": "فهرست بازیکنان"},
}

def ui_copy():
    return UI_COPY.get(get_language(), UI_COPY["fr"])

PANEL_COPY = {
    "fr": {"title": "Gestion", "help": "Guide de gestion", "score": "Saisir le résultat", "photo": "Modifier la photo d’un joueur", "team": "Modifier l’équipe", "venue": "Adresse et carte de la salle", "view": "Voir sur le site", "saved": "Enregistré."},
    "en": {"title": "Management", "help": "Management guide", "score": "Enter a match result", "photo": "Change a player photo", "team": "Edit team", "venue": "Venue address and map", "view": "View on website", "saved": "Saved."},
    "de": {"title": "Verwaltung", "help": "Verwaltungshilfe", "score": "Spielergebnis eintragen", "photo": "Spielerfoto ändern", "team": "Team bearbeiten", "venue": "Hallenadresse und Karte", "view": "Auf Website ansehen", "saved": "Gespeichert."},
    "fa": {"title": "مدیریت", "help": "راهنمای مدیریت", "score": "ثبت نتیجهٔ بازی", "photo": "تغییر عکس بازیکن", "team": "ویرایش اطلاعات تیم", "venue": "آدرس و نقشهٔ سالن", "view": "دیدن در سایت", "saved": "ذخیره شد."},
}

def panel_copy():
    return PANEL_COPY.get(get_language(), PANEL_COPY["fr"])

def context_base():
    return {"club": ClubSettings.objects.first() or ClubSettings()}


def public_url(request, path):
    """Point managers to the separately hosted public surface."""
    host = settings.PUBLIC_HOSTS[0]
    port = request.get_port()
    suffix = "" if port in ("80", "443") else f":{port}"
    return f"{request.scheme}://{host}{suffix}{path}"


@require_POST
def switch_language(request):
    """Change locale using the visible selector while retaining the resource.

    Django's stock set_language stores the cookie but cannot translate this
    project's default-language-without-prefix route after another locale has
    been selected.  Normalising one path here keeps the match/dashboard id and
    query string stable for each of the four supported languages.
    """
    language = request.POST.get("language")
    supported = {code for code, _ in settings.LANGUAGES}
    if language not in supported:
        language = settings.LANGUAGE_CODE
    requested = urlsplit(request.POST.get("next") or "/")
    path = requested.path if requested.path.startswith("/") else "/"
    bits = path.lstrip("/").split("/", 1)
    if bits[0] in supported:
        path = "/" + (bits[1] if len(bits) > 1 else "")
    if language != settings.LANGUAGE_CODE:
        path = f"/{language}{path}"
    response = HttpResponseRedirect(urlunsplit(("", "", path, requested.query, "")))
    response.set_cookie(settings.LANGUAGE_COOKIE_NAME, language)
    return response

def home(request):
    qs = Match.objects.filter(published=True).select_related("home_team", "away_team", "venue")
    context = context_base()
    return render(request, "club/home_status.html", {**context, "intro": context["club"].introduction(get_language()), "stories": ClubStory.objects.filter(published=True).order_by("-updated_at")[:3], "sponsors": Sponsor.objects.filter(is_public=True), "next_match": qs.filter(starts_at__gte=timezone.now()).first(), "latest": qs.filter(status=Match.Status.FINISHED).order_by("-starts_at").first()})

def match_list(request):
    matches = Match.objects.filter(published=True).select_related("home_team", "away_team", "venue")
    status = request.GET.get("status")
    if status: matches = matches.filter(status=status)
    return render(request, "club/match_list.html", {**context_base(), "matches": matches, "selected": status})

def match_detail(request, slug):
    match = get_object_or_404(Match.objects.select_related("home_team", "away_team", "venue").prefetch_related("sets"), slug=slug, published=True)
    revision = match.published_revision
    assets = MediaAsset.objects.filter(is_public=True).filter(Q(revision__isnull=True) | Q(revision=revision, revision__is_published=True))
    return render(request, "club/match_detail_status.html", {**context_base(), "match": match, "revision": revision, "assets": assets})


def media_asset_file(request, pk):
    """Serve MediaAsset only after publication or panel-role authorisation."""
    asset = get_object_or_404(MediaAsset.objects.select_related("revision"), pk=pk)
    published = asset.is_public and (asset.revision_id is None or asset.revision.is_published)
    editor = (
        request.get_host().split(":", 1)[0].lower() in settings.PANEL_HOSTS
        and has_role(request.user, "Club manager", "Sports manager", "Media manager")
        and request.user.is_verified()
    )
    if not published and not editor:
        raise Http404("This media is private.")
    if not asset.file:
        raise Http404("No file attached.")
    return FileResponse(asset.file.open("rb"), as_attachment=False)

@require_http_methods(["GET", "POST"])
def contact(request):
    form = ContactRequestForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save(); messages.success(request, "Votre demande a été enregistrée.")
        return redirect("contact")
    return render(request, "club/contact.html", {**context_base(), "form": form})

def calendar(request, slug):
    match = get_object_or_404(Match, slug=slug, published=True)
    end = match.starts_at + timedelta(hours=2)
    text = "\r\n".join(["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//AVG//Matches//FR", "BEGIN:VEVENT", f"UID:{match.pk}@avg.local", f"DTSTART:{match.starts_at.strftime('%Y%m%dT%H%M%SZ')}", f"DTEND:{end.strftime('%Y%m%dT%H%M%SZ')}", f"SUMMARY:{match.home_team} - {match.away_team}", f"LOCATION:{match.venue.name}, {match.venue.address}", "END:VEVENT", "END:VCALENDAR"])
    response = HttpResponse(text, content_type="text/calendar; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="avg-{match.slug}.ics"'
    return response

def poster(request, slug, kind):
    match = get_object_or_404(Match, slug=slug, published=True)
    if kind not in ("invitation", "result"): raise Http404
    from io import BytesIO
    from pathlib import Path
    from PIL import Image, ImageDraw, ImageFont, PngImagePlugin
    try:
        import arabic_reshaper
        from bidi.algorithm import get_display
    except ImportError:
        arabic_reshaper = None
    language = getattr(request, "LANGUAGE_CODE", "fr")
    def display(value):
        value = str(value)
        return get_display(arabic_reshaper.reshape(value)) if arabic_reshaper and language == "fa" else value
    font_candidates = [
        Path(settings.BASE_DIR) / "static" / "club" / "fonts" / "DejaVuSans.ttf",
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("C:/Windows/Fonts/arial.ttf"),
    ]
    font_path = next((candidate for candidate in font_candidates if candidate.is_file()), None)
    if font_path is None:
        raise RuntimeError("A Unicode-capable poster font is required (DejaVu Sans or Arial).")
    def font(size): return ImageFont.truetype(font_path, size)
    image = Image.new("RGB", (1080, 1920), "#13253B"); draw = ImageDraw.Draw(image)
    draw.text((85,110), "AVG", fill="#D9EF70", font=font(64)); draw.text((85,205), "AFGHAN VOLLEYBALL GENÈVE", fill="white", font=font(28))
    label = "RÉSULTAT" if kind == "result" else "MATCH"
    labels = {
        "fr": ("RÉSULTAT", "MATCH"), "en": ("RESULT", "MATCH"),
        "de": ("ERGEBNIS", "SPIEL"), "fa": ("نتیجه", "مسابقه"),
    }
    label = labels.get(language, labels["fr"])[0 if kind == "result" else 1]
    draw.text((85,570), display(label), fill="#D9EF70", font=font(42))
    draw.text((85,625), display(status_label(match.status, language)), fill="white", font=font(30))
    team_text = f"{display(match.home_team)}\n{display(match.away_team)}"
    # A long visiting-team name must remain inside the 1080 px poster.
    team_size = 67
    while team_size > 28 and draw.multiline_textbbox((0, 0), team_text, font=font(team_size), spacing=35)[2] > 900:
        team_size -= 1
    draw.multiline_text((85,680), team_text, fill="white", font=font(team_size), spacing=35)
    score = f"{revision.computed_home_sets} – {revision.computed_away_sets}" if kind == "result" and (revision := match.published_revision) else "VS"
    draw.text((85,1120), score, fill="#D9EF70", font=font(120))
    draw.multiline_text((85,1510), f"{match.starts_at:%d.%m.%Y · %H:%M}\n{display(match.venue.name)}\n{display(match.venue.address)}", fill="white", font=font(35), spacing=22)
    # Metadata is deliberately included so the downloadable asset can be
    # checked against the published revision without relying on OCR.
    metadata = PngImagePlugin.PngInfo()
    metadata.add_text("avg_match", str(match.pk))
    metadata.add_text("avg_kind", kind)
    metadata.add_text("avg_status", match.status)
    metadata.add_text("avg_status_label", status_label(match.status, language))
    metadata.add_text("avg_score", score)
    metadata.add_text("avg_revision", str(revision.number if kind == "result" and match.published_revision else 0))
    stream = BytesIO(); image.save(stream, "PNG", pnginfo=metadata)
    response = HttpResponse(stream.getvalue(), content_type="image/png")
    response["Content-Disposition"] = f'attachment; filename="{match.slug}-{kind}-{request.LANGUAGE_CODE}.png"'
    return response

def has_role(user, *names): return user.is_authenticated and (user.is_superuser or user.groups.filter(name__in=names).exists())


def _recovery_digest(value):
    return hashlib.sha256(value.strip().upper().encode("utf-8")).hexdigest()


def _new_recovery_codes(user):
    MfaRecoveryCode.objects.filter(user=user, used_at__isnull=True).delete()
    codes = [secrets.token_urlsafe(9).upper() for _ in range(8)]
    MfaRecoveryCode.objects.bulk_create([MfaRecoveryCode(user=user, digest=_recovery_digest(code)) for code in codes])
    return codes

def dashboard_login(request):
    if request.user.is_authenticated: return redirect("dashboard")
    error = None
    if request.method == "POST":
        user = authenticate(request, username=request.POST.get("username"), password=request.POST.get("password"))
        if user and user.is_active:
            login(request, user)
            return redirect("dashboard-two-factor")
        error = "Invalid credentials."
    return render(request, "club/dashboard_login.html", {"error": error})


@login_required
@require_http_methods(["GET", "POST"])
def dashboard_two_factor(request):
    device = TOTPDevice.objects.filter(user=request.user, confirmed=True).first()
    setup = device is None
    if setup:
        device, _ = TOTPDevice.objects.get_or_create(user=request.user, confirmed=False, defaults={"name": "Panel authenticator"})
    error = None
    if request.method == "POST":
        token = request.POST.get("token", "").replace(" ", "")
        if device.verify_token(token):
            if setup:
                device.confirmed = True
                device.save(update_fields=["confirmed"])
                request.session["new_recovery_codes"] = _new_recovery_codes(request.user)
            otp_login(request, device)
            return redirect("dashboard-recovery-codes" if setup else "dashboard")
        error = "Invalid verification code."
    return render(request, "club/dashboard_two_factor.html", {"device": device, "setup": setup, "error": error})


@login_required
def dashboard_recovery_codes(request):
    codes = request.session.pop("new_recovery_codes", None)
    if not codes:
        return redirect("dashboard")
    return render(request, "club/dashboard_recovery_codes.html", {"codes": codes})


@require_http_methods(["GET", "POST"])
def dashboard_recover(request):
    error = None
    if request.method == "POST":
        user = authenticate(request, username=request.POST.get("username"), password=request.POST.get("password"))
        code = request.POST.get("recovery_code", "")
        device = TOTPDevice.objects.filter(user=user, confirmed=True).first() if user else None
        # A recovery code replaces the OTP factor, not the account password.
        # Conditional UPDATE ensures simultaneous requests cannot reuse it.
        used = MfaRecoveryCode.objects.filter(user=user, digest=_recovery_digest(code), used_at__isnull=True).update(used_at=timezone.now()) if user and device else 0
        if used == 1:
            login(request, user); otp_login(request, device)
            messages.success(request, "Recovery code accepted. Set up a replacement code in your authenticator.")
            return redirect("dashboard")
        error = "Recovery code not accepted."
    return render(request, "club/dashboard_recover.html", {"error": error})

@login_required
def dashboard(request):
    if not has_role(request.user, "Club manager", "Sports manager", "Media manager"): return HttpResponse("Forbidden", status=403)
    return render(request, "club/dashboard_home.html", {**context_base(), "matches": Match.objects.order_by("-starts_at")[:20], "avg_team": Team.objects.filter(is_avg=True).first(), "venue": Venue.objects.first(), "panel": panel_copy(), "can_edit": has_role(request.user, "Club manager", "Sports manager")})


@login_required
@require_http_methods(["GET", "POST"])
def dashboard_club_edit(request):
    if not has_role(request.user, "Club manager", "Media manager"):
        return HttpResponse("Forbidden", status=403)
    club, _ = ClubSettings.objects.get_or_create(pk=1)
    form = ClubSettingsForm(request.POST or None, request.FILES or None, instance=club)
    if request.method == "POST" and form.is_valid():
        club = form.save()
        messages.success(request, f"{club.name} saved. Public profile changes are visible immediately.")
        return redirect(f"{reverse('dashboard-club-edit')}?saved=1")
    return render(request, "club/dashboard_club_edit.html", {
        **context_base(), "form": form, "club": club, "saved": request.GET.get("saved") == "1",
        "public_view_url": public_url(request, reverse("home")),
    })


@login_required
@require_http_methods(["GET", "POST"])
def dashboard_content(request, kind):
    if not has_role(request.user, "Club manager", "Media manager"):
        return HttpResponse("Forbidden", status=403)
    choices = {
        "stories": (ClubStory, ClubStoryForm, "Club stories"),
        "media": (MediaAsset, MediaAssetForm, "Media library"),
        "sponsors": (Sponsor, SponsorForm, "Sponsors"),
    }
    if kind not in choices:
        raise Http404
    model, form_type, heading = choices[kind]
    form = form_type(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        item = form.save()
        messages.success(request, f"{item} saved.")
        return redirect(f"dashboard-{kind}")
    return render(request, "club/dashboard_content.html", {**context_base(), "form": form, "heading": heading, "items": model.objects.order_by("-pk")[:30], "kind": kind})

@login_required
def dashboard_create_match(request):
    if not has_role(request.user, "Club manager", "Sports manager"): return HttpResponse("Forbidden", status=403)
    form = MatchCreateForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        match = form.save(); messages.success(request, "Match draft created."); return redirect("dashboard-score", pk=match.pk)
    return render(request, "club/dashboard_form.html", {**context_base(), "form": form, "heading": "Create match"})

@login_required
def dashboard_score(request, pk):
    if not has_role(request.user, "Club manager", "Sports manager"): return HttpResponse("Forbidden", status=403)
    match = get_object_or_404(Match.objects.select_related("home_team", "away_team"), pk=pk)
    copy = ui_copy()
    form = ScoreForm(request.POST or None, initial={"version":match.version}, language=get_language())
    revision = None
    if request.method == "POST" and form.is_valid():
        try:
            revision = create_revision(match, form.rows(), request.user, form.cleaned_data["version"])
            messages.success(request, copy["preview"]); return redirect("dashboard-preview", pk=match.pk, revision=revision.number)
        except (ValidationError, ValueError) as error: form.add_error(None, error)
    return render(request, "club/dashboard_score_v2.html", {**context_base(), "form":form,"match":match, "ui": copy})

@login_required
def dashboard_preview(request, pk, revision):
    if not has_role(request.user, "Club manager", "Sports manager", "Media manager"): return HttpResponse("Forbidden", status=403)
    match = get_object_or_404(Match, pk=pk); draft = get_object_or_404(MatchRevision, match=match, number=revision)
    if request.method == "POST":
        if not has_role(request.user, "Club manager", "Sports manager"): return HttpResponse("Forbidden", status=403)
        try:
            publish_revision(draft, int(request.POST["version"])); messages.success(request, ui_copy()["published"]); return redirect(public_url(request, match.get_absolute_url()))
        except (ValidationError, ValueError) as error: messages.error(request, error)
    return render(request, "club/dashboard_preview_v2.html", {**context_base(), "match":match,"draft":draft, "ui": ui_copy(), "assets": draft.media_assets.all()})


@login_required
def dashboard_roster(request):
    if not has_role(request.user, "Club manager", "Sports manager"): return HttpResponse("Forbidden", status=403)
    return render(request, "club/dashboard_roster_edit.html", {**context_base(), "ui": ui_copy(), "seasons": Season.objects.order_by("-starts_on"), "players": Player.objects.order_by("name"), "memberships": Membership.objects.select_related("player", "team", "season").order_by("-season__starts_on", "team__name", "number")})


@login_required
@require_http_methods(["GET", "POST"])
def dashboard_season_new(request):
    if not has_role(request.user, "Club manager", "Sports manager"): return HttpResponse("Forbidden", status=403)
    form = SeasonForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save(); return redirect("dashboard-roster")
    return render(request, "club/dashboard_form_rich.html", {**context_base(), "form": form, "heading": ui_copy()["add_season"]})


@login_required
@require_http_methods(["GET", "POST"])
def dashboard_player_new(request):
    if not has_role(request.user, "Club manager", "Sports manager"): return HttpResponse("Forbidden", status=403)
    form = PlayerForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        form.save(); return redirect("dashboard-roster")
    return render(request, "club/dashboard_form_rich.html", {**context_base(), "form": form, "heading": ui_copy()["add_player"]})


@login_required
@require_http_methods(["GET", "POST"])
def dashboard_player_edit(request, pk):
    if not has_role(request.user, "Club manager", "Sports manager"): return HttpResponse("Forbidden", status=403)
    player = get_object_or_404(Player, pk=pk)
    form = PlayerForm(request.POST or None, request.FILES or None, instance=player)
    if request.method == "POST" and form.is_valid():
        form.save(); return redirect(f"{reverse('dashboard-player-edit', kwargs={'pk': player.pk})}?saved=1")
    return render(request, "club/dashboard_player_edit.html", {**context_base(), "form": form, "heading": f"Edit {player.name}", "current_photo": player.photo, "saved": request.GET.get("saved") == "1", "public_view_url": public_url(request, reverse("public-roster"))})


@login_required
@require_http_methods(["GET", "POST"])
def dashboard_team_edit(request):
    if not has_role(request.user, "Club manager", "Sports manager"): return HttpResponse("Forbidden", status=403)
    team = get_object_or_404(Team, is_avg=True)
    form = TeamForm(request.POST or None, instance=team)
    if request.method == "POST" and form.is_valid():
        form.save(); messages.success(request, panel_copy()["saved"]); return redirect("dashboard")
    return render(request, "club/dashboard_form_rich.html", {**context_base(), "form": form, "heading": "Edit team"})


@login_required
@require_http_methods(["GET", "POST"])
def dashboard_venue_edit(request):
    if not has_role(request.user, "Club manager", "Sports manager"): return HttpResponse("Forbidden", status=403)
    venue = get_object_or_404(Venue, pk=request.GET.get("venue") or Venue.objects.first().pk)
    form = VenueForm(request.POST or None, instance=venue)
    if request.method == "POST" and form.is_valid():
        form.save(); messages.success(request, panel_copy()["saved"]); return redirect("dashboard")
    return render(request, "club/dashboard_form_rich.html", {**context_base(), "form": form, "heading": "Edit venue", "check_url": venue.directions_url})


@login_required
def dashboard_help(request):
    if not has_role(request.user, "Club manager", "Sports manager", "Media manager"): return HttpResponse("Forbidden", status=403)
    return render(request, "club/dashboard_help_i18n.html", {**context_base(), "ui": ui_copy()})


@login_required
@require_http_methods(["GET", "POST"])
def dashboard_membership_new(request):
    if not has_role(request.user, "Club manager", "Sports manager"): return HttpResponse("Forbidden", status=403)
    form = MembershipForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save(); return redirect("dashboard-roster")
    return render(request, "club/dashboard_form_rich.html", {**context_base(), "form": form, "heading": ui_copy()["membership"]})


def public_roster(request):
    season = Season.objects.filter(active=True).first() or Season.objects.order_by("-starts_on").first()
    memberships = Membership.objects.none() if season is None else Membership.objects.filter(season=season).select_related("player", "team").order_by("team__name", "number")
    return render(request, "club/public_roster_photos.html", {**context_base(), "ui": ui_copy(), "season": season, "memberships": memberships})

def dashboard_logout(request): logout(request); return redirect("dashboard-login")

def sitemap(request):
    matches = Match.objects.filter(published=True)
    suffix = "" if request.get_port() in ("80", "443") else f":{request.get_port()}"
    return render(request, "club/sitemap.xml", {"matches": matches, "languages": settings.LANGUAGES, "public_origin": f"{request.scheme}://{settings.PUBLIC_HOSTS[0]}{suffix}"}, content_type="application/xml")
