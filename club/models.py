"""Domain model of the club: fixtures, results, squad, training and content."""
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.dates import WEEKDAYS
from django.utils.translation import gettext_lazy as _


def _upload_path(folder, filename):
    """Random names keep the URL of an unpublished upload from being guessed."""
    extension = filename.rpartition(".")[2].lower()
    return f"{folder}/{uuid.uuid4().hex}.{extension}"


def story_cover_path(instance, filename):
    return _upload_path("stories", filename)


def sponsor_logo_path(instance, filename):
    return _upload_path("sponsors", filename)


class ClubSettings(models.Model):
    """Singleton (pk=1) holding the public club profile."""

    name = models.CharField(max_length=120, default="Afghan Volleyball Genève")
    short_name = models.CharField(max_length=12, default="AVG")
    primary_color = models.CharField(max_length=7, default="#006B61")
    contact_email = models.EmailField(blank=True)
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


class Venue(models.Model):
    name = models.CharField(max_length=120)
    address = models.CharField(max_length=255)
    directions_url = models.URLField(blank=True)

    def __str__(self):
        return self.name


class Team(models.Model):
    name = models.CharField(max_length=120)
    is_avg = models.BooleanField(default=False)

    def __str__(self):
        return self.name


class Season(models.Model):
    name = models.CharField(max_length=40, unique=True)
    active = models.BooleanField(default=False)
    starts_on = models.DateField()
    ends_on = models.DateField()

    def clean(self):
        if self.starts_on and self.ends_on and self.ends_on <= self.starts_on:
            raise ValidationError({"ends_on": _("The season must end after it starts.")})

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if self.active:
            Season.objects.exclude(pk=self.pk).filter(active=True).update(active=False)

    def __str__(self):
        return self.name


class Player(models.Model):
    name = models.CharField(max_length=120)
    bio = models.TextField(blank=True)
    photo = models.ImageField(upload_to="players/", blank=True)

    def __str__(self):
        return self.name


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


class MediaAsset(models.Model):
    IMAGE_TYPES = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp"}
    VIDEO_TYPES = {"mp4": "video/mp4"}

    title = models.CharField(max_length=160)
    file = models.FileField(upload_to="media/%Y/%m/")
    alt_text = models.CharField(max_length=255)
    is_public = models.BooleanField(default=False)
    match = models.ForeignKey(Match, null=True, blank=True, related_name="media_assets", on_delete=models.CASCADE)
    revision = models.ForeignKey(
        MatchRevision, null=True, blank=True, related_name="media_assets", on_delete=models.CASCADE
    )
    uploaded_at = models.DateTimeField(auto_now_add=True)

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
        TRAINING = "training", _("Training")
        VOLUNTEER = "volunteer", _("Volunteering")
        SPONSOR = "sponsor", _("Partnership")

    kind = models.CharField(max_length=30, choices=Kind.choices)
    name = models.CharField(max_length=120)
    email = models.EmailField()
    message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    handled = models.BooleanField(default=False)

    class Meta:
        ordering = ["handled", "-created_at"]

    def __str__(self):
        return f"{self.name} ({self.kind})"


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
