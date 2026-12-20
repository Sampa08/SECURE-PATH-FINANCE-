"""
SMS sending abstraction.

SMS_BACKEND = 'console'        → prints to stdout (dev)
SMS_BACKEND = 'africastalking' → sends real SMS via Africa's Talking
"""

import logging
from django.conf import settings

logger = logging.getLogger(__name__)


def send_sms(phone: str, message: str) -> bool:
    """
    Send an SMS. Returns True on success, False on failure.
    phone should be in E.164 format, e.g. +260971234567
    """
    backend = getattr(settings, "SMS_BACKEND", "console")
    if backend == "africastalking":
        return _send_africastalking(phone, message)
    return _send_console(phone, message)


def _send_console(phone: str, message: str) -> bool:
    print(f"\n{'='*60}")
    print(f"[SMS → {phone}]")
    print(message)
    print(f"{'='*60}\n")
    return True


def _send_africastalking(phone: str, message: str) -> bool:
    try:
        import africastalking
        africastalking.initialize(
            username=settings.AT_USERNAME,
            api_key=settings.AT_API_KEY,
        )
        sms = africastalking.SMS
        response = sms.send(message, [phone], sender_id=settings.AT_SENDER_ID)
        recipients = response.get("SMSMessageData", {}).get("Recipients", [])
        if recipients and recipients[0].get("statusCode") == 101:
            return True
        logger.warning("AT SMS unexpected response: %s", response)
        return False
    except Exception as exc:
        logger.error("Africa's Talking SMS error: %s", exc)
        return False
