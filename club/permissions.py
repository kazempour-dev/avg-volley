"""Panel roles. A superuser holds every role."""
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.utils.translation import gettext_lazy as _

CLUB, SPORTS, MEDIA = "Club manager", "Sports manager", "Media manager"
ADMINISTRATOR = "Administrator"  # a superuser; never a group
ANY_MANAGER = frozenset({CLUB, SPORTS, MEDIA})
SPORT_EDITORS = frozenset({CLUB, SPORTS})
CLUB_MANAGERS = frozenset({CLUB})
CONTENT_EDITORS = frozenset({CLUB, MEDIA})
ADMINISTRATORS = frozenset({ADMINISTRATOR})
ROLE_LABELS = {
    SPORTS: _("Sports: matches, results, players, training"),
    MEDIA: _("Media: news, photos, partners, texts"),
    CLUB: _("Club: everything except accounts"),
    ADMINISTRATOR: _("Administrator: everything, including accounts"),
}


def roles_of(user):
    if not user.is_authenticated:
        return frozenset()
    if user.is_superuser:
        return ANY_MANAGER | ADMINISTRATORS
    if not hasattr(user, "_panel_roles"):
        user._panel_roles = frozenset(user.groups.values_list("name", flat=True)) & ANY_MANAGER
    return user._panel_roles


def role_labels(user):
    """What the accounts page says about a user: administrators need no list."""
    roles = roles_of(user)
    if ADMINISTRATOR in roles:
        return [ROLE_LABELS[ADMINISTRATOR]]
    return [label for role, label in ROLE_LABELS.items() if role in roles]


def has_role(user, allowed):
    return bool(roles_of(user) & allowed)


def role_required(allowed):
    """Send anonymous visitors to the login page and refuse other roles (403)."""
    def decorator(view):
        @wraps(view)
        @login_required
        def wrapper(request, *args, **kwargs):
            if not has_role(request.user, allowed):
                raise PermissionDenied
            return view(request, *args, **kwargs)
        return wrapper
    return decorator
