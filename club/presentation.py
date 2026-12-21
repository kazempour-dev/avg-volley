"""Presentation-only labels; database status values stay stable API values."""
from django.utils.translation import get_language


STATUS_LABELS = {
    "fr": {"scheduled": "À venir", "postponed": "Reporté", "cancelled": "Annulé", "finished": "Terminé"},
    "en": {"scheduled": "Scheduled", "postponed": "Postponed", "cancelled": "Cancelled", "finished": "Finished"},
    "de": {"scheduled": "Geplant", "postponed": "Verschoben", "cancelled": "Abgesagt", "finished": "Beendet"},
    "fa": {"scheduled": "برنامه‌ریزی‌شده", "postponed": "به‌تعویق‌افتاده", "cancelled": "لغوشده", "finished": "پایان‌یافته"},
}


def status_label(status, language=None):
    """Return the UI label for an unchanged Match.status storage value."""
    language = language or get_language() or "fr"
    return STATUS_LABELS.get(language, STATUS_LABELS["fr"]).get(status, status)
