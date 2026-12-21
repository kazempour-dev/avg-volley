from django import forms
from .models import ContactRequest

class ContactRequestForm(forms.ModelForm):
    class Meta:
        model = ContactRequest
        fields = ("kind", "name", "email", "message")
        widgets = {"message": forms.Textarea(attrs={"rows": 4})}
