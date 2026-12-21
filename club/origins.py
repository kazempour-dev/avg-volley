"""Absolute URLs that are right whichever host served the request."""
from django.conf import settings


def _origin(request, host):
    # Read the port from the Host header. SERVER_PORT is gunicorn's internal
    # port behind nginx and must never reach a visitor.
    port = request.get_host().rpartition(":")[2]
    suffix = f":{port}" if port.isdigit() and port not in ("80", "443") else ""
    return f"{request.scheme}://{host}{suffix}"


def public_origin(request):
    return _origin(request, settings.PUBLIC_HOSTS[0])


def public_url(request, path):
    return public_origin(request) + path


def panel_url(request, path):
    return _origin(request, settings.PANEL_HOSTS[0]) + path
