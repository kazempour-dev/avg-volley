import uuid
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.urls import reverse


class ClubSettings(models.Model):
    name = models.CharField(max_length=120, default="Afghan Volleyball Genève")
    short_name = models.CharField(max_length=12, default="AVG")
    primary_color = models.CharField(max_length=7, default="#006B61")
    contact_email = models.EmailField(blank=True)
    swiss_volley_url = models.URLField(blank=True)
    logo = models.ImageField(upload_to="club/", blank=True)
    intro_fr = models.TextField(blank=True)
    intro_en = models.TextField(blank=True)
    intro_de = models.TextField(blank=True)
    intro_fa = models.TextField(blank=True)

    def introduction(self, language):
        """Return only the editor-owned text for the requested content language."""
        return getattr(self, f"intro_{language}", "") or self.intro_fr

    def __str__(self): return self.name


class Venue(models.Model):
    name = models.CharField(max_length=120)
    address = models.CharField(max_length=255)
    directions_url = models.URLField(blank=True)
    def __str__(self): return self.name


class Team(models.Model):
    name = models.CharField(max_length=120)
    is_avg = models.BooleanField(default=False)
    def __str__(self): return self.name

class Season(models.Model):
    name = models.CharField(max_length=40, unique=True)
    active = models.BooleanField(default=False)
    starts_on = models.DateField()
    ends_on = models.DateField()
    def __str__(self): return self.name

class Player(models.Model):
    name = models.CharField(max_length=120)
    bio = models.TextField(blank=True)
    photo = models.ImageField(upload_to="players/", blank=True)
    def __str__(self): return self.name

class Membership(models.Model):
    player = models.ForeignKey(Player, on_delete=models.CASCADE)
    team = models.ForeignKey(Team, on_delete=models.CASCADE)
    season = models.ForeignKey(Season, on_delete=models.CASCADE)
    number = models.PositiveSmallIntegerField()
    position = models.CharField(max_length=50)
    class Meta: unique_together = [("player", "team", "season"), ("team", "season", "number")]

class ClubStory(models.Model):
    title = models.CharField(max_length=160)
    body = models.TextField()
    published = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)
    def __str__(self): return self.title

class MediaAsset(models.Model):
    title = models.CharField(max_length=160)
    file = models.FileField(upload_to="media/%Y/%m/")
    alt_text = models.CharField(max_length=255)
    is_public = models.BooleanField(default=False)
    revision = models.ForeignKey("MatchRevision", null=True, blank=True, related_name="media_assets", on_delete=models.CASCADE)
    uploaded_at = models.DateTimeField(auto_now_add=True)
    def __str__(self): return self.title


class MfaRecoveryCode(models.Model):
    """One-time recovery codes; their plaintext is never stored."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="mfa_recovery_codes", on_delete=models.CASCADE)
    digest = models.CharField(max_length=64, unique=True)
    used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

class Sponsor(models.Model):
    name = models.CharField(max_length=120)
    website = models.URLField(blank=True)
    logo = models.ImageField(upload_to="sponsors/", blank=True)
    is_public = models.BooleanField(default=False)
    def __str__(self): return self.name


class Match(models.Model):
    class Status(models.TextChoices):
        SCHEDULED = "scheduled", "Scheduled"
        POSTPONED = "postponed", "Postponed"
        CANCELLED = "cancelled", "Cancelled"
        FINISHED = "finished", "Finished"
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

    class Meta: ordering = ["starts_at"]
    def __str__(self): return f"{self.home_team} – {self.away_team}"
    def get_absolute_url(self): return reverse("match-detail", kwargs={"slug": self.slug})
    @property
    def set_score(self):
        if self.status != self.Status.FINISHED:
            return "–"
        if self.published_revision_id:
            return f"{self.published_revision.computed_home_sets}–{self.published_revision.computed_away_sets}"
        return f"{self.home_sets}–{self.away_sets}"
    @property
    def home_sets(self): return sum(1 for s in self.sets.all() if s.home_score > s.away_score)
    @property
    def away_sets(self): return sum(1 for s in self.sets.all() if s.away_score > s.home_score)


class MatchRevision(models.Model):
    """Immutable score draft; only `published_revision` drives the public page."""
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


Match.add_to_class("published_revision", models.ForeignKey(MatchRevision, null=True, blank=True, related_name="public_for", on_delete=models.SET_NULL))


class SetScore(models.Model):
    match = models.ForeignKey(Match, related_name="sets", on_delete=models.CASCADE)
    number = models.PositiveSmallIntegerField()
    home_score = models.PositiveSmallIntegerField()
    away_score = models.PositiveSmallIntegerField()
    class Meta: unique_together = [("match", "number")]; ordering = ["number"]

    def clean(self):
        if self.home_score == self.away_score: raise ValidationError("A set cannot end tied.")
        target = 15 if self.number == 5 else 25
        high, low = max(self.home_score, self.away_score), min(self.home_score, self.away_score)
        if high < target or high - low < 2: raise ValidationError(f"Set {self.number} must reach {target} with a two-point lead.")
        if self.number == 5 and high > 15 and high - low != 2: raise ValidationError("Deciding set needs a two-point lead.")


class ContactRequest(models.Model):
    kind = models.CharField(max_length=30, choices=[("training", "Training"), ("volunteer", "Volunteer"), ("sponsor", "Sponsor")])
    name = models.CharField(max_length=120)
    email = models.EmailField()
    message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    handled = models.BooleanField(default=False)
    def __str__(self): return f"{self.name} ({self.kind})"


class AuditLog(models.Model):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=120)
    match = models.ForeignKey(Match, null=True, blank=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)
