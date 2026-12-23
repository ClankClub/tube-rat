from __future__ import annotations

import sys
from datetime import datetime, timezone

from .delivery import DeliveryRejected, JsonHttpClient, build_discord_payload, send_discord
from .models import Channel, RunSummary, Settings, Video
from .state import WatchState
from .youtube import TextHttpClient, fetch_feed


# A feed holds about 15 videos. Remembering fewer than it shows would forget
# videos that are still listed and post them again on every poll.
MIN_SEEN_VIDEOS = 50


def run_once(
    settings: Settings,
    feed_client: TextHttpClient,
    webhook_client: JsonHttpClient,
    webhook_url: str | None,
) -> RunSummary:
    state = WatchState.load(settings.state_path)
    summary = RunSummary()
    max_seen = max(settings.max_seen_videos_per_channel, MIN_SEEN_VIDEOS)

    for channel in settings.channels:
        if not channel.enabled:
            continue
        summary.channels_checked += 1
        try:
            videos = fetch_feed(channel, feed_client)
        except (RuntimeError, ValueError, OSError) as error:
            summary.feed_failures += 1
            _log_failure(channel, error)
            continue

        if not state.is_bootstrapped(channel.id):
            state.seed(
                channel.id,
                (video.id for video in reversed(videos)),
                _oldest_publish_time(videos),
            )
            state.save(settings.state_path)
            summary.seeded += 1
            continue

        seen_ids = state.seen_ids(channel.id)
        queued_ids: set[str] = set()
        unseen_videos = []
        for video in reversed(videos):
            if state.is_history(channel.id, video.published_at):
                continue
            if video.id not in seen_ids and video.id not in queued_ids:
                unseen_videos.append(video)
                queued_ids.add(video.id)

        for video in unseen_videos:
            if not webhook_url:
                summary.pending += 1
                continue
            try:
                _deliver(webhook_url, video, webhook_client)
            except DeliveryRejected as error:
                # Discord refuses this one message. The rest can still go out.
                summary.delivery_failures += 1
                _log_failure(channel, error, video)
                continue
            except RuntimeError as error:
                summary.delivery_failures += 1
                _log_failure(channel, error, video)
                break
            # Save after every post. If the run dies later, the videos already
            # posted must not go out again.
            state.mark_seen(channel.id, video.id, max_seen)
            state.save(settings.state_path)
            summary.delivered += 1

    return summary


def _deliver(webhook_url: str, video: Video, client: JsonHttpClient) -> None:
    try:
        send_discord(webhook_url, build_discord_payload(video), client)
    except DeliveryRejected:
        # Discord disliked something in the embed; the bare link always works.
        send_discord(webhook_url, {"content": video.url, "allowed_mentions": {"parse": []}}, client)


def _oldest_publish_time(videos: list[Video]) -> str | None:
    if not videos:
        # Either a new channel or a feed that came back empty by mistake. If
        # videos appear later, only those published from now on are new.
        return datetime.now(timezone.utc).isoformat(timespec="seconds")
    times = [video.published_at for video in videos if video.published_at]
    return min(times, default=None)


def _log_failure(channel: Channel, error: Exception, video: Video | None = None) -> None:
    where = f"{channel.name or channel.id}" + (f", video {video.id}" if video else "")
    print(f"Tube Rat: {where}: {error}", file=sys.stderr)
