"""Domain model of the club: fixtures, results, squad, training and content."""
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.images import get_image_dimensions
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.dates import WEEKDAYS
from django.utils.translation import get_language
from django.utils.translation import gettext_lazy as _

from .documents import placeholders


def _upload_path(folder, filename):
    """Random names keep the URL of an unpublished upload from being guessed."""
    extension = filename.rpartition(".")[2].lower()
    return f"{folder}/{uuid.uuid4().hex}.{extension}"


def story_cover_path(instance, filename):
    return _upload_path("stories", filename)


def sponsor_logo_path(instance, filename):
    return _upload_path("sponsors", filename)


def isolate_scores(text):
    """Scores such as 3-2 would be displayed reversed inside Persian text."""
    return re.sub(r"\d+[-–:]\d+", "\u2066\\g<0>\u2069", text)


def localized(instance, prefix):
    """`prefix_xx` in the visitor's language, falling back to French."""
    return isolate_scores(getattr(instance, f"{prefix}_{get_language()}", "") or getattr(instance, f"{prefix}_fr"))


class ClubSettings(models.Model):
    """Singleton (pk=1) holding the public club profile."""

    name = models.CharField(max_length=120, default="Afghan Volleyball Genève")
    short_name = models.CharField(max_length=12, default="AVG")
    primary_color = models.CharField(max_length=7, default="#006B61")
    contact_email = models.EmailField(blank=True)
    phone = models.CharField(max_length=30, blank=True)
    home_venue = models.ForeignKey("Venue", null=True, blank=True, on_delete=models.SET_NULL)
    swiss_volley_url = models.URLField(blank=True)
    instagram_url = models.URLField(blank=True)
    facebook_url = models.URLField(blank=True)
    logo = models.ImageField(upload_to="club/", blank=True)
    intro_fr = models.TextField(blank=True)
    intro_en = models.TextField(blank=True)
    intro_de = models.TextField(blank=True)
    intro_fa = models.TextField(blank=True)

    def introduction(self, language):
        """Return the editor-owned text for a language, falling back to French."""
        return getattr(self, f"intro_{language}", "") or self.intro_fr

    def __str__(self):
        return self.name


class SiteText(models.Model):
    """A short public text the club can reword in every language."""

    class Key(models.TextChoices):
        TAGLINE = "tagline", _("Tagline")
        SEASON_SUMMARY = "season_summary", _("Season summary")
        JOIN = "join", _("Invitation to join")
        SPONSOR_THANKS = "sponsor_thanks", _("Thanks to partners")

    key = models.CharField(max_length=20, choices=Key.choices, unique=True)
    text_fr = models.TextField()
    text_en = models.TextField(blank=True)
    text_de = models.TextField(blank=True)
    text_fa = models.TextField(blank=True)
    # A season summary written before the latest result is no longer shown.
    updated_on = models.DateField(auto_now=True)

    def text(self, language):
        """The text in one language, falling back to French."""
        return isolate_scores(getattr(self, f"text_{language}", "") or self.text_fr)

    def __str__(self):
        return self.get_key_display()


class Venue(models.Model):
    name = models.CharField(max_length=120)
    address = models.CharField(max_length=255)
    directions_url = models.URLField(blank=True)

    def __str__(self):
        return self.name


class Team(models.Model):
    name = models.CharField(max_length=120)
    is_avg = models.BooleanField(default=False)
    # Lets imports recognise a team after the club has renamed it.
    league_name = models.CharField(max_length=120, blank=True)
    league_id = models.PositiveIntegerField(null=True, blank=True, unique=True, editable=False)

    def __str__(self):
        return self.name


class Season(models.Model):
    name = models.CharField(max_length=40, unique=True)
    active = models.BooleanField(default=False)
    starts_on = models.DateField()
    ends_on = models.DateField()
    league = models.CharField(max_length=120, blank=True)
    standings_as_of = models.DateField(null=True, blank=True)

    def clean(self):
        if self.starts_on and self.ends_on and self.ends_on <= self.starts_on:
            raise ValidationError({"ends_on": _("The season must end after it starts.")})

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if self.active:
            Season.objects.exclude(pk=self.pk).filter(active=True).update(active=False)

    def __str__(self):
        return self.name


class Standing(models.Model):
    """One team's row in the league table of a season."""

    season = models.ForeignKey(Season, related_name="standings", on_delete=models.CASCADE)
    team = models.ForeignKey(Team, on_delete=models.CASCADE)
    rank = models.PositiveSmallIntegerField()
    played = models.PositiveSmallIntegerField()
    wins = models.PositiveSmallIntegerField()
    losses = models.PositiveSmallIntegerField()
    sets_won = models.PositiveSmallIntegerField()
    sets_lost = models.PositiveSmallIntegerField()
    points = models.PositiveSmallIntegerField()

    class Meta:
        unique_together = [("season", "team")]
        ordering = ["rank"]

    def __str__(self):
        return f"{self.rank}. {self.team}"


class Player(models.Model):
    """Nothing about a player is public before the player has agreed to it."""

    class ShowAs(models.TextChoices):
        HIDDEN = "hidden", _("Not on the site (no consent yet)")
        FIRST_NAME = "first", _("First name only")
        FULL_NAME = "full", _("Full name")

    show_as = models.CharField(max_length=6, choices=ShowAs.choices, default=ShowAs.HIDDEN)
    photo_consent = models.BooleanField(default=False)
    name = models.CharField(max_length=120)
    bio = models.TextField(blank=True)
    photo = models.ImageField(upload_to="players/", blank=True)

    @property
    def public_name(self):
        return self.name.split()[0] if self.show_as == self.ShowAs.FIRST_NAME else self.name

    @property
    def public_photo(self):
        return self.photo if self.photo_consent else None

    def __str__(self):
        return self.name


class StaffMember(models.Model):
    """Coaches and committee."""

    class Role(models.IntegerChoices):
        COACH = 1, _("Coach")
        ASSISTANT = 2, _("Assistant coach")
        PRESIDENT = 11, _("President")
        TREASURER = 12, _("Treasurer")
        SECRETARY = 13, _("Secretary")
        MEMBER = 14, _("Committee member")
        TRUST = 15, _("Person of trust")

    COACHING = (Role.COACH, Role.ASSISTANT)

    name = models.CharField(max_length=120)
    role = models.PositiveSmallIntegerField(choices=Role.choices)
    photo = models.ImageField(upload_to="players/", blank=True)
    is_public = models.BooleanField(default=False)

    class Meta:
        ordering = ["role", "name"]

    def __str__(self):
        return self.name


class Honour(models.Model):
    """One line of the club's record of achievements."""

    year = models.PositiveSmallIntegerField()
    text_fr = models.CharField(max_length=200)
    text_en = models.CharField(max_length=200, blank=True)
    text_de = models.CharField(max_length=200, blank=True)
    text_fa = models.CharField(max_length=200, blank=True)
    is_public = models.BooleanField(default=False)

    class Meta:
        ordering = ["-year", "pk"]

    @property
    def text(self):
        return localized(self, "text")

    def __str__(self):
        return f"{self.year} · {self.text_fr}"


class Membership(models.Model):
    """A player's shirt number and position for one team in one season."""

    player = models.ForeignKey(Player, on_delete=models.CASCADE)
    team = models.ForeignKey(Team, on_delete=models.CASCADE)
    season = models.ForeignKey(Season, on_delete=models.CASCADE)
    number = models.PositiveSmallIntegerField()
    position = models.CharField(max_length=50)

    class Meta:
        unique_together = [("player", "team", "season"), ("team", "season", "number")]

    def __str__(self):
        return f"#{self.number} {self.player}"


class TrainingSession(models.Model):
    """A weekly practice slot shown on the public timetable."""

    class Audience(models.TextChoices):
        OPEN = "open", _("Open to everyone")
        BEGINNERS = "beginners", _("Beginners")
        SQUAD = "squad", _("Team squad")

    title = models.CharField(max_length=80)
    audience = models.CharField(max_length=12, choices=Audience.choices, default=Audience.OPEN)
    weekday = models.PositiveSmallIntegerField(choices=list(WEEKDAYS.items()))
    starts = models.TimeField()
    ends = models.TimeField()
    venue = models.ForeignKey(Venue, on_delete=models.PROTECT)
    note = models.CharField(max_length=200, blank=True)
    is_public = models.BooleanField(default=True)

    class Meta:
        ordering = ["weekday", "starts"]

    def clean(self):
        if self.starts and self.ends and self.ends <= self.starts:
            raise ValidationError({"ends": _("The session must end after it starts.")})

    @property
    def hours(self):
        """Print inside <bdi dir="ltr">, or Persian pages reverse the range."""
        return f"{self.starts:%H:%M}–{self.ends:%H:%M}"

    def next_occurrence(self, now=None):
        """Start of the next session that has not finished yet, in club time."""
        now = timezone.localtime(now)
        day = now.date() + timedelta(days=(self.weekday - now.weekday()) % 7)
        if day == now.date() and self.ends <= now.time():
            day += timedelta(days=7)
        return timezone.make_aware(datetime.combine(day, self.starts))

    def __str__(self):
        return self.title


class ClubStory(models.Model):
    title = models.CharField(max_length=160)
    body = models.TextField()
    cover = models.ImageField(upload_to=story_cover_path, blank=True)
    published = models.BooleanField(default=False)
    published_at = models.DateTimeField(null=True, blank=True, editable=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-published_at", "-pk"]

    def save(self, *args, **kwargs):
        if self.published and self.published_at is None:
            self.published_at = timezone.now()
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse("story-detail", kwargs={"pk": self.pk})

    def __str__(self):
        return self.title


class Sponsor(models.Model):
    name = models.CharField(max_length=120)
    website = models.URLField(blank=True)
    logo = models.ImageField(upload_to=sponsor_logo_path, blank=True)
    is_public = models.BooleanField(default=False)

    def __str__(self):
        return self.name


@dataclass(frozen=True)
class MatchResult:
    """Read-only score of a match: sets won per side and points per set."""

    home_sets: int
    away_sets: int
    sets: tuple

    @property
    def home_won(self):
        return self.home_sets > self.away_sets


class Match(models.Model):
    class Status(models.TextChoices):
        SCHEDULED = "scheduled", _("Scheduled")
        POSTPONED = "postponed", _("Postponed")
        CANCELLED = "cancelled", _("Cancelled")
        FINISHED = "finished", _("Finished")

    # A match can last this long; used for "in progress" and calendar entries.
    DURATION = timedelta(hours=2)

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    slug = models.SlugField(unique=True)
    # Swiss Volley's number for this match; empty for friendlies.
    game_id = models.PositiveIntegerField(null=True, blank=True, unique=True, editable=False)
    home_team = models.ForeignKey(Team, related_name="home_matches", on_delete=models.PROTECT)
    away_team = models.ForeignKey(Team, related_name="away_matches", on_delete=models.PROTECT)
    venue = models.ForeignKey(Venue, on_delete=models.PROTECT)
    starts_at = models.DateTimeField()
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.SCHEDULED)
    published = models.BooleanField(default=False)
    version = models.PositiveIntegerField(default=1)
    report = models.TextField(blank=True)
    updated_at = models.DateTimeField(auto_now=True)
    published_revision = models.ForeignKey(
        "MatchRevision", null=True, blank=True, related_name="public_for", on_delete=models.SET_NULL
    )

    class Meta:
        ordering = ["starts_at"]

    def clean(self):
        if self.home_team_id and self.home_team_id == self.away_team_id:
            raise ValidationError({"away_team": _("Choose two different teams.")})

    def get_absolute_url(self):
        return reverse("match-detail", kwargs={"slug": self.slug})

    @property
    def ends_at(self):
        return self.starts_at + self.DURATION

    @property
    def in_progress(self):
        return self.status == self.Status.SCHEDULED and self.starts_at <= timezone.now() < self.ends_at

    @property
    def result(self):
        """The public result, or None. Drafts are never visible through here."""
        if self.status != self.Status.FINISHED:
            return None
        if self.published_revision_id:
            return self.published_revision.result
        # Matches recorded before revisions existed only have SetScore rows.
        sets = tuple((score.home_score, score.away_score) for score in self.sets.all())
        if not sets:
            return None
        home = sum(1 for h, a in sets if h > a)
        return MatchResult(home, len(sets) - home, sets)

    @property
    def avg_won(self):
        """True/False from the club's point of view, None when not applicable."""
        result = self.result
        if result is None or self.home_team.is_avg == self.away_team.is_avg:
            return None
        return result.home_won == self.home_team.is_avg

    def __str__(self):
        return f"{self.home_team} – {self.away_team}"


class MatchRevision(models.Model):
    """Immutable score draft; only `Match.published_revision` is public."""

    match = models.ForeignKey(Match, related_name="revisions", on_delete=models.CASCADE)
    number = models.PositiveIntegerField()
    base_version = models.PositiveIntegerField()
    scores = models.JSONField(default=list)
    computed_home_sets = models.PositiveSmallIntegerField(default=0)
    computed_away_sets = models.PositiveSmallIntegerField(default=0)
    is_published = models.BooleanField(default=False)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("match", "number")]
        ordering = ["-number"]

    @property
    def result(self):
        sets = tuple(tuple(pair) for pair in self.scores)
        return MatchResult(self.computed_home_sets, self.computed_away_sets, sets)

    def __str__(self):
        return f"{self.match} · {self.number}"


class SetScore(models.Model):
    """One set. Kept for matches older than revisions and as the scoring rule."""

    match = models.ForeignKey(Match, related_name="sets", on_delete=models.CASCADE)
    number = models.PositiveSmallIntegerField()
    home_score = models.PositiveSmallIntegerField()
    away_score = models.PositiveSmallIntegerField()

    class Meta:
        unique_together = [("match", "number")]
        ordering = ["number"]

    def clean(self):
        if self.home_score is None or self.away_score is None:
            return
        target = 15 if self.number == 5 else 25
        high = max(self.home_score, self.away_score)
        lead = high - min(self.home_score, self.away_score)
        # A set stops as soon as it is won: exactly at the target with a lead
        # of two or more, or beyond it with a lead of exactly two.
        if not ((high == target and lead >= 2) or (high > target and lead == 2)):
            raise ValidationError(
                _("Set %(number)s must end at %(target)s points, or later with exactly a two-point lead."),
                params={"number": self.number, "target": target},
            )


class Album(models.Model):
    slug = models.SlugField(unique=True)
    title_fr = models.CharField(max_length=80)
    title_en = models.CharField(max_length=80, blank=True)
    title_de = models.CharField(max_length=80, blank=True)
    title_fa = models.CharField(max_length=80, blank=True)
    position = models.PositiveSmallIntegerField(default=10)

    class Meta:
        ordering = ["position", "-pk"]

    @property
    def title(self):
        return localized(self, "title")

    def __str__(self):
        return self.title_fr


class MediaAsset(models.Model):
    IMAGE_TYPES = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp"}
    VIDEO_TYPES = {"mp4": "video/mp4"}

    title = models.CharField(max_length=160)
    file = models.FileField(upload_to="media/%Y/%m/")
    alt_text = models.CharField(max_length=255)
    alt_en = models.CharField(max_length=255, blank=True)
    alt_de = models.CharField(max_length=255, blank=True)
    alt_fa = models.CharField(max_length=255, blank=True)
    caption_fr = models.CharField(max_length=255, blank=True)
    caption_en = models.CharField(max_length=255, blank=True)
    caption_de = models.CharField(max_length=255, blank=True)
    caption_fa = models.CharField(max_length=255, blank=True)
    album = models.ForeignKey(Album, null=True, blank=True, related_name="assets", on_delete=models.SET_NULL)
    taken_on = models.DateField(null=True, blank=True)
    on_home = models.BooleanField(default=False)
    # Known sizes keep the page from jumping while pictures load.
    width = models.PositiveIntegerField(null=True, editable=False)
    height = models.PositiveIntegerField(null=True, editable=False)
    # File name in data/media, so that an import recognises its own photos.
    source_name = models.CharField(max_length=120, blank=True, editable=False)
    is_public = models.BooleanField(default=False)
    match = models.ForeignKey(Match, null=True, blank=True, related_name="media_assets", on_delete=models.CASCADE)
    revision = models.ForeignKey(
        MatchRevision, null=True, blank=True, related_name="media_assets", on_delete=models.CASCADE
    )
    uploaded_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if self.file and not self.file._committed:
            self.width = self.height = None
            if (self.content_type or "").startswith("image/"):
                self.width, self.height = get_image_dimensions(self.file)
        super().save(*args, **kwargs)

    @property
    def alt(self):
        return getattr(self, f"alt_{get_language()}", "") or self.alt_text

    @property
    def caption(self):
        return localized(self, "caption")

    @property
    def content_type(self):
        """Inline-safe MIME type, or None for anything we refuse to render."""
        extension = self.file.name.rpartition(".")[2].lower()
        return (self.IMAGE_TYPES | self.VIDEO_TYPES).get(extension)

    @property
    def is_video(self):
        return (self.content_type or "").startswith("video/")

    @property
    def is_visible(self):
        return self.is_public and (self.revision_id is None or self.revision.is_published)

    def __str__(self):
        return self.title


class MfaRecoveryCode(models.Model):
    """One-time recovery codes; their plaintext is never stored."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="mfa_recovery_codes", on_delete=models.CASCADE)
    digest = models.CharField(max_length=64, unique=True)
    used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class ContactRequest(models.Model):
    class Kind(models.TextChoices):
        TRIAL = "trial", _("Free trial session")
        JOIN = "join", _("Join the team")
        MATCH = "match", _("Match")
        OTHER = "other", _("Other")
        # No longer offered in the form; older requests still use them.
        TRAINING = "training", _("Training")
        VOLUNTEER = "volunteer", _("Volunteering")
        SPONSOR = "sponsor", _("Partnership")

    kind = models.CharField(max_length=30, choices=Kind.choices)
    name = models.CharField(max_length=120)
    email = models.EmailField()
    message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    handled = models.BooleanField(default=False)
    handled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["handled", "-created_at"]

    def __str__(self):
        return f"{self.name} ({self.kind})"


class ClubDocument(models.Model):
    """A legal or internal text in Markdown. French is the binding version."""

    class Slug(models.TextChoices):
        STATUTES = "statuts", _("Statutes")
        RULES = "reglement", _("House rules")
        PRIVACY = "confidentialite", _("Privacy policy")
        LEGAL = "mentions-legales", _("Legal notice")
        TERMS = "conditions", _("Terms of use")

    # Applicants declare that they have read these three.
    NEEDED_TO_JOIN = (Slug.STATUTES, Slug.RULES, Slug.PRIVACY)

    slug = models.CharField(max_length=20, choices=Slug.choices, unique=True)
    body_fr = models.TextField()
    body_en = models.TextField(blank=True)
    body_de = models.TextField(blank=True)
    body_fa = models.TextField(blank=True)
    published = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def missing(self):
        """Placeholders such as [date] that nobody has filled in yet."""
        return [item for code in ("fr", "en", "de", "fa") for item in placeholders(getattr(self, f"body_{code}"))]

    def clean(self):
        if self.published and self.missing:
            raise ValidationError({"published": _("Fill in every [placeholder] in all languages before publishing.")})

    def body(self, language):
        """(language, text) of the best version for a visitor."""
        text = getattr(self, f"body_{language}", "")
        return (language, text) if text else ("fr", self.body_fr)

    def get_absolute_url(self):
        return reverse("document", kwargs={"slug": self.slug})

    def __str__(self):
        return self.get_slug_display()


class MembershipApplication(models.Model):
    """Personal data of an applicant: readable by club managers only."""

    class Category(models.TextChoices):
        ACTIVE = "active", _("Active member")
        JUNIOR = "junior", _("Junior member (under 18)")
        PASSIVE = "passive", _("Passive member")

    ADULT_AGE = 18

    category = models.CharField(max_length=8, choices=Category.choices)
    last_name = models.CharField(max_length=80)
    first_name = models.CharField(max_length=80)
    birth_date = models.DateField()
    address = models.CharField(max_length=160)
    postal_code = models.CharField(max_length=10)
    city = models.CharField(max_length=80)
    phone = models.CharField(max_length=30)
    email = models.EmailField()
    licence_number = models.CharField(max_length=30, blank=True)
    shirt_size = models.CharField(max_length=10, blank=True)
    guardian_name = models.CharField(max_length=160, blank=True)
    guardian_phone = models.CharField(max_length=30, blank=True)
    guardian_email = models.EmailField(blank=True)
    photo_consent = models.BooleanField(default=False)
    name_consent = models.BooleanField(default=False)
    first_name_only = models.BooleanField(default=False)
    handled = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["handled", "-created_at"]

    @property
    def is_minor(self):
        today, born = timezone.localdate(), self.birth_date
        return today.year - born.year - ((today.month, today.day) < (born.month, born.day)) < self.ADULT_AGE

    def clean(self):
        if not self.birth_date:
            return
        if self.birth_date >= timezone.localdate():
            raise ValidationError({"birth_date": _("Enter your date of birth.")})
        errors = {}
        if self.is_minor:
            if self.category == self.Category.ACTIVE:
                errors["category"] = _("Members under 18 join as juniors.")
            for name in ("guardian_name", "guardian_phone", "guardian_email"):
                if not getattr(self, name):
                    errors[name] = _("Required for members under 18.")
        elif self.category == self.Category.JUNIOR:
            errors["category"] = _("Junior membership is for members under 18.")
        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return f"{self.first_name} {self.last_name}"


class LeagueSync(models.Model):
    """Singleton (pk=1): when Swiss Volley was last read, and with what outcome."""

    class Source(models.TextChoices):
        API = "api", "API"
        CALENDAR = "calendar", _("Calendar")

    checked_at = models.DateTimeField(null=True)
    succeeded_at = models.DateTimeField(null=True)
    source = models.CharField(max_length=10, choices=Source.choices, blank=True)
    error = models.CharField(max_length=255, blank=True)
    notices = models.JSONField(default=list)


class AuditLog(models.Model):
    """Who changed what in the panel."""

    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=120)
    detail = models.CharField(max_length=255, blank=True)
    match = models.ForeignKey(Match, null=True, blank=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.action}: {self.detail}"
