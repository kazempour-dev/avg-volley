import logging

from django.conf import settings
from django.core.mail import EmailMessage

from ..models import ClubSettings

logger = logging.getLogger(__name__)


def notify_contact(contact):
    """Email the club about a new request.

    The request is already saved and visible in the panel, so a mail outage is
    logged and never shown to the visitor.
    """
    club = ClubSettings.objects.first()
    if not club or not club.contact_email:
        return False
    # Header injection is rejected by Django; newlines cannot reach the subject.
    subject = " ".join(f"[{club.short_name}] {contact.get_kind_display()} – {contact.name}".split())
    message = EmailMessage(
        subject, f"{contact.name} <{contact.email}>\n\n{contact.message}",
        settings.DEFAULT_FROM_EMAIL, [club.contact_email], reply_to=[contact.email],
    )
    try:
        return bool(message.send())
    except Exception:
        logger.exception("Contact notification failed for request %s", contact.pk)
        return False
