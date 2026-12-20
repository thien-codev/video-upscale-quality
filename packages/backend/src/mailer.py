"""Outgoing email with swappable backends.

EMAIL_BACKEND:
  console  log the message (default, for development)
  smtp     send through SMTP_HOST (e.g. a sandbox such as Mailtrap, or SES/SendGrid SMTP)
  memory   keep messages in `outbox` (tests)
"""

from __future__ import annotations

import logging
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage

from .config import get_settings

logger = logging.getLogger(__name__)


@dataclass
class Mail:
    to: str
    subject: str
    text: str


# Messages sent with EMAIL_BACKEND=memory
outbox: list[Mail] = []


def send_mail(to: str, subject: str, text: str) -> None:
    settings = get_settings()
    backend = (settings.email_backend or "console").lower()
    mail = Mail(to=to, subject=subject, text=text)

    if backend == "memory":
        outbox.append(mail)
        return
    if backend == "console":
        logger.info("email (console backend)", extra={"to": to, "subject": subject, "body": text})
        return
    if backend != "smtp":
        raise RuntimeError(f"Unknown EMAIL_BACKEND: {settings.email_backend}")

    msg = EmailMessage()
    msg["From"] = settings.email_from
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(text)
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
        if settings.smtp_use_tls:
            smtp.starttls()
        if settings.smtp_username:
            smtp.login(settings.smtp_username, settings.smtp_password or "")
        smtp.send_message(msg)
    logger.info("email sent", extra={"to": to, "subject": subject})
