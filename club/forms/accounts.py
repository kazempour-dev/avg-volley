from django import forms
from django.contrib.auth.models import User
from django.utils.translation import gettext_lazy as _

from ..permissions import ROLE_LABELS


class AccountForm(forms.Form):
    """A new person for the panel. The person chooses the password."""

    username = forms.CharField(
        label=_("Username"), min_length=3, max_length=40,
        validators=User._meta.get_field("username").validators,
        widget=forms.TextInput(attrs={"autocapitalize": "none", "autocomplete": "off", "dir": "ltr"}),
    )
    role = forms.ChoiceField(label=_("Role"), choices=list(ROLE_LABELS.items()))

    def clean_username(self):
        username = self.cleaned_data["username"]
        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError(_("This username is taken."))
        return username
