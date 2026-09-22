from __future__ import annotations

import json
from typing import Protocol
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .models import Video


TITLE_LIMIT = 256
DESCRIPTION_LIMIT = 4096


class JsonHttpClient(Protocol):
    def post_json(self, url: str, payload: dict, timeout: float) -> int: ...


class UrllibJsonClient:
    def post_json(self, url: str, payload: dict, timeout: float) -> int:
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
            return error.code
        except (URLError, ValueError, OSError) as error:
            raise RuntimeError(f"could not reach Discord webhook: {error}") from error


def build_discord_payload(video: Video) -> dict:
    embed: dict[str, object] = {
        "title": _truncate(video.title, TITLE_LIMIT),
        "url": video.url,
        "author": {"name": video.channel_name},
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
    if not 200 <= status < 300:
        raise RuntimeError(f"Discord webhook returned HTTP {status}")


def _truncate(value: str, limit: int) -> str:
    return value[:limit]
