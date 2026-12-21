"""Creating, scheduling, postponing and publishing fixtures."""
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify

from ..models import Match
from .audit import record
from .results import lock_match

EDITABLE_FIELDS = ("home_team", "away_team", "venue", "starts_at", "status", "published", "report")


def build_slug(match):
    """Readable, unique and stable address such as avg-geneve-leman-2027-01-16."""
    day = timezone.localtime(match.starts_at).date().isoformat()
    names = slugify(f"{match.home_team} {match.away_team}")[:35].strip("-") or "match"
    base = slug = f"{names}-{day}"
    counter = 2
    while Match.objects.filter(slug=slug).exists():
        slug = f"{base}-{counter}"
        counter += 1
    return slug


@transaction.atomic
def create_fixture(match, user):
    match.slug = build_slug(match)
    match.save()
    record(user, "match.create", match, match)
    return match


@transaction.atomic
def update_fixture(pk, data, user, expected_version):
    """Apply cleaned form data to a locked match and bump its version."""
    match = lock_match(pk, expected_version)
    for field in EDITABLE_FIELDS:
        if field in data:
            setattr(match, field, data[field])
    match.version += 1
    match.save()
    record(user, "match.update", f"{match} [{match.status}]", match)
    return match
