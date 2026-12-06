import base64
import logging
from email.utils import parseaddr
import requests
from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend

logger = logging.getLogger(__name__)
BREVO_API_URL = "https://api.brevo.com/v3/smtp/email"


def _format_address(raw_address):
    """Parse an email string into Brevo's {email, name?} dict."""
    name, addr = parseaddr(raw_address or "")
    entry = {"email": addr or raw_address}
    if name:
        entry["name"] = name
    return entry


class BrevoEmailBackend(BaseEmailBackend):
    """Send Django EmailMessage objects over Brevo's HTTPS v3 API (port 443)."""

    def send_messages(self, email_messages):
        if not email_messages:
            return 0

        api_key = getattr(settings, "BREVO_API_KEY", "")
        if not api_key:
            if self.fail_silently:
                return 0
            raise ValueError("BREVO_API_KEY is not configured.")

        headers = {
            "accept": "application/json",
            "api-key": api_key,
            "content-type": "application/json",
        }
        sent_count = 0

        for message in email_messages:
            try:
                payload = self._build_payload(message)
                response = requests.post(BREVO_API_URL, json=payload, headers=headers, timeout=15)
                if response.status_code >= 400:
                    raise RuntimeError(f"Brevo API error ({response.status_code}): {response.text}")
                sent_count += 1
            except Exception as exc:
                logger.error("Failed to send email via Brevo: %s", exc)
                if not self.fail_silently:
                    raise

        return sent_count

    def _build_payload(self, message):
        sender_raw = message.from_email or settings.DEFAULT_FROM_EMAIL
        payload = {
            "sender": _format_address(sender_raw),
            "to": [_format_address(addr) for addr in message.to],
            "subject": message.subject or "",
        }

        if message.cc:
            payload["cc"] = [_format_address(addr) for addr in message.cc]
        if message.bcc:
            payload["bcc"] = [_format_address(addr) for addr in message.bcc]
        if message.reply_to:
            payload["replyTo"] = _format_address(message.reply_to[0])

        html_content = None
        text_content = None
        if getattr(message, "content_subtype", "plain") == "html":
            html_content = message.body
        else:
            text_content = message.body
            for alt_content, mimetype in getattr(message, "alternatives", []):
                if mimetype == "text/html":
                    html_content = alt_content
                    break

        if html_content:
            payload["htmlContent"] = html_content
        if text_content:
            payload["textContent"] = text_content

        attachments = []
        for attachment in getattr(message, "attachments", []):
            if isinstance(attachment, tuple) and len(attachment) >= 2:
                filename, content = attachment[0], attachment[1]
                raw_bytes = content.encode("utf-8") if isinstance(content, str) else content
                attachments.append({
                    "name": filename or "attachment",
                    "content": base64.b64encode(raw_bytes).decode("ascii"),
                })
        if attachments:
            payload["attachment"] = attachments

        return payload
