from __future__ import annotations

import time
from collections.abc import Callable
from http.client import HTTPException
from typing import Protocol
from urllib.parse import quote
from urllib.request import Request, urlopen
from xml.etree import ElementTree

from .models import Channel, Video


ATOM_NS = "{http://www.w3.org/2005/Atom}"
YT_NS = "{http://www.youtube.com/xml/schemas/2015}"
MEDIA_NS = "{http://search.yahoo.com/mrss/}"
# YouTube's feeds fail now and then, even with a 404 for a channel that exists.
RETRY_DELAYS_SECONDS = (2.0, 5.0)


class TextHttpClient(Protocol):
    def get_text(self, url: str, timeout: float) -> str: ...


class UrllibTextClient:
    def __init__(self, sleep: Callable[[float], None] = time.sleep) -> None:
        self._sleep = sleep

    def get_text(self, url: str, timeout: float) -> str:
        request = Request(url, headers={"User-Agent": "Tube-Rat/0.1"})
        for delay in (*RETRY_DELAYS_SECONDS, None):
            try:
                with urlopen(request, timeout=timeout) as response:
                    return response.read().decode("utf-8")
            except (OSError, HTTPException, UnicodeDecodeError) as error:
                if delay is None:
                    raise RuntimeError(f"could not fetch YouTube feed: {error}") from error
                self._sleep(delay)
        raise AssertionError("unreachable")


def feed_url(channel_id: str) -> str:
    return f"https://www.youtube.com/feeds/videos.xml?channel_id={quote(channel_id, safe='')}"


def fetch_feed(channel: Channel, client: TextHttpClient, timeout: float = 20.0) -> list[Video]:
    return parse_feed(client.get_text(feed_url(channel.id), timeout), channel)


def parse_feed(xml_text: str, channel: Channel) -> list[Video]:
    try:
        root = ElementTree.fromstring(xml_text)
    except ElementTree.ParseError as error:
        raise ValueError(f"could not parse YouTube feed: {error}") from error

    videos: list[Video] = []
    for entry in root.findall(f"{ATOM_NS}entry"):
        video_id = _text(entry, f"{YT_NS}videoId")
        url = _alternate_url(entry)
        if not video_id or not url:
            continue

        feed_name = _text(entry, f"{ATOM_NS}author/{ATOM_NS}name")
        group = entry.find(f"{MEDIA_NS}group")
        description = _text(group, f"{MEDIA_NS}description") if group is not None else ""
        thumbnail = group.find(f"{MEDIA_NS}thumbnail") if group is not None else None
        thumbnail_url = thumbnail.get("url") if thumbnail is not None else None

        videos.append(
            Video(
                id=video_id,
                channel_id=channel.id,
                channel_name=channel.name or feed_name or channel.id,
                title=_text(entry, f"{ATOM_NS}title") or "Untitled video",
                url=url,
                published_at=_text(entry, f"{ATOM_NS}published"),
                description=description,
                thumbnail_url=thumbnail_url,
            )
        )
    return videos


def _alternate_url(entry: ElementTree.Element) -> str:
    for link in entry.findall(f"{ATOM_NS}link"):
        if link.get("rel") in (None, "alternate") and link.get("href"):
            return link.get("href", "")
    return ""


def _text(element: ElementTree.Element | None, path: str) -> str:
    if element is None:
        return ""
    value = element.findtext(path)
    return value.strip() if value else ""
