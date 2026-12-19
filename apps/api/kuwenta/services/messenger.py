"""Meta Messenger Platform helpers: signature check, attachment download, replies."""

import hashlib
import hmac
import logging

import httpx

from ..config import get_settings

log = logging.getLogger("kuwenta.messenger")
GRAPH = "https://graph.facebook.com/v21.0"


def verify_signature(body: bytes, header: str | None) -> bool:
    secret = get_settings().messenger_app_secret
    if not secret:
        return False
    if not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header.removeprefix("sha256="))


def download_attachment(url: str) -> tuple[bytes, str | None]:
    # Only fetch from Meta's CDNs.
    host = httpx.URL(url).host
    if not (host.endswith(".fbcdn.net") or host.endswith(".fbsbx.com") or host.endswith(".facebook.com")):
        raise ValueError(f"Refusing to download attachment from {host}")
    r = httpx.get(url, timeout=30, follow_redirects=True)
    r.raise_for_status()
    return r.content, r.headers.get("content-type")


def send_text(psid: str, text: str) -> None:
    token = get_settings().messenger_page_token
    if not token:
        log.info("[messenger disabled] to %s: %s", psid, text)
        return
    try:
        httpx.post(
            f"{GRAPH}/me/messages",
            params={"access_token": token},
            json={"recipient": {"id": psid}, "messaging_type": "RESPONSE", "message": {"text": text[:1900]}},
            timeout=15,
        ).raise_for_status()
    except httpx.HTTPError:
        log.exception("failed to send Messenger reply")
