from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable


@dataclass
class _ChannelState:
    bootstrapped: bool = False
    seen_video_ids: list[str] = field(default_factory=list)
    # Publish time of the oldest video in the first poll. Anything older is
    # history, even if YouTube shows it later because a newer video was deleted.
    history_before: str | None = None


@dataclass
class WatchState:
    channels: dict[str, _ChannelState] = field(default_factory=dict)

    @classmethod
    def load(cls, path: Path) -> WatchState:
        if not path.exists():
            return cls()
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise ValueError(f"could not load state: {error}") from error

        if not isinstance(raw, dict) or raw.get("version") != 1 or not isinstance(raw.get("channels"), dict):
            raise ValueError("state has an unsupported format")

        channels: dict[str, _ChannelState] = {}
        for channel_id, item in raw["channels"].items():
            if not isinstance(channel_id, str) or not isinstance(item, dict):
                raise ValueError("state has an invalid channel entry")
            bootstrapped = item.get("bootstrapped")
            seen_video_ids = item.get("seen_video_ids")
            if not isinstance(bootstrapped, bool) or not isinstance(seen_video_ids, list):
                raise ValueError("state has an invalid channel entry")
            if not all(isinstance(video_id, str) and video_id for video_id in seen_video_ids):
                raise ValueError("state has an invalid video id")
            history_before = item.get("history_before")
            if history_before is not None and _timestamp(history_before) is None:
                raise ValueError("state has an invalid history_before")
            channels[channel_id] = _ChannelState(
                bootstrapped, _deduplicate(seen_video_ids), history_before
            )
        return cls(channels)

    def is_bootstrapped(self, channel_id: str) -> bool:
        return self.channels.get(channel_id, _ChannelState()).bootstrapped

    def seen_ids(self, channel_id: str) -> set[str]:
        channel = self.channels.get(channel_id)
        return set(channel.seen_video_ids) if channel else set()

    def seed(
        self, channel_id: str, video_ids: Iterable[str], history_before: str | None = None
    ) -> None:
        """Remember a channel's current videos, oldest first."""
        self.channels[channel_id] = _ChannelState(True, _deduplicate(video_ids), history_before)

    def is_history(self, channel_id: str, published_at: str) -> bool:
        """Return whether a video is older than everything in the first poll."""
        channel = self.channels.get(channel_id)
        cutoff = _timestamp(channel.history_before) if channel else None
        published = _timestamp(published_at)
        return cutoff is not None and published is not None and published < cutoff

    def mark_seen(self, channel_id: str, video_id: str, max_seen: int) -> None:
        if max_seen <= 0:
            raise ValueError("max_seen must be positive")
        channel = self.channels.setdefault(channel_id, _ChannelState())
        channel.seen_video_ids = [known_id for known_id in channel.seen_video_ids if known_id != video_id]
        channel.seen_video_ids.append(video_id)
        channel.seen_video_ids = channel.seen_video_ids[-max_seen:]

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": 1,
            "channels": {
                channel_id: {
                    "bootstrapped": channel.bootstrapped,
                    "seen_video_ids": channel.seen_video_ids,
                    **({"history_before": channel.history_before} if channel.history_before else {}),
                }
                for channel_id, channel in sorted(self.channels.items())
            },
        }
        temporary_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=path.parent,
                prefix=f".{path.name}.",
                suffix=".tmp",
                delete=False,
            ) as temporary_file:
                temporary_path = Path(temporary_file.name)
                json.dump(payload, temporary_file, indent=2, sort_keys=True)
                temporary_file.write("\n")
                temporary_file.flush()
                os.fsync(temporary_file.fileno())
            os.replace(temporary_path, path)
            _sync_directory(path.parent)
            temporary_path = None
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)


def _timestamp(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _deduplicate(video_ids: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for video_id in video_ids:
        if video_id not in seen:
            seen.add(video_id)
            result.append(video_id)
    return result


def _sync_directory(directory: Path) -> None:
    if os.name != "posix":
        return
    descriptor = os.open(directory, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
