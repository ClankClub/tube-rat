import unittest

from tube_rat.delivery import build_discord_payload, send_discord
from tube_rat.models import Video


VIDEO = Video(
    id="video-1",
    channel_id="UCabc",
    channel_name="Example Channel",
    title="A video",
    url="https://www.youtube.com/watch?v=video-1",
    published_at="2026-09-22T00:00:00+00:00",
    description="A short description.",
    thumbnail_url="https://img.example/video-1.jpg",
)


class RejectingClient:
    def post_json(self, url: str, payload: dict, timeout: float) -> int:
        return 429


class DeliveryTests(unittest.TestCase):
    def test_payload_uses_a_compact_embed(self) -> None:
        payload = build_discord_payload(VIDEO)
        embed = payload["embeds"][0]

        self.assertEqual(embed["title"], "A video")
        self.assertEqual(embed["url"], "https://www.youtube.com/watch?v=video-1")
        self.assertEqual(embed["thumbnail"]["url"], "https://img.example/video-1.jpg")
        self.assertEqual(embed["author"]["name"], "Example Channel")

    def test_payload_truncates_discord_limited_fields(self) -> None:
        oversized = Video(
            **{**VIDEO.__dict__, "title": "t" * 300, "description": "d" * 5000}
        )

        embed = build_discord_payload(oversized)["embeds"][0]

        self.assertEqual(len(embed["title"]), 256)
        self.assertEqual(len(embed["description"]), 4096)

    def test_send_discord_raises_for_non_2xx(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "Discord"):
            send_discord("https://discord.test/hook", {"content": "x"}, RejectingClient())


if __name__ == "__main__":
    unittest.main()
