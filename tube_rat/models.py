from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Channel:
    id: str
    name: str | None = None
    enabled: bool = True


@dataclass(frozen=True)
class Video:
    id: str
    channel_id: str
    channel_name: str
    title: str
    url: str
    published_at: str
    description: str
    thumbnail_url: str | None = None


@dataclass(frozen=True)
class Settings:
    channels: tuple[Channel, ...]
    poll_interval_seconds: int
    bootstrap_mode: str
    state_path: Path
    max_seen_videos_per_channel: int


@dataclass
class RunSummary:
    channels_checked: int = 0
    seeded: int = 0
    delivered: int = 0
    pending: int = 0
    feed_failures: int = 0
    delivery_failures: int = 0
