"""
Business logic for accounts — OTP lifecycle, NRC verification decisions.
Views stay thin; all state changes live here.
"""

from django.utils import timezone

from .models import OTPCode, NRCDocument, User
from .sms import send_sms
from apps.audit.utils import log_action


# ---------------------------------------------------------------------------
# OTP
# ---------------------------------------------------------------------------

def issue_otp(user: User) -> OTPCode:
    """Invalidate any live OTPs for this user, then create a fresh one."""
    OTPCode.objects.filter(user=user, is_used=False).update(is_used=True)
    otp = OTPCode.objects.create(user=user)
    send_sms(
        phone=user.phone,
        message=f"Your Secure Path Finance verification code is: {otp.code}. "
                f"It expires in {_otp_expiry_minutes()} minutes. Do not share it.",
    )
    return otp


def verify_otp(user: User, code: str) -> tuple[bool, str]:
    """
    Validate the submitted OTP code.
    Returns (True, "") on success or (False, reason) on failure.
    """
    otp = (
        OTPCode.objects.filter(user=user, is_used=False)
        .order_by("-created_at")
        .first()
    )
    if otp is None:
        return False, "No active OTP found. Request a new one."
    if otp.is_expired:
        return False, "OTP has expired. Request a new one."
    if otp.code != code.strip():
        return False, "Incorrect code."

    otp.is_used = True
    otp.save(update_fields=["is_used"])

    if not user.is_phone_verified:
        user.is_phone_verified = True
        user.save(update_fields=["is_phone_verified"])

    log_action(action="account.phone_verified", actor=user, target=user)
    return True, ""


def _otp_expiry_minutes():
    from django.conf import settings
    return getattr(settings, "OTP_EXPIRY_MINUTES", 10)


# ---------------------------------------------------------------------------
# NRC Verification
# ---------------------------------------------------------------------------

def approve_nrc(nrc: NRCDocument, reviewer: User) -> None:
    before = {"status": nrc.status}
    nrc.status = NRCDocument.APPROVED
    nrc.verified_at = timezone.now()
    nrc.verified_by = reviewer
    nrc.rejection_reason = ""
    nrc.save(update_fields=["status", "verified_at", "verified_by", "rejection_reason"])

    nrc.user.is_nrc_verified = True
    nrc.user.save(update_fields=["is_nrc_verified"])

    log_action(
        action="account.nrc_approved",
        actor=reviewer,
        target=nrc,
        before=before,
        after={"status": NRCDocument.APPROVED},
    )

    send_sms(
        phone=nrc.user.phone,
        message="Your NRC has been verified on Secure Path Finance. "
                "You can now apply for a loan.",
    )


def reject_nrc(nrc: NRCDocument, reviewer: User, reason: str) -> None:
    before = {"status": nrc.status}
    nrc.status = NRCDocument.REJECTED
    nrc.verified_at = timezone.now()
    nrc.verified_by = reviewer
    nrc.rejection_reason = reason
    nrc.save(update_fields=["status", "verified_at", "verified_by", "rejection_reason"])

    nrc.user.is_nrc_verified = False
    nrc.user.save(update_fields=["is_nrc_verified"])

    log_action(
        action="account.nrc_rejected",
        actor=reviewer,
        target=nrc,
        before=before,
        after={"status": NRCDocument.REJECTED, "reason": reason},
    )

    send_sms(
        phone=nrc.user.phone,
        message=f"Your NRC verification was unsuccessful. Reason: {reason}. "
                f"Please log in and re-submit corrected documents.",
    )
