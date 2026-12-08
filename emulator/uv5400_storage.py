"""Durable snapshots of the ECROS virtual SPI flash."""

from hashlib import sha256
import os
from pathlib import Path
from tempfile import NamedTemporaryFile


FLASH_SIZE = 8 * 1024 * 1024
MAGIC = b"UV5400-FLASH\x01"


def default_state_dir():
    if os.name == "nt":
        return Path(os.getenv("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "ECROS-5400UV"
    return Path(os.getenv("XDG_STATE_HOME") or Path.home() / ".local" / "state") / "ecros-5400uv"


class FlashState:
    def __init__(self, directory, image_digest):
        self.path = directory / f"{image_digest.hex()}.flash"
        self.header = MAGIC + image_digest
        self._lockfile = None

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        lockfile = self.path.with_suffix(".lock").open("a+b")
        try:
            if os.name == "nt":
                import msvcrt

                lockfile.seek(0)
                msvcrt.locking(lockfile.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(lockfile, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            lockfile.close()
            raise RuntimeError(f"Профиль памяти уже открыт или недоступен. {self.path}") from error
        self._lockfile = lockfile
        return self

    def __exit__(self, *exception):
        self._lockfile.close()
        self._lockfile = None

    def read(self):
        try:
            with self.path.open("rb") as stream:
                header = stream.read(len(self.header))
                digest = stream.read(sha256().digest_size)
                payload = stream.read(FLASH_SIZE + 1)
        except FileNotFoundError:
            return None
        if header != self.header or len(payload) != FLASH_SIZE or sha256(payload).digest() != digest:
            raise ValueError(f"Повреждён или несовместим файл памяти. {self.path}")
        return payload

    def write(self, payload):
        if len(payload) != FLASH_SIZE:
            raise ValueError("Размер снимка SPI Flash отличается от 8 МиБ.")
        stream = NamedTemporaryFile(dir=self.path.parent, prefix=self.path.stem + ".", suffix=".tmp",
                                    delete=False)
        temp = Path(stream.name)
        try:
            with stream:
                stream.write(self.header)
                stream.write(sha256(payload).digest())
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp, self.path)
        finally:
            temp.unlink(missing_ok=True)
