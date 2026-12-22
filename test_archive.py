"""Exercise local benchmark input checks with disposable archives."""
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

import bench


class SourceTests(TestCase):
    """Keep private and downloaded snapshots on the same input contract."""

    def test_minimal_snapshot(self) -> None:
        """Verify the pins, locks and three benchmark drivers."""
        self.assertRegex(bench.CORE_SHA, r"^[a-f0-9]{40}$")
        with TemporaryDirectory() as scratch:
            root = Path(scratch)
            archive = root / "core.zip"
            with ZipFile(archive, "w") as out:
                for name in ["Cargo.toml", "Cargo.lock", "pyproject.toml", "uv.lock", *bench.DRIVERS.values()]:
                    out.writestr(f"core/{name}", b"synthetic")
            self.assertEqual(bench.extract(archive, root), root / "core")

    def test_reject_incomplete_snapshot_and_generated_state(self) -> None:
        """Fail closed on missing drivers and local state."""
        for name, message in [("core/README.md", "missing"), ("core/output/state", "generated")]:
            with self.subTest(name=name), TemporaryDirectory() as scratch:
                root = Path(scratch)
                archive = root / "core.zip"
                with ZipFile(archive, "w") as out:
                    out.writestr(name, b"synthetic")
                with self.assertRaisesRegex(ValueError, message):
                    bench.extract(archive, root)

    def test_reject_output_in_missing_directory_before_work(self) -> None:
        """Refuse an unwritable report path before downloading or building."""
        with TemporaryDirectory() as scratch:
            argv = ["bench.py", "--check-source", "--output", str(Path(scratch) / "missing" / "report.json")]
            with patch.object(sys, "argv", argv), patch.object(bench, "download") as download, \
                    redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                bench.main()
            download.assert_not_called()
