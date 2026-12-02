import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from desktop_ui import updater


class UpdaterRestoreTests(unittest.TestCase):
    def test_restore_replaces_a_partial_target_with_the_backup(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "app"
            backup = root / ".app.previous"
            target.mkdir()
            (target / "new.txt").write_text("new", encoding="utf-8")
            backup.mkdir()
            (backup / "old.txt").write_text("old", encoding="utf-8")

            updater._restore(target, backup)

            self.assertEqual((target / "old.txt").read_text(encoding="utf-8"), "old")
            self.assertFalse(backup.exists())
            self.assertFalse((root / ".app.failed-restore").exists())

    def test_helper_failure_relaunches_the_existing_target(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "app"
            target.mkdir()
            (target / "app.exe").write_text("old", encoding="utf-8")
            archive = root / "update.zip"
            archive.write_bytes(b"not a zip")

            with patch("desktop_ui.updater.subprocess.Popen") as popen:
                exit_code = updater.main([
                    "--pid", "999999",
                    "--archive", str(archive),
                    "--target", str(target),
                    "--sha256", "0" * 64,
                ])

            self.assertEqual(exit_code, 1)
            popen.assert_called_once()


if __name__ == "__main__":
    unittest.main()
