import subprocess
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/persist-state.sh"


class PersistStateWorkflowTests(unittest.TestCase):
    def git(self, repository: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["git", "-C", str(repository), *arguments],
            check=True,
            text=True,
            capture_output=True,
        )

    def test_persists_an_initial_ignored_state_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            remote = root / "remote.git"
            repository = root / "repository"
            subprocess.run(["git", "init", "--bare", "--initial-branch", "main", str(remote)], check=True, capture_output=True)
            subprocess.run(["git", "init", "--initial-branch", "main", str(repository)], check=True, capture_output=True)
            self.git(repository, "config", "user.name", "Test User")
            self.git(repository, "config", "user.email", "test@example.invalid")
            self.git(repository, "remote", "add", "origin", str(remote))
            (repository / ".gitignore").write_text("data/state.json\n", encoding="utf-8")
            self.git(repository, "add", ".gitignore")
            self.git(repository, "commit", "-m", "test setup")
            (repository / "data").mkdir()
            (repository / "data/state.json").write_text('{"version": 1}\n', encoding="utf-8")

            subprocess.run(["bash", str(SCRIPT)], cwd=repository, check=True, text=True, capture_output=True)

            tracked = self.git(repository, "ls-tree", "--name-only", "HEAD", "data/state.json")
            remote_head = subprocess.run(
                ["git", "--git-dir", str(remote), "rev-parse", "main"],
                check=True,
                text=True,
                capture_output=True,
            )
            self.assertEqual(tracked.stdout.strip(), "data/state.json")
            self.assertEqual(remote_head.stdout.strip(), self.git(repository, "rev-parse", "HEAD").stdout.strip())


if __name__ == "__main__":
    unittest.main()
