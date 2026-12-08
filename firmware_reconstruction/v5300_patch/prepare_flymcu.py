"""Build a full FlyMCU HEX from an individual 64 KiB V5300 Flash backup."""

import argparse
import hashlib
from pathlib import Path

from emulator.run_v5300 import IMAGE, IMAGE_SHA256
from firmware_reconstruction.v5300_patch.build import CONFIG_PAGE, DEFAULT_OUTPUT, _emit_hex
from tools.disassemble_stm32 import FLASH, FLASH_END, read_hex


PATCH_IMAGE = DEFAULT_OUTPUT / "V5300.v1.0.16-curve.hex"
PATCH_SHA256 = "c5f338f836a0cc87935dbdfe46f2f1f6eaa0770248db3e603c26989a149620b2"


def load_image(path, expected_sha256):
    source = path.read_bytes()
    if hashlib.sha256(source).hexdigest() != expected_sha256:
        raise ValueError(f"Unexpected SHA-256 for {path}.")
    return read_hex(source)


def prepare(backup_path):
    backup = backup_path.read_bytes()
    if len(backup) != FLASH_END - FLASH:
        raise ValueError("Expected a 65536-byte raw Flash backup starting at 0x08000000.")

    original, _, _ = load_image(IMAGE, IMAGE_SHA256)
    patched, _, entry = load_image(PATCH_IMAGE, PATCH_SHA256)
    if not original.keys() <= patched.keys() or max(patched) >= CONFIG_PAGE:
        raise ValueError("Unexpected firmware or configuration addresses in the patch image.")

    for address, value in patched.items():
        previous = original.get(address, 0xFF)
        if backup[address - FLASH] not in (previous, value):
            raise ValueError(f"Backup differs from the expected V1.0.16 image at 0x{address:08X}.")

    memory = dict(enumerate(backup, FLASH))
    memory.update(patched)
    output_data = _emit_hex(memory, entry)
    if read_hex(output_data)[0] != memory:
        raise ValueError("Generated Intel HEX failed its round-trip check.")

    output = backup_path.with_name(f"{backup_path.stem}-curve-flymcu.hex")
    with output.open("xb") as destination:
        destination.write(output_data)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup", type=Path, help="Raw ReadFlash backup from the target instrument")
    args = parser.parse_args()
    try:
        print(prepare(args.backup))
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
