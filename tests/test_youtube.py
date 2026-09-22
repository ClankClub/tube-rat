import unittest

from tube_rat.models import Channel
from tube_rat.youtube import feed_url, fetch_feed, parse_feed


ATOM = """<feed xmlns="http://www.w3.org/2005/Atom"
 xmlns:yt="http://www.youtube.com/xml/schemas/2015"
 xmlns:media="http://search.yahoo.com/mrss/">
 <entry><yt:videoId>video-1</yt:videoId><title>Hello</title>
 <published>2026-09-22T00:00:00+00:00</published>
 <author><name>Feed Name</name></author><link rel="alternate" href="https://youtu.be/video-1"/>
 <media:group><media:description>Desc</media:description>
 <media:thumbnail url="https://img.example/video-1.jpg"/></media:group></entry>
 <entry><title>Broken</title></entry>
 </feed>"""


class RecordingFeedClient:
    def __init__(self, response: str) -> None:
        self.response = response
        self.calls: list[tuple[str, float]] = []

    def get_text(self, url: str, timeout: float) -> str:
        self.calls.append((url, timeout))
        return self.response


class YouTubeFeedTests(unittest.TestCase):
    def test_parse_feed_normalizes_valid_entries_and_skips_broken_ones(self) -> None:
        videos = parse_feed(ATOM, Channel("UCabc", "Configured name"))

        self.assertEqual([(video.id, video.channel_name) for video in videos], [("video-1", "Configured name")])
        self.assertEqual(videos[0].title, "Hello")
        self.assertEqual(videos[0].description, "Desc")
        self.assertEqual(videos[0].thumbnail_url, "https://img.example/video-1.jpg")

    def test_feed_url_encodes_channel_id(self) -> None:
        self.assertEqual(
            feed_url("UC abc"),
            "https://www.youtube.com/feeds/videos.xml?channel_id=UC%20abc",
        )

    def test_fetch_feed_uses_channel_feed_url_and_timeout(self) -> None:
        client = RecordingFeedClient(ATOM)

        videos = fetch_feed(Channel("UCabc"), client, timeout=7.5)

        self.assertEqual([video.id for video in videos], ["video-1"])
        self.assertEqual(
            client.calls,
            [("https://www.youtube.com/feeds/videos.xml?channel_id=UCabc", 7.5)],
        )

    def test_parse_feed_rejects_malformed_xml(self) -> None:
        with self.assertRaisesRegex(ValueError, "feed"):
            parse_feed("<feed>", Channel("UCabc"))


if __name__ == "__main__":
    unittest.main()
