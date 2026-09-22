import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import tube_rat.state as state_module
from tube_rat.state import WatchState


class WatchStateTests(unittest.TestCase):
    def test_state_seeds_then_trims_seen_ids(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "data/state.json"
            state = WatchState.load(path)
            state.seed("UCabc", ["old", "new"])
            state.mark_seen("UCabc", "latest", max_seen=2)
            state.save(path)

            restored = WatchState.load(path)

            self.assertTrue(restored.is_bootstrapped("UCabc"))
            self.assertEqual(restored.seen_ids("UCabc"), {"new", "latest"})

    def test_corrupt_state_is_rejected_without_rewriting_it(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "state.json"
            path.write_text("{broken", encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "state"):
                WatchState.load(path)

            self.assertEqual(path.read_text(encoding="utf-8"), "{broken")

    def test_failed_atomic_replace_preserves_existing_state_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "state.json"
            original = {"version": 1, "channels": {"UCabc": {"bootstrapped": True, "seen_video_ids": ["old"]}}}
            path.write_text(json.dumps(original), encoding="utf-8")
            state = WatchState.load(path)
            state.mark_seen("UCabc", "new", max_seen=10)

            with patch("tube_rat.state.os.replace", side_effect=OSError("disk trouble")):
                with self.assertRaisesRegex(OSError, "disk trouble"):
                    state.save(path)

            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), original)

    @unittest.skipUnless(state_module.os.name == "posix", "directory fsync is POSIX-specific")
    def test_directory_sync_flushes_the_parent_directory_entry(self) -> None:
        with patch.object(state_module.os, "open", return_value=41) as open_directory, patch.object(
            state_module.os, "fsync"
        ) as sync, patch.object(state_module.os, "close") as close:
            state_module._sync_directory(Path("/tmp/tube-rat-state"))

        open_directory.assert_called_once_with(Path("/tmp/tube-rat-state"), state_module.os.O_RDONLY)
        sync.assert_called_once_with(41)
        close.assert_called_once_with(41)


if __name__ == "__main__":
    unittest.main()
