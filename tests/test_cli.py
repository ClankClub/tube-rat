import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from tube_rat.cli import main


class CliTests(unittest.TestCase):
    def test_help_exits_zero(self) -> None:
        with contextlib.redirect_stdout(io.StringIO()):
            result = main(["--help"])

        self.assertEqual(result, 0)

    def test_once_uses_selected_empty_config(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            config = Path(temp_dir) / "config.json"
            config.write_text('{"channels": []}', encoding="utf-8")

            result = main(["--once", "--config", str(config)])

        self.assertEqual(result, 0)


if __name__ == "__main__":
    unittest.main()
