"""Opt-in notices for fixed demo recipients. The delivery code never receives a visit."""

import asyncio
import re
import smtplib
import ssl
from email.message import EmailMessage
from typing import Literal

import httpx
from pydantic import Field, SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

type Channel = Literal["email", "whatsapp"]
NOTICE = "A demo report is ready. Please sign in to the local dashboard to review it."
_MAILBOX = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")


class NotificationSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="OPD_NOTIFY_", hide_input_in_errors=True, env_ignore_empty=True
    )
    enabled: bool = False
    smtp_host: str = ""
    smtp_port: int = Field(default=465, ge=1, le=65535)
    smtp_user: SecretStr = SecretStr("")
    smtp_password: SecretStr = SecretStr("")
    email_to: SecretStr = SecretStr("")
    whatsapp_token: SecretStr = SecretStr("")
    whatsapp_phone_id: SecretStr = SecretStr("")
    whatsapp_to: SecretStr = SecretStr("")
    whatsapp_version: str = ""

    def channels(self) -> list[Channel]:
        allowed: list[Channel] = []
        if not self.enabled:
            return allowed
        if (
            re.fullmatch(r"[A-Za-z0-9.-]+", self.smtp_host)
            and _MAILBOX.fullmatch(self.smtp_user.get_secret_value())
            and _MAILBOX.fullmatch(self.email_to.get_secret_value())
            and self.smtp_password.get_secret_value().strip()
        ):
            allowed.append("email")
        if (
            re.fullmatch(r"v[0-9]{1,3}\.[0-9]+", self.whatsapp_version)
            and re.fullmatch(r"[0-9]{1,32}", self.whatsapp_phone_id.get_secret_value())
            and re.fullmatch(r"[1-9][0-9]{6,14}", self.whatsapp_to.get_secret_value())
            and self.whatsapp_token.get_secret_value().strip()
        ):
            allowed.append("whatsapp")
        return allowed


def configuration() -> NotificationSettings:
    try:
        return NotificationSettings()
    except ValidationError:
        # Bad optional settings cannot take down a screening or leak a credential.
        return NotificationSettings.model_construct(enabled=False)


class DeliveryError(Exception):
    """A provider may already have accepted the notice. Never retry automatically."""


def _email(settings: NotificationSettings) -> None:
    sender = settings.smtp_user.get_secret_value()
    message = EmailMessage()
    message["From"] = sender
    message["To"] = settings.email_to.get_secret_value()
    message["Subject"] = "Demo report ready"
    message.set_content(NOTICE)
    with smtplib.SMTP_SSL(
        settings.smtp_host, settings.smtp_port, context=ssl.create_default_context(), timeout=5
    ) as client:
        client.login(sender, settings.smtp_password.get_secret_value())
        if client.send_message(message):
            raise DeliveryError


async def _whatsapp(settings: NotificationSettings) -> None:
    phone_id = settings.whatsapp_phone_id.get_secret_value()
    url = f"https://graph.facebook.com/{settings.whatsapp_version}/{phone_id}/messages"
    payload = {
        "messaging_product": "whatsapp",
        "to": settings.whatsapp_to.get_secret_value(),
        "type": "text",
        "text": {"preview_url": False, "body": NOTICE},
    }
    async with httpx.AsyncClient(timeout=8, trust_env=False, follow_redirects=False) as client:
        response = await client.post(
            url,
            json=payload,
            headers={"Authorization": "Bearer " + settings.whatsapp_token.get_secret_value()},
        )
        response.raise_for_status()
        if not response.json()["messages"][0]["id"]:
            raise DeliveryError


async def deliver(settings: NotificationSettings, channel: Channel) -> None:
    if channel not in settings.channels():
        raise DeliveryError
    try:
        if channel == "email":
            await asyncio.to_thread(_email, settings)
        else:
            await _whatsapp(settings)
    except (OSError, ValueError, KeyError, IndexError, TypeError, httpx.HTTPError):
        raise DeliveryError from None
