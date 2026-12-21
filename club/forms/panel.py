"""Forms of the management panel."""

from django import forms
from django.core.exceptions import ValidationError
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _

from ..models import (
    ClubSettings,
    ClubStory,
    Match,
    MatchRevision,
    MediaAsset,
    Membership,
    Player,
    Season,
    SetScore,
    Sponsor,
    Team,
    TrainingSession,
    Venue,
)
from .uploads import clean_image, clean_media

IMAGE_HELP = _("JPG, PNG or WebP, up to 5 MB.")


def _image_input():
    return forms.ClearableFileInput(attrs={"accept": "image/jpeg,image/png,image/webp"})


def _date_input():
    return forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"})


def _time_input():
    return forms.TimeInput(format="%H:%M", attrs={"type": "time"})


class MatchForm(forms.ModelForm):
    """Create or edit a fixture. Finishing a match happens in ScoreForm."""

    version = forms.IntegerField(widget=forms.HiddenInput, required=False)

    class Meta:
        model = Match
        fields = ("home_team", "away_team", "venue", "starts_at", "status", "published", "report")
        labels = {
            "home_team": _("Home team"),
            "away_team": _("Away team"),
            "venue": _("Venue"),
            "starts_at": _("Date and time"),
            "status": _("Status"),
            "published": _("Visible on the public site"),
            "report": _("Match report"),
        }
        help_texts = {
            "starts_at": _("Local time in Geneva."),
            "report": _("Shown on the match page. Optional."),
        }
        widgets = {
            "starts_at": forms.DateTimeInput(format="%Y-%m-%dT%H:%M", attrs={"type": "datetime-local"}),
            "report": forms.Textarea(attrs={"rows": 5}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance._state.adding:
            del self.fields["status"], self.fields["report"], self.fields["version"]
            self.fields["published"].initial = True
            home = Team.objects.filter(is_avg=True).first()
            self.fields["home_team"].initial = home and home.pk
            return
        self.fields["version"].initial = self.instance.version
        if not self.instance.published_revision_id and self.instance.status != Match.Status.FINISHED:
            self.fields["status"].choices = [choice for choice in Match.Status.choices if choice[0] != Match.Status.FINISHED]


class ScoreForm(forms.Form):
    """Points of up to five sets, validated by the volleyball rules."""

    SETS = range(1, 6)
    version = forms.IntegerField(widget=forms.HiddenInput)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for number in self.SETS:
            for side, label in (("home", _("Home")), ("away", _("Away"))):
                self.fields[f"{side}_{number}"] = forms.IntegerField(
                    required=number <= 3,
                    min_value=0,
                    max_value=99,
                    label=f"{label} · {gettext('Set')} {number}",
                    widget=forms.NumberInput(attrs={"inputmode": "numeric"}),
                )

    def set_fields(self):
        """Bound field pairs, one per set, for the template."""
        return [(number, self[f"home_{number}"], self[f"away_{number}"]) for number in self.SETS]

    def rows(self):
        pairs = [(self.cleaned_data.get(f"home_{n}"), self.cleaned_data.get(f"away_{n}")) for n in self.SETS]
        return [list(pair) for pair in pairs if pair != (None, None)]

    def clean(self):
        cleaned = super().clean()
        previous_empty = False
        for number in self.SETS:
            names = (f"home_{number}", f"away_{number}")
            if any(name in self.errors for name in names):
                continue
            home, away = (cleaned.get(name) for name in names)
            if home is None and away is None:
                previous_empty = True
                continue
            if home is None or away is None:
                self.add_error(names[home is not None], _("Enter both scores of this set."))
                continue
            if previous_empty:
                self.add_error(names[0], _("Fill in the previous set first."))
                continue
            try:
                SetScore(number=number, home_score=home, away_score=away).full_clean(exclude=["match"])
            except ValidationError as error:
                self.add_error(names[0], error.messages[0])
        return cleaned

    @classmethod
    def initial_from(cls, match):
        """Start a correction from the latest saved scores."""
        initial = {"version": match.version}
        revision = MatchRevision.objects.filter(match=match).first()
        for number, (home, away) in enumerate(revision.scores if revision else [], 1):
            initial |= {f"home_{number}": home, f"away_{number}": away}
        return initial


class ClubSettingsForm(forms.ModelForm):
    class Meta:
        model = ClubSettings
        fields = (
            "name",
            "short_name",
            "logo",
            "contact_email",
            "swiss_volley_url",
            "instagram_url",
            "facebook_url",
            "intro_fr",
            "intro_en",
            "intro_de",
            "intro_fa",
        )
        labels = {
            "name": _("Club name"),
            "short_name": _("Short name"),
            "logo": _("Logo"),
            "contact_email": _("Contact email"),
            "swiss_volley_url": _("Swiss Volley page"),
            "instagram_url": "Instagram",
            "facebook_url": "Facebook",
            "intro_fr": _("Introduction in French"),
            "intro_en": _("Introduction in English"),
            "intro_de": _("Introduction in German"),
            "intro_fa": _("Introduction in Persian"),
        }
        help_texts = {
            "logo": IMAGE_HELP,
            "contact_email": _("Shown on the site. New contact requests are sent here."),
        }
        widgets = {"logo": _image_input()} | {
            f"intro_{code}": forms.Textarea(attrs={"rows": 4, "dir": "auto", "lang": code})
            for code in ("fr", "en", "de", "fa")
        }

    def clean_logo(self):
        return clean_image(self.cleaned_data.get("logo"))


class SeasonForm(forms.ModelForm):
    class Meta:
        model = Season
        fields = ("name", "starts_on", "ends_on", "active")
        labels = {
            "name": _("Name"),
            "starts_on": _("First day"),
            "ends_on": _("Last day"),
            "active": _("Current season"),
        }
        help_texts = {
            "name": _("For example 2026–27."),
            "active": _("The public roster shows the current season. Only one season can be current."),
        }
        widgets = {"starts_on": _date_input(), "ends_on": _date_input()}


class PlayerForm(forms.ModelForm):
    class Meta:
        model = Player
        fields = ("name", "bio", "photo")
        labels = {"name": _("Name"), "bio": _("About the player"), "photo": _("Photo")}
        help_texts = {"bio": _("Shown on the back of the player card. Optional."), "photo": IMAGE_HELP}
        widgets = {"bio": forms.Textarea(attrs={"rows": 4}), "photo": _image_input()}

    def clean_photo(self):
        return clean_image(self.cleaned_data.get("photo"))


class MembershipForm(forms.ModelForm):
    class Meta:
        model = Membership
        fields = ("player", "team", "season", "number", "position")
        labels = {
            "player": _("Player"),
            "team": _("Team"),
            "season": _("Season"),
            "number": _("Shirt number"),
            "position": _("Position"),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, queryset in (("team", Team.objects.filter(is_avg=True)), ("season", Season.objects.filter(active=True))):
            first = queryset.first()
            if first and self.instance._state.adding:
                self.fields[name].initial = first.pk


class TeamForm(forms.ModelForm):
    class Meta:
        model = Team
        fields = ("name", "is_avg")
        labels = {"name": _("Name"), "is_avg": _("This is our own team")}


class VenueForm(forms.ModelForm):
    class Meta:
        model = Venue
        fields = ("name", "address", "directions_url")
        labels = {"name": _("Name"), "address": _("Address"), "directions_url": _("Map link")}
        help_texts = {"directions_url": _("Paste the complete https:// link from your map app.")}


class TrainingSessionForm(forms.ModelForm):
    class Meta:
        model = TrainingSession
        fields = ("title", "audience", "weekday", "starts", "ends", "venue", "note", "is_public")
        labels = {
            "title": _("Title"),
            "audience": _("For whom"),
            "weekday": _("Day"),
            "starts": _("Starts at"),
            "ends": _("Ends at"),
            "venue": _("Venue"),
            "note": _("Note"),
            "is_public": _("Visible on the public site"),
        }
        widgets = {"starts": _time_input(), "ends": _time_input()}


class ClubStoryForm(forms.ModelForm):
    class Meta:
        model = ClubStory
        fields = ("title", "body", "cover", "published")
        labels = {
            "title": _("Title"),
            "body": _("Text"),
            "cover": _("Cover image"),
            "published": _("Visible on the public site"),
        }
        help_texts = {"cover": IMAGE_HELP}
        widgets = {"body": forms.Textarea(attrs={"rows": 10, "dir": "auto"}), "cover": _image_input()}

    def clean_cover(self):
        return clean_image(self.cleaned_data.get("cover"))


class SponsorForm(forms.ModelForm):
    class Meta:
        model = Sponsor
        fields = ("name", "website", "logo", "is_public")
        labels = {
            "name": _("Name"),
            "website": _("Website"),
            "logo": _("Logo"),
            "is_public": _("Visible on the public site"),
        }
        help_texts = {"logo": IMAGE_HELP}
        widgets = {"logo": _image_input()}

    def clean_logo(self):
        return clean_image(self.cleaned_data.get("logo"))


class MediaAssetForm(forms.ModelForm):
    class Meta:
        model = MediaAsset
        fields = ("title", "file", "alt_text", "match", "revision", "is_public")
        labels = {
            "title": _("Title"),
            "file": _("File"),
            "alt_text": _("Description of the picture"),
            "match": _("Match"),
            "revision": _("Result version"),
            "is_public": _("Visible on the public site"),
        }
        help_texts = {
            "file": _("Image up to 5 MB or MP4 up to 10 MB."),
            "alt_text": _("Read aloud to visitors who cannot see the picture."),
            "match": _("Leave empty for the general club gallery."),
            "revision": _("Optional: keep this file private until that result is published."),
        }
        widgets = {"file": forms.ClearableFileInput(attrs={"accept": "image/jpeg,image/png,image/webp,video/mp4"})}

    def clean_file(self):
        return clean_media(self.cleaned_data.get("file"))
