"""Panel roles. A superuser holds every role."""
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied

CLUB, SPORTS, MEDIA = "Club manager", "Sports manager", "Media manager"
ANY_MANAGER = frozenset({CLUB, SPORTS, MEDIA})
SPORT_EDITORS = frozenset({CLUB, SPORTS})
CLUB_MANAGERS = frozenset({CLUB})
CONTENT_EDITORS = frozenset({CLUB, MEDIA})


def roles_of(user):
    if not user.is_authenticated:
        return frozenset()
    if user.is_superuser:
        return ANY_MANAGER
    if not hasattr(user, "_panel_roles"):
        user._panel_roles = frozenset(user.groups.values_list("name", flat=True)) & ANY_MANAGER
    return user._panel_roles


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
