import json
from pathlib import Path
from typing import Any

from .models import Channel, Settings


DEFAULT_POLL_INTERVAL_SECONDS = 3600
DEFAULT_BOOTSTRAP_MODE = "seed"
DEFAULT_STATE_PATH = "data/state.json"
DEFAULT_MAX_SEEN_VIDEOS_PER_CHANNEL = 200


def load_config(path: Path) -> Settings:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except OSError as error:
        raise ValueError(f"could not read config: {path}") from error
    except json.JSONDecodeError as error:
        raise ValueError(f"config is not valid JSON: {error.msg}") from error

    if not isinstance(raw, dict):
        raise ValueError("config must be a JSON object")

    channels = _parse_channels(raw.get("channels", []))
    poll_interval_seconds = _positive_int(
        raw.get("poll_interval_seconds", DEFAULT_POLL_INTERVAL_SECONDS),
        "poll_interval_seconds",
    )
    max_seen_videos_per_channel = _positive_int(
        raw.get("max_seen_videos_per_channel", DEFAULT_MAX_SEEN_VIDEOS_PER_CHANNEL),
        "max_seen_videos_per_channel",
    )
    bootstrap_mode = raw.get("bootstrap_mode", DEFAULT_BOOTSTRAP_MODE)
    if bootstrap_mode != "seed":
        raise ValueError("bootstrap_mode must be 'seed'")

    state_path_value = raw.get("state_path", DEFAULT_STATE_PATH)
    if not isinstance(state_path_value, str) or not state_path_value.strip():
        raise ValueError("state_path must be a non-empty string")
    state_path = Path(state_path_value)
    if not state_path.is_absolute():
        state_path = path.parent / state_path

    return Settings(
        channels=channels,
        poll_interval_seconds=poll_interval_seconds,
        bootstrap_mode=bootstrap_mode,
        state_path=state_path,
        max_seen_videos_per_channel=max_seen_videos_per_channel,
    )


def _parse_channels(value: Any) -> tuple[Channel, ...]:
    if not isinstance(value, list):
        raise ValueError("channels must be a list")

    channels: list[Channel] = []
    seen_ids: set[str] = set()
    for index, item in enumerate(value):
        if not isinstance(item, dict):
            raise ValueError(f"channels[{index}] must be an object")

        channel_id = item.get("id")
        if not isinstance(channel_id, str) or not channel_id.strip():
            raise ValueError(f"channels[{index}].id must be a non-empty string")
        channel_id = channel_id.strip()
        if channel_id in seen_ids:
            raise ValueError(f"duplicate channel id: {channel_id}")
        seen_ids.add(channel_id)

        name = item.get("name")
        if name is not None and (not isinstance(name, str) or not name.strip()):
            raise ValueError(f"channels[{index}].name must be a non-empty string when supplied")
        if isinstance(name, str):
            name = name.strip()

        enabled = item.get("enabled", True)
        if not isinstance(enabled, bool):
            raise ValueError(f"channels[{index}].enabled must be true or false")
        channels.append(Channel(id=channel_id, name=name, enabled=enabled))

    return tuple(channels)


def _positive_int(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{name} must be a positive integer")
    return value
