import json
import tempfile
import unittest
from pathlib import Path

from tube_rat.config import load_config
from tube_rat.models import Channel


class LoadConfigTests(unittest.TestCase):
    def write_config(self, directory: Path, payload: object) -> Path:
        path = directory / "config.json"
        path.write_text(json.dumps(payload), encoding="utf-8")
        return path

    def test_loads_enabled_channel_and_resolves_default_state_path(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            directory = Path(temp_dir)
            settings = load_config(
                self.write_config(
                    directory,
                    {"channels": [{"id": "UCabc", "name": "Example"}]},
                )
            )

            self.assertEqual(settings.channels, (Channel("UCabc", "Example", True),))
            self.assertEqual(settings.state_path, directory / "data/state.json")

    def test_rejects_duplicate_channel_ids(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = self.write_config(
                Path(temp_dir),
                {"channels": [{"id": "UCabc"}, {"id": "UCabc"}]},
            )

            with self.assertRaisesRegex(ValueError, "duplicate"):
                load_config(path)

    def test_rejects_blank_channel_id(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = self.write_config(Path(temp_dir), {"channels": [{"id": "  "}]})

            with self.assertRaisesRegex(ValueError, "id"):
                load_config(path)

    def test_rejects_non_list_channels(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = self.write_config(Path(temp_dir), {"channels": "UCabc"})

            with self.assertRaisesRegex(ValueError, "channels"):
                load_config(path)

    def test_preserves_disabled_channels_and_resolves_custom_state_path(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            directory = Path(temp_dir)
            settings = load_config(
                self.write_config(
                    directory,
                    {
                        "channels": [{"id": "UCabc", "enabled": False}],
                        "state_path": "runtime/watcher.json",
                    },
                )
            )

            self.assertEqual(settings.channels, (Channel("UCabc", None, False),))
            self.assertEqual(settings.state_path, directory / "runtime/watcher.json")

    def test_rejects_non_positive_poll_interval(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = self.write_config(Path(temp_dir), {"channels": [], "poll_interval_seconds": 0})

            with self.assertRaisesRegex(ValueError, "poll_interval_seconds"):
                load_config(path)


if __name__ == "__main__":
    unittest.main()
