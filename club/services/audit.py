from ..models import AuditLog


def record(actor, action, detail="", match=None):
    """Append one line to the panel history."""
    return AuditLog.objects.create(
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        action=action, detail=str(detail)[:255], match=match,
    )
