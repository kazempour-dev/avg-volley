"""Presentation-only labels; stored status values stay stable."""
from django.utils.translation import get_language, override

from .models import Match


def status_label(status, language=None):
    if status not in Match.Status.values:
        return status
    with override(language or get_language()):
        return str(Match.Status(status).label)
