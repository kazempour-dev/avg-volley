"""Emails about new messages. Everything is saved first, so a mail outage is
logged and never shown to the visitor."""
import logging

from django.conf import settings
from django.core.mail import EmailMessage
from django.utils.translation import gettext as _

from ..models import ClubSettings

logger = logging.getLogger(__name__)


def _send(subject, body, recipients, reply_to=()):
    # Header injection is rejected by Django; newlines cannot reach the subject.
    message = EmailMessage(" ".join(subject.split()), body, settings.DEFAULT_FROM_EMAIL, recipients, reply_to=reply_to)
    try:
        return bool(message.send())
    except Exception:
        logger.exception("Email could not be sent")
        return False


def _club_and_recipients():
    club = ClubSettings.objects.first() or ClubSettings()
    return club, settings.CONTACT_RECIPIENTS or [address for address in [club.contact_email] if address]


def _confirm(club, recipients, name, email):
    """Tell the visitor in their language. Their text is not repeated: anybody
    can type a stranger's address into the form."""
    _send(
        f"[{club.short_name}] {_("We received your message")}",
        f"{_("Hello")} {name},\n\n{_("Thank you! We received your message and will reply by email.")}\n\n{club.name}",
        [email], recipients[:1],
    )


def notify_contact(contact):
    """Email the club, with replies going to the visitor, then confirm."""
    club, recipients = _club_and_recipients()
    if not recipients:
        return False
    sent = _send(
        f"[{club.short_name}] {contact.get_kind_display()} – {contact.name}",
        f"{contact.name} <{contact.email}>\n\n{contact.message}", recipients, [contact.email],
    )
    if sent:
        _confirm(club, recipients, contact.name, contact.email)
    return sent


def notify_application(application, panel_url):
    """Personal data stays in the panel; the email only says that it is there."""
    club, recipients = _club_and_recipients()
    if not recipients:
        return False
    sent = _send(f"[{club.short_name}] {_("New membership application")}", panel_url, recipients)
    if sent:
        _confirm(club, recipients, application.first_name, application.email)
    return sent
