"""Absolute URLs on the public host, whichever host served the request."""
from django.conf import settings


def public_origin(request):
    # Read the port from the Host header. SERVER_PORT is gunicorn's internal
    # port behind nginx and must never reach a visitor.
    port = request.get_host().rpartition(":")[2]
    suffix = f":{port}" if port.isdigit() and port not in ("80", "443") else ""
    return f"{request.scheme}://{settings.PUBLIC_HOSTS[0]}{suffix}"


def public_url(request, path):
    return public_origin(request) + path
