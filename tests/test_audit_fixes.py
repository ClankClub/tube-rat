"""Regressions for repeated, false and stuck notifications."""

import http.client
import http.server
import json
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from tube_rat.delivery import UrllibJsonClient
from tube_rat.models import Channel, Settings, Video
from tube_rat.runner import run_once
from tube_rat.state import WatchState
from tube_rat.youtube import UrllibTextClient

HOOK = "https://discord.test/hook"


def video(number: int) -> Video:
    return Video(
        id=f"v{number}",
        channel_id="UCone",
        channel_name="One",
        title=f"Video {number}",
        url=f"https://www.youtube.com/watch?v=v{number}",
        published_at=f"2026-09-{number:02d}T00:00:00+00:00",
        description="",
    )


class Webhook:
    def __init__(self, answer=lambda payload: 204) -> None:
        self.answer = answer
        self.sent: list[dict] = []

    def post_json(self, url: str, payload: dict, timeout: float) -> int:
        status = self.answer(payload)
        if status == 204:
            self.sent.append(payload)
        return status

    def titles(self) -> list[str]:
        return [item["embeds"][0]["title"] if "embeds" in item else item["content"] for item in self.sent]


class RunnerRegressionTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.state_path = Path(directory.name) / "state.json"

    def poll(self, videos: list[Video], webhook, max_seen: int = 200):
        settings = Settings((Channel("UCone"),), 3600, "seed", self.state_path, max_seen)
        with patch("tube_rat.runner.fetch_feed", return_value=videos):
            return run_once(settings, object(), webhook, HOOK)

    def test_older_video_that_slides_back_into_the_feed_is_not_reported(self) -> None:
        webhook = Webhook()
        self.poll([video(n) for n in range(20, 5, -1)], webhook)
        # Video 12 was deleted, so YouTube fills the gap with video 5.
        self.poll([video(n) for n in range(20, 4, -1) if n != 12], webhook)
        self.assertEqual(webhook.titles(), [])

        self.poll([video(n) for n in range(21, 6, -1)], webhook)
        self.assertEqual(webhook.titles(), ["Video 21"])

    def test_empty_first_feed_does_not_turn_the_back_catalogue_into_news(self) -> None:
        webhook = Webhook()
        self.poll([], webhook)
        self.poll([video(n) for n in range(15, 0, -1)], webhook)
        self.assertEqual(webhook.titles(), [])

    def test_small_memory_setting_does_not_repeat_listed_videos(self) -> None:
        webhook = Webhook()
        self.poll([video(n) for n in range(15, 0, -1)], webhook, max_seen=3)
        for _ in range(3):
            self.poll([video(n) for n in range(16, 1, -1)], webhook, max_seen=3)
        self.assertEqual(webhook.titles(), ["Video 16"])

    def test_crash_after_a_post_does_not_repeat_it(self) -> None:
        self.poll([video(1)], Webhook())

        def crash_on_third(payload: dict) -> int:
            if payload["embeds"][0]["title"] == "Video 3":
                raise KeyboardInterrupt
            return 204

        with self.assertRaises(KeyboardInterrupt):
            self.poll([video(3), video(2), video(1)], Webhook(crash_on_third))

        webhook = Webhook()
        self.poll([video(3), video(2), video(1)], webhook)
        self.assertEqual(webhook.titles(), ["Video 3"])

    def test_rejected_embed_falls_back_to_the_bare_link(self) -> None:
        self.poll([video(1)], Webhook())
        webhook = Webhook(lambda payload: 400 if "embeds" in payload else 204)
        summary = self.poll([video(2), video(1)], webhook)
        self.assertEqual(summary.delivered, 1)
        self.assertEqual(webhook.titles(), [video(2).url])

    def test_one_refused_message_does_not_block_the_channel(self) -> None:
        self.poll([video(1)], Webhook())
        webhook = Webhook(lambda payload: 400 if "v2" in json.dumps(payload) else 204)
        summary = self.poll([video(3), video(2), video(1)], webhook)
        self.assertEqual((summary.delivered, summary.delivery_failures), (1, 1))
        self.assertEqual(webhook.titles(), ["Video 3"])

    def test_state_written_before_this_version_still_loads(self) -> None:
        self.state_path.write_text(
            '{"version": 1, "channels": {"UCone": {"bootstrapped": true, "seen_video_ids": ["v1"]}}}'
        )
        webhook = Webhook()
        self.poll([video(2), video(1)], webhook)
        self.assertEqual(webhook.titles(), ["Video 2"])


class HttpTests(unittest.TestCase):
    """Real HTTP against a local server that misbehaves on purpose."""

    def serve(self, *answers) -> str:
        pending = list(answers)
        self.requests = 0

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(handler) -> None:
                self.requests += 1
                status, headers, body = pending.pop(0)
                handler.send_response(status)
                for name, value in headers.items():
                    handler.send_header(name, value)
                if "Content-Length" not in headers:
                    handler.send_header("Content-Length", str(len(body)))
                handler.end_headers()
                handler.wfile.write(body)

            def do_POST(handler) -> None:
                handler.rfile.read(int(handler.headers["Content-Length"]))
                handler.do_GET()

            def log_message(handler, *arguments) -> None:
                pass

        server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
        return f"http://127.0.0.1:{server.server_port}/secret-token"

    def setUp(self) -> None:
        patcher = patch.dict("os.environ", {"no_proxy": "127.0.0.1", "NO_PROXY": "127.0.0.1"})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_feed_is_retried_after_an_error_and_a_cut_off_answer(self) -> None:
        url = self.serve((404, {}, b""), (200, {"Content-Length": "99"}, b"<feed"), (200, {}, b"<feed/>"))
        sleeps: list[float] = []
        self.assertEqual(UrllibTextClient(sleeps.append).get_text(url, 5), "<feed/>")
        self.assertEqual(sleeps, [2.0, 5.0])

    def test_cut_off_feed_is_an_ordinary_failure(self) -> None:
        url = self.serve(*[(200, {"Content-Length": "99"}, b"<feed")] * 3)
        with self.assertRaisesRegex(RuntimeError, "IncompleteRead"):
            UrllibTextClient(lambda delay: None).get_text(url, 5)

    def test_short_rate_limit_is_waited_out(self) -> None:
        url = self.serve((429, {"Retry-After": "0.5"}, b""), (204, {}, b""))
        sleeps: list[float] = []
        self.assertEqual(UrllibJsonClient(sleeps.append).post_json(url, {}, 5), 204)
        self.assertEqual(sleeps, [0.5])

    def test_long_rate_limit_is_left_to_the_next_poll(self) -> None:
        url = self.serve((429, {"Retry-After": "900"}, b""))
        self.assertEqual(UrllibJsonClient(self.fail).post_json(url, {}, 5), 429)

    def test_webhook_errors_never_show_the_webhook_url(self) -> None:
        for url in ("discord.test/secret-token", "http://127.0.0.1:1/secret-token"):
            with self.assertRaises(RuntimeError) as caught:
                UrllibJsonClient().post_json(url, {}, 5)
            self.assertNotIn("secret-token", str(caught.exception))

        with patch("tube_rat.delivery.urlopen", side_effect=http.client.BadStatusLine("x")):
            with self.assertRaises(RuntimeError):
                UrllibJsonClient().post_json(HOOK, {}, 5)


class PersistRetryTests(unittest.TestCase):
    def git(self, cwd: Path, *arguments: str) -> str:
        return subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *arguments],
            cwd=cwd, check=True, capture_output=True, text=True,
        ).stdout

    def test_state_is_saved_when_main_moved_during_the_poll(self) -> None:
        script = Path(__file__).resolve().parents[1] / "scripts/persist-state.sh"
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            self.git(root, "init", "--bare", "-b", "main", "remote.git")
            self.git(root, "clone", "remote.git", "runner")
            self.git(root / "runner", "checkout", "-B", "main")
            self.git(root / "runner", "commit", "--allow-empty", "-m", "first")
            self.git(root / "runner", "push", "origin", "main")
            self.git(root, "clone", "remote.git", "other")
            self.git(root / "other", "commit", "--allow-empty", "-m", "someone else")
            self.git(root / "other", "push", "origin", "HEAD:main")
            (root / "runner/data").mkdir()
            (root / "runner/data/state.json").write_text("{}")

            subprocess.run(["bash", str(script)], cwd=root / "runner", check=True, capture_output=True)

            self.assertIn("data/state.json", self.git(root / "remote.git", "ls-tree", "-r", "--name-only", "main"))
            self.assertIn("someone else", self.git(root / "remote.git", "log", "--format=%s", "main"))


if __name__ == "__main__":
    unittest.main()
