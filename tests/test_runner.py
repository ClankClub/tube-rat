import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tube_rat.delivery import UrllibJsonClient
from tube_rat.models import Channel, Settings, Video
from tube_rat.runner import run_once
from tube_rat.state import WatchState


VIDEO = Video(
    id="video-1",
    channel_id="UCone",
    channel_name="One",
    title="Video one",
    url="https://www.youtube.com/watch?v=video-1",
    published_at="2026-09-22T00:00:00+00:00",
    description="Description",
    thumbnail_url=None,
)


class RecordingWebhook:
    def __init__(self) -> None:
        self.payloads: list[dict] = []

    def post_json(self, url: str, payload: dict, timeout: float) -> int:
        self.payloads.append(payload)
        return 204


class RejectingWebhook:
    def post_json(self, url: str, payload: dict, timeout: float) -> int:
        return 500


class RunnerTests(unittest.TestCase):
    def settings(self, directory: Path, channels: tuple[Channel, ...] = (Channel("UCone"),)) -> Settings:
        return Settings(
            channels=channels,
            poll_interval_seconds=3600,
            bootstrap_mode="seed",
            state_path=directory / "data/state.json",
            max_seen_videos_per_channel=200,
        )

    def seed_channel(self, settings: Settings, channel_id: str = "UCone") -> None:
        state = WatchState.load(settings.state_path)
        state.seed(channel_id, [])
        state.save(settings.state_path)

    def test_first_poll_seeds_without_delivery(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            settings = self.settings(Path(temp_dir))
            webhook = RecordingWebhook()
            with patch("tube_rat.runner.fetch_feed", return_value=[VIDEO]):
                summary = run_once(settings, object(), webhook, "https://discord.test/hook")

            self.assertEqual(summary.seeded, 1)
            self.assertEqual(summary.delivered, 0)
            self.assertEqual(webhook.payloads, [])
            self.assertEqual(WatchState.load(settings.state_path).seen_ids("UCone"), {"video-1"})

    def test_failed_delivery_remains_unseen_for_retry(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            settings = self.settings(Path(temp_dir))
            self.seed_channel(settings)
            with patch("tube_rat.runner.fetch_feed", return_value=[VIDEO]):
                first = run_once(settings, object(), RejectingWebhook(), "https://discord.test/hook")
                recording = RecordingWebhook()
                second = run_once(settings, object(), recording, "https://discord.test/hook")

            self.assertEqual(first.delivery_failures, 1)
            self.assertEqual(second.delivered, 1)
            self.assertEqual(len(recording.payloads), 1)
            self.assertEqual(WatchState.load(settings.state_path).seen_ids("UCone"), {"video-1"})

    def test_one_feed_failure_does_not_block_healthy_channel(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            settings = self.settings(Path(temp_dir), (Channel("UCbad"), Channel("UCgood")))

            def fetch(channel: Channel, client: object) -> list[Video]:
                if channel.id == "UCbad":
                    raise RuntimeError("feed down")
                return []

            with patch("tube_rat.runner.fetch_feed", side_effect=fetch):
                summary = run_once(settings, object(), RecordingWebhook(), "https://discord.test/hook")

            self.assertEqual(summary.feed_failures, 1)
            self.assertEqual(summary.seeded, 1)
            self.assertTrue(WatchState.load(settings.state_path).is_bootstrapped("UCgood"))
            self.assertFalse(WatchState.load(settings.state_path).is_bootstrapped("UCbad"))

    def test_missing_webhook_keeps_new_video_pending(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            settings = self.settings(Path(temp_dir))
            self.seed_channel(settings)
            with patch("tube_rat.runner.fetch_feed", return_value=[VIDEO]):
                summary = run_once(settings, object(), RecordingWebhook(), None)

            self.assertEqual(summary.pending, 1)
            self.assertEqual(WatchState.load(settings.state_path).seen_ids("UCone"), set())

    def test_malformed_webhook_does_not_stop_later_channels(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            settings = self.settings(Path(temp_dir), (Channel("UCbad"), Channel("UCgood")))
            self.seed_channel(settings, "UCbad")
            self.seed_channel(settings, "UCgood")
            fetched: list[str] = []

            def fetch(channel: Channel, client: object) -> list[Video]:
                fetched.append(channel.id)
                return [VIDEO] if channel.id == "UCbad" else []

            with patch("tube_rat.runner.fetch_feed", side_effect=fetch):
                summary = run_once(settings, object(), UrllibJsonClient(), "this is not a webhook URL")

            self.assertEqual(summary.delivery_failures, 1)
            self.assertEqual(summary.channels_checked, 2)
            self.assertEqual(fetched, ["UCbad", "UCgood"])


if __name__ == "__main__":
    unittest.main()
