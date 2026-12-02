"""send_mail wrapper that records every attempt in EmailLog."""
import logging

from django.core.mail import send_mail

logger = logging.getLogger("apps.content.mail")


def send_logged_mail(subject, message, to, kind="other"):
    """Send one plain-text email to `to` and log the result.

    Never raises: returns True on success, False on failure, so a broken
    SMTP setup can't break checkout or login.
    """
    from .models import EmailLog

    error = ""
    try:
        sent = send_mail(
            subject=subject, message=message, from_email=None,
            recipient_list=[to], fail_silently=False,
        )
        ok = bool(sent)
    except Exception as exc:  # SMTP / auth / network errors
        ok = False
        error = f"{type(exc).__name__}: {exc}"[:2000]
        logger.exception("Email (%s) to %s failed", kind, to)
    try:
        EmailLog.objects.create(
            to=to, subject=subject[:255], kind=kind, success=ok, error=error,
        )
    except Exception:
        logger.exception("Could not write EmailLog row")
    return ok
