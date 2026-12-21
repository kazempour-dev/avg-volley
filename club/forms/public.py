from django import forms
from django.utils.translation import gettext_lazy as _

from ..models import ContactRequest


class ContactRequestForm(forms.ModelForm):
    # Hidden from people, tempting for bots; a filled value marks spam.
    website = forms.CharField(required=False, widget=forms.TextInput(attrs={"tabindex": "-1", "autocomplete": "off"}))

    class Meta:
        model = ContactRequest
        fields = ("kind", "name", "email", "message")
        labels = {"kind": _("What is it about?"), "name": _("Name"), "email": _("Email"), "message": _("Message")}
        widgets = {
            "name": forms.TextInput(attrs={"autocomplete": "name"}),
            "email": forms.EmailInput(attrs={"autocomplete": "email"}),
            "message": forms.Textarea(attrs={"rows": 5, "maxlength": 3000}),
        }

    @property
    def is_spam(self):
        return bool(self.cleaned_data.get("website"))
