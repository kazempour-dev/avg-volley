"""Forms of the public site."""
from django import forms
from django.utils.html import format_html_join
from django.utils.translation import gettext_lazy as _

from ..models import ClubDocument, ContactRequest, MembershipApplication
from ..selectors import published_documents


def document_links(*slugs):
    """Links to the published ones among these documents."""
    published = published_documents()
    return format_html_join(
        " · ", '<a href="{}" target="_blank">{}</a>',
        ((published[slug].get_absolute_url(), published[slug]) for slug in slugs if slug in published),
    )


class SpamTrapMixin(forms.Form):
    # Hidden from people, tempting for bots; a filled value marks spam.
    website = forms.CharField(required=False, widget=forms.TextInput(attrs={"tabindex": "-1", "autocomplete": "off"}))

    @property
    def is_spam(self):
        return bool(self.cleaned_data.get("website"))


class ContactRequestForm(SpamTrapMixin, forms.ModelForm):
    KINDS = [ContactRequest.Kind(kind) for kind in ("trial", "join", "sponsor", "match", "other")]

    consent = forms.BooleanField(label=_("I agree that the club uses these details to answer me."))

    class Meta:
        model = ContactRequest
        fields = ("kind", "name", "email", "message")
        labels = {"kind": _("What is it about?"), "name": _("Name"), "email": _("Email"), "message": _("Message")}
        widgets = {
            "name": forms.TextInput(attrs={"autocomplete": "name"}),
            "email": forms.EmailInput(attrs={"autocomplete": "email"}),
            "message": forms.Textarea(attrs={"rows": 5, "maxlength": 3000}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["kind"].choices = [("", "---------"), *((kind.value, kind.label) for kind in self.KINDS)]
        self.fields["consent"].help_text = document_links(ClubDocument.Slug.PRIVACY)


class MembershipApplicationForm(SpamTrapMixin, forms.ModelForm):
    """Declarations are required; permissions about pictures and names are not."""

    accept_rules = forms.BooleanField(label=_("I have read and accept the statutes and the house rules of the club."))
    insured = forms.BooleanField(label=_("I confirm that I am insured against accidents and illness."))
    privacy = forms.BooleanField(label=_("I have read the privacy policy."))

    GROUPS = (
        ("", ("category", "last_name", "first_name", "birth_date", "address", "postal_code", "city", "phone", "email",
              "licence_number", "shirt_size")),
        (_("Under 18: legal guardian"), ("guardian_name", "guardian_phone", "guardian_email")),
        (_("Declarations"), ("accept_rules", "insured", "privacy")),
        (_("Pictures and name (optional, can be withdrawn at any time)"),
         ("photo_consent", "name_consent", "first_name_only")),
    )

    class Meta:
        model = MembershipApplication
        exclude = ("handled",)
        labels = {
            "category": _("Category"),
            "last_name": _("Last name"),
            "first_name": _("First name"),
            "birth_date": _("Date of birth"),
            "address": _("Address"),
            "postal_code": _("Postcode"),
            "city": _("Town"),
            "phone": _("Phone"),
            "email": _("Email"),
            "licence_number": _("Swiss Volley licence number, if you have one"),
            "shirt_size": _("Jersey size"),
            "guardian_name": _("Guardian: full name"),
            "guardian_phone": _("Guardian: phone"),
            "guardian_email": _("Guardian: email"),
            "photo_consent": _("Photos and videos showing me may be published on the club's site and social media."),
            "name_consent": _("My first name, last name and shirt number may appear in the list of players."),
            "first_name_only": _("I prefer that only my first name is published."),
        }
        widgets = {
            "last_name": forms.TextInput(attrs={"autocomplete": "family-name"}),
            "first_name": forms.TextInput(attrs={"autocomplete": "given-name"}),
            "birth_date": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date", "autocomplete": "bday"}),
            "address": forms.TextInput(attrs={"autocomplete": "street-address"}),
            "postal_code": forms.TextInput(attrs={"autocomplete": "postal-code"}),
            "city": forms.TextInput(attrs={"autocomplete": "address-level2"}),
            "phone": forms.TextInput(attrs={"type": "tel", "autocomplete": "tel"}),
            "email": forms.EmailInput(attrs={"autocomplete": "email"}),
            "guardian_phone": forms.TextInput(attrs={"type": "tel"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        slug = ClubDocument.Slug
        self.fields["accept_rules"].help_text = document_links(slug.STATUTES, slug.RULES)
        self.fields["privacy"].help_text = document_links(slug.PRIVACY)

    def groups(self):
        return [(title, [self[name] for name in names]) for title, names in self.GROUPS]
