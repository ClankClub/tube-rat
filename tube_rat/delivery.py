from __future__ import annotations

import json
import time
from collections.abc import Callable
from http.client import HTTPException
from typing import Protocol
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .models import Video


TITLE_LIMIT = 256
DESCRIPTION_LIMIT = 4096
AUTHOR_LIMIT = 256
# Discord allows a webhook only a few posts per second. Wait out short limits
# here; leave long ones to the next poll.
MAX_RATE_LIMIT_WAITS = 5
MAX_RATE_LIMIT_WAIT_SECONDS = 30.0


class DeliveryRejected(RuntimeError):
    """Discord will never accept this message, however often it is sent."""


class JsonHttpClient(Protocol):
    def post_json(self, url: str, payload: dict, timeout: float) -> int: ...


class UrllibJsonClient:
    def __init__(self, sleep: Callable[[float], None] = time.sleep) -> None:
        self._sleep = sleep

    def post_json(self, url: str, payload: dict, timeout: float) -> int:
        waits = 0
        while True:
            try:
                request = Request(
                    url,
                    data=json.dumps(payload).encode("utf-8"),
                    method="POST",
                    headers={"Content-Type": "application/json", "User-Agent": "Tube-Rat/0.1"},
                )
                with urlopen(request, timeout=timeout) as response:
                    return response.status
            except HTTPError as error:
                delay = _retry_after(error)
                if delay is None or waits == MAX_RATE_LIMIT_WAITS:
                    return error.code
            except (URLError, HTTPException, ValueError, OSError) as error:
                # The original message can hold the webhook URL, which is a
                # secret, so pass on only what kind of failure it was.
                kind = type(getattr(error, "reason", error)).__name__
                raise RuntimeError(f"could not reach Discord webhook ({kind})") from None
            waits += 1
            self._sleep(delay)


def _retry_after(error: HTTPError) -> float | None:
    """Return how long a 429 asks us to wait, if it is worth waiting."""
    if error.code != 429:
        return None
    try:
        delay = float((error.headers or {}).get("Retry-After", ""))
    except ValueError:
        return None
    return delay if 0 <= delay <= MAX_RATE_LIMIT_WAIT_SECONDS else None


def build_discord_payload(video: Video) -> dict:
    embed: dict[str, object] = {
        "title": _truncate(video.title, TITLE_LIMIT),
        "url": video.url,
        "author": {"name": _truncate(video.channel_name, AUTHOR_LIMIT)},
    }
    if video.published_at:
        embed["timestamp"] = video.published_at
    if video.description:
        embed["description"] = _truncate(video.description, DESCRIPTION_LIMIT)
    if video.thumbnail_url:
        embed["thumbnail"] = {"url": video.thumbnail_url}
    return {"embeds": [embed]}


def send_discord(
    webhook_url: str,
    payload: dict,
    client: JsonHttpClient,
    timeout: float = 20.0,
) -> None:
    status = client.post_json(webhook_url, payload, timeout)
    if status == 400:
        raise DeliveryRejected("Discord rejected the message (HTTP 400)")
    if not 200 <= status < 300:
        raise RuntimeError(f"Discord webhook returned HTTP {status}")


def _truncate(value: str, limit: int) -> str:
    return value[:limit]
