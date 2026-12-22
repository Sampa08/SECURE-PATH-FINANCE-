"""
SMS sending abstraction.

SMS_BACKEND = 'console'        → prints to stdout (dev)
SMS_BACKEND = 'africastalking' → sends real SMS via Africa's Talking
SMS_BACKEND = 'zambox'         → sends real SMS via Zambox (zambox.zambrite.com)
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
    if backend == "zambox":
        return _send_zambox(phone, message)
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


def _send_zambox(phone: str, message: str) -> bool:
    """
    Send via Zambox (zambox.zambrite.com).

    POST /api/messaging/v1/sms/send with a Bearer API key.
    Returns True when the message is accepted (HTTP 201, status 'queued').
    Failed messages are refunded by Zambox automatically.
    """
    try:
        import requests
    except ImportError:
        logger.error("Zambox backend requires the 'requests' package. pip install requests")
        return False

    url = settings.ZAMBOX_API_URL.rstrip("/") + "/api/messaging/v1/sms/send"
    payload = {"to": phone, "body": message}
    sender_id = getattr(settings, "ZAMBOX_SENDER_ID", "")
    if sender_id:
        payload["senderId"] = sender_id

    try:
        response = requests.post(
            url,
            json=payload,
            headers={
                "Authorization": f"Bearer {settings.ZAMBOX_API_KEY}",
                "Content-Type": "application/json",
            },
            timeout=10,
        )
    except Exception as exc:
        logger.error("Zambox SMS request failed: %s", exc)
        return False

    if response.status_code == 201:
        return True

    if response.status_code == 402:
        logger.error(
            "Zambox SMS refused — insufficient wallet balance. Top up at the Zambox dashboard. %s",
            response.text,
        )
    else:
        logger.warning("Zambox SMS error %s: %s", response.status_code, response.text)
    return False
