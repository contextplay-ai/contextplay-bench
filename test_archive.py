"""Exercise local benchmark input checks with disposable archives."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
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
