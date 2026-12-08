"""Regression tests for the ECROS persistent flash file and lease."""

from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from .uv5400_storage import FLASH_SIZE, FlashState


class FlashStateTests(unittest.TestCase):
    digest = sha256(b"test firmware").digest()
    flash_bytes = b"\xff" * FLASH_SIZE

    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.directory = Path(scratch.name)
        self.flash = FlashState(self.directory, self.digest)

    def test_new_profile_and_reopening(self):
        with self.flash as flash:
            self.assertIsNone(flash.read())
            flash.write(self.flash_bytes)
        with FlashState(self.directory, self.digest) as reopened:
            self.assertEqual(reopened.read(), self.flash_bytes)

    def test_lock_blocks_the_same_image_but_isolates_other_images(self):
        with self.flash:
            with self.assertRaises(RuntimeError):
                with FlashState(self.directory, self.digest):
                    self.fail("A second holder opened the flash")
            with FlashState(self.directory, sha256(b"another firmware").digest()) as other:
                self.assertIsNone(other.read())
        with FlashState(self.directory, self.digest):
            pass

    def test_truncation_and_checksum_errors_do_not_replace_the_file(self):
        with self.flash as flash:
            flash.write(self.flash_bytes)
            valid = flash.path.read_bytes()
            for damaged in (valid[:-1], valid[:-1] + b"\x00"):
                flash.path.write_bytes(damaged)
                with self.assertRaises(ValueError):
                    flash.read()
                self.assertEqual(flash.path.read_bytes(), damaged)

    def test_failure_to_replace_snapshot_preserves_committed_state(self):
        with self.flash as flash:
            flash.write(self.flash_bytes)
            with patch("emulator.uv5400_storage.os.replace", side_effect=PermissionError("test")):
                with self.assertRaises(PermissionError):
                    flash.write(bytes(FLASH_SIZE))
            self.assertEqual(flash.read(), self.flash_bytes)
            self.assertEqual(list(self.directory.glob("*.tmp")), [])


if __name__ == "__main__":
    unittest.main()
