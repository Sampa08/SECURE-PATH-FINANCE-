"""
Utility to write audit log entries from anywhere in the codebase.

Usage:
    from apps.audit.utils import log_action

    log_action(
        actor=request.user,
        action="loan.approved",
        target=loan_application,          # any model instance
        before={"status": "inspected"},
        after={"status": "offer_made"},
        request=request,                  # optional, supplies IP
    )
"""

import threading
from .models import AuditLog

_request_local = threading.local()


def get_current_request():
    """Return the request stored by AuditMiddleware, if any."""
    return getattr(_request_local, "request", None)


def log_action(
    action: str,
    actor=None,
    target=None,
    before: dict = None,
    after: dict = None,
    request=None,
    extra: dict = None,
):
    request = request or get_current_request()

    target_model = ""
    target_id = ""
    if target is not None:
        target_model = target.__class__.__name__
        target_id = str(getattr(target, "pk", ""))

    ip = None
    if request is not None:
        ip = _get_client_ip(request)
        if actor is None and request.user.is_authenticated:
            actor = request.user

    AuditLog.objects.create(
        actor=actor,
        action=action,
        target_model=target_model,
        target_id=target_id,
        before_state=before,
        after_state=after,
        ip_address=ip,
        extra=extra,
    )


def _get_client_ip(request) -> str:
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")
