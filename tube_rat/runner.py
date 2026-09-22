from __future__ import annotations

from .delivery import JsonHttpClient, build_discord_payload, send_discord
from .models import RunSummary, Settings
from .state import WatchState
from .youtube import TextHttpClient, fetch_feed


def run_once(
    settings: Settings,
    feed_client: TextHttpClient,
    webhook_client: JsonHttpClient,
    webhook_url: str | None,
) -> RunSummary:
    state = WatchState.load(settings.state_path)
    summary = RunSummary()
    state_changed = False

    for channel in settings.channels:
        if not channel.enabled:
            continue
        summary.channels_checked += 1
        try:
            videos = fetch_feed(channel, feed_client)
        except (RuntimeError, ValueError, OSError):
            summary.feed_failures += 1
            continue

        if not state.is_bootstrapped(channel.id):
            state.seed(channel.id, (video.id for video in videos))
            summary.seeded += 1
            state_changed = True
            continue

        seen_ids = state.seen_ids(channel.id)
        queued_ids: set[str] = set()
        unseen_videos = []
        for video in reversed(videos):
            if video.id not in seen_ids and video.id not in queued_ids:
                unseen_videos.append(video)
                queued_ids.add(video.id)

        for video in unseen_videos:
            if not webhook_url:
                summary.pending += 1
                continue
            try:
                send_discord(webhook_url, build_discord_payload(video), webhook_client)
            except RuntimeError:
                summary.delivery_failures += 1
                break
            state.mark_seen(channel.id, video.id, settings.max_seen_videos_per_channel)
            seen_ids.add(video.id)
            summary.delivered += 1
            state_changed = True

    if state_changed:
        state.save(settings.state_path)
    return summary
