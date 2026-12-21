from django import forms
from django.utils.text import slugify
from .models import ClubSettings, ClubStory, Match, MediaAsset, Sponsor, Team, Venue, Season, Player, Membership, SetScore

SCORE_COPY = {
    "fr": {"home": "Domicile", "away": "Extérieur", "set": "set", "both": "Saisissez les deux scores du set {number}."},
    "en": {"home": "Home", "away": "Away", "set": "set", "both": "Enter both scores for set {number}."},
    "de": {"home": "Heim", "away": "Auswärts", "set": "Satz", "both": "Bitte beide Punkte für Satz {number} eingeben."},
    "fa": {"home": "میزبان", "away": "میهمان", "set": "ست", "both": "امتیاز هر دو تیم را برای ست {number} وارد کنید."},
}

class MatchCreateForm(forms.ModelForm):
    class Meta:
        model = Match
        fields = ("slug", "home_team", "away_team", "venue", "starts_at")
        widgets = {"starts_at": forms.DateTimeInput(attrs={"type":"datetime-local"})}
    def clean(self):
        data = super().clean()
        if data.get("home_team") == data.get("away_team"): self.add_error("away_team", "Choose two different teams.")
        return data

class ScoreForm(forms.Form):
    version = forms.IntegerField(widget=forms.HiddenInput)
    def __init__(self, *args, language="fr", **kwargs):
        super().__init__(*args, **kwargs)
        self.language = language
        self.copy = SCORE_COPY.get(language, SCORE_COPY["fr"])
        for index in range(1, 6):
            self.fields[f"home_{index}"] = forms.IntegerField(required=index <= 3, min_value=0, label=f"Home · set {index}")
            self.fields[f"away_{index}"] = forms.IntegerField(required=index <= 3, min_value=0, label=f"Away · set {index}")
        for index in range(1, 6):
            self.fields[f"home_{index}"].label = f"{self.copy['home']} · {self.copy['set']} {index}"
            self.fields[f"away_{index}"].label = f"{self.copy['away']} · {self.copy['set']} {index}"

    def rows(self):
        result=[]
        for number in range(1,6):
            home, away = self.cleaned_data.get(f"home_{number}"), self.cleaned_data.get(f"away_{number}")
            if home is None and away is None: continue
            if home is None or away is None: raise forms.ValidationError(self.copy["both"].format(number=number))
            result.append([home, away])
        return result

    def clean(self):
        """Keep a volleyball-rule error beside the submitted set, not at page top.

        This uses the same ``SetScore.full_clean`` rule used when a revision is
        persisted; it only assigns its feedback to the two fields the manager
        actually edited.
        """
        cleaned = super().clean()
        for number in range(1, 6):
            home = cleaned.get(f"home_{number}")
            away = cleaned.get(f"away_{number}")
            if home is None or away is None:
                continue
            candidate = SetScore(number=number, home_score=home, away_score=away)
            try:
                candidate.full_clean(exclude=["match"])
            except forms.ValidationError:
                # Model messages are deliberately not exposed: the dashboard
                # owns a stable, translated manager-facing explanation.
                messages = {
                    "fr": "Le set {number} doit se terminer avec deux points d’écart.",
                    "en": "Set {number} must finish with a two-point lead.",
                    "de": "Satz {number} muss mit zwei Punkten Vorsprung enden.",
                    "fa": "ست {number} باید با اختلاف دو امتیاز تمام شود.",
                }
                message = messages.get(self.language, messages["fr"]).format(number=number)
                self.add_error(f"home_{number}", message)
                self.add_error(f"away_{number}", message)
        return cleaned


class SeasonForm(forms.ModelForm):
    class Meta:
        model = Season
        fields = ("name", "starts_on", "ends_on", "active")
        widgets = {"starts_on": forms.DateInput(attrs={"type": "date"}), "ends_on": forms.DateInput(attrs={"type": "date"})}


class PlayerForm(forms.ModelForm):
    class Meta:
        model = Player
        fields = ("name", "bio", "photo")
        widgets = {"bio": forms.Textarea(attrs={"placeholder": "Example: libero, season 2026–27."}), "photo": forms.ClearableFileInput(attrs={"accept": "image/jpeg,image/png,image/webp"})}

    def clean_photo(self):
        photo = self.cleaned_data.get("photo")
        if photo and photo.size > 5 * 1024 * 1024:
            raise forms.ValidationError("Choose an image smaller than 5 MB.")
        if photo and getattr(photo, "content_type", "") not in {"image/jpeg", "image/png", "image/webp"}:
            raise forms.ValidationError("Choose a JPG, PNG or WebP image.")
        return photo


class TeamForm(forms.ModelForm):
    class Meta:
        model = Team
        fields = ("name",)
        widgets = {"name": forms.TextInput(attrs={"placeholder": "Example: AVG Genève"})}


class VenueForm(forms.ModelForm):
    class Meta:
        model = Venue
        fields = ("name", "address", "directions_url")
        widgets = {
            "address": forms.TextInput(attrs={"placeholder": "Example: Entrance through the school courtyard."}),
            "directions_url": forms.URLInput(attrs={"placeholder": "https://maps.google.com/..."}),
        }


class MembershipForm(forms.ModelForm):
    class Meta:
        model = Membership
        fields = ("player", "team", "season", "number", "position")


class ClubSettingsForm(forms.ModelForm):
    class Meta:
        model = ClubSettings
        fields = (
            "name", "short_name", "logo", "contact_email", "swiss_volley_url",
            "intro_fr", "intro_en", "intro_de", "intro_fa",
        )
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "Afghan Volleyball Genève"}),
            "short_name": forms.TextInput(attrs={"placeholder": "AVG"}),
            "swiss_volley_url": forms.URLInput(attrs={"placeholder": "https://www.volleyball.ch/..."}),
            "intro_fr": forms.Textarea(attrs={"rows": 4, "placeholder": "Texte présenté aux supporters en français."}),
            "intro_en": forms.Textarea(attrs={"rows": 4, "placeholder": "Text shown to supporters in English."}),
            "intro_de": forms.Textarea(attrs={"rows": 4, "placeholder": "Text für Besucher auf Deutsch."}),
            "intro_fa": forms.Textarea(attrs={"rows": 4, "placeholder": "متن معرفی برای هواداران فارسی‌زبان."}),
            "logo": forms.ClearableFileInput(attrs={"accept": "image/jpeg,image/png,image/webp"}),
        }

    def clean_logo(self):
        logo = self.cleaned_data.get("logo")
        if logo and logo.size > 5 * 1024 * 1024:
            raise forms.ValidationError("Choose a logo smaller than 5 MB.")
        if logo and getattr(logo, "content_type", "") not in {"image/jpeg", "image/png", "image/webp"}:
            raise forms.ValidationError("Choose a JPG, PNG or WebP logo.")
        return logo


class ClubStoryForm(forms.ModelForm):
    class Meta:
        model = ClubStory
        fields = ("title", "body", "published")
        widgets = {"body": forms.Textarea(attrs={"rows": 6, "placeholder": "Short club news or story."})}


class SponsorForm(forms.ModelForm):
    class Meta:
        model = Sponsor
        fields = ("name", "website", "logo", "is_public")
        widgets = {"website": forms.URLInput(attrs={"placeholder": "https://partner.example/"}), "logo": forms.ClearableFileInput(attrs={"accept": "image/jpeg,image/png,image/webp"})}


class MediaAssetForm(forms.ModelForm):
    class Meta:
        model = MediaAsset
        fields = ("title", "file", "alt_text", "is_public", "revision")
        widgets = {"file": forms.ClearableFileInput(attrs={"accept": "image/jpeg,image/png,image/webp,video/mp4", "data-max-size": "10485760"}), "alt_text": forms.TextInput(attrs={"placeholder": "Describe what supporters can see."})}

    def clean_file(self):
        uploaded = self.cleaned_data.get("file")
        if uploaded and uploaded.size > 10 * 1024 * 1024:
            raise forms.ValidationError("Choose a file smaller than 10 MB.")
        return uploaded
