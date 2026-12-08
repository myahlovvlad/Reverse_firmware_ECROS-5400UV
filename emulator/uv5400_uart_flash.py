"""Read, patch and verify ECROS application flash through the STM32 ROM loader."""

import argparse
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from .uv5400_localization import FLASH_END, FLASH_START, read_hex


def prepare(base, target, backup):
    before, entry = read_hex(base)
    after, after_entry = read_hex(target)
    if len(backup) != FLASH_END - FLASH_START or entry != after_entry or not before.keys() <= after.keys():
        raise ValueError("Unexpected backup size, entry point or HEX layout.")
    if any(backup[address - FLASH_START] != value for address, value in before.items()):
        raise ValueError("Flash readback does not match the selected base HEX.")
    result = bytearray(backup)
    for address, value in after.items():
        offset = address - FLASH_START
        if address not in before and backup[offset] not in (0xff, value):
            raise ValueError(f"Target HEX would overwrite occupied flash at {address:#010x}.")
        result[offset] = value
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("port", help="UART to the STM32 system bootloader, for example COM7")
    parser.add_argument("base", type=Path, help="HEX matching the application already on the device")
    parser.add_argument("target", type=Path, help="Verified patched application HEX")
    parser.add_argument("backup", type=Path, help="New path for the full original flash backup")
    parser.add_argument("--programmer", default="STM32_Programmer_CLI")
    parser.add_argument("--write", action="store_true", help="Program the verified image after backup")
    args = parser.parse_args()
    base, target = args.base.read_bytes(), args.target.read_bytes()
    if args.backup.exists():
        parser.error("choose a new backup path")
    programmer = shutil.which(args.programmer)
    if programmer is None:
        parser.error("STM32CubeProgrammer CLI was not found. Specify --programmer.")
    connection = [programmer, "-c", f"port={args.port}", "br=115200", "p=even"]
    flash = f"{FLASH_START:#010x}"
    size = str(FLASH_END - FLASH_START)
    with TemporaryDirectory(prefix="ecros-rom-loader-") as scratch:
        original = Path(scratch) / "backup.bin"
        subprocess.run([*connection, "--upload", flash, size, str(original)], check=True)
        backup = original.read_bytes()
        if len(backup) != int(size):
            parser.error("the bootloader did not return the expected 256 KiB")
        with args.backup.open("xb") as file:
            file.write(backup)
        candidate = prepare(base, target, backup)
        print(f"Verified base, backup SHA-256 {sha256(backup).hexdigest()}", flush=True)
        if args.write and backup != candidate:
            binary = Path(scratch) / "verified-target.bin"
            binary.write_bytes(candidate)
            subprocess.run([*connection, "-w", str(binary), flash, "-v"], check=True)
        elif args.write:
            print("The target image is already present.")


if __name__ == "__main__":
    main()
