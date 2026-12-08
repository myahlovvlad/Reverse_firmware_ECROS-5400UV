"""Patch the native ECROS-5400UV four-wavelength confirmation handler."""

import argparse
from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from .uv5400 import ROOT
from .uv5400_localization import Catalogue, FLASH_END, emit_hex, read_hex
from .uv5400_ru_complete import thumb_bl


SOURCE = ROOT / "firmware_reconstruction" / "uv5400" / "confirm_photometry.c"
CALL = 0x08018768
ORIGINAL = 0x0801CB78
PATCH = 0x0803FC00


def build(image):
    memory, entry = read_hex(image)
    original = thumb_bl(CALL, ORIGINAL)
    if Catalogue().read(CALL, 4) != original or bytes(memory[CALL + i] for i in range(4)) != original:
        raise ValueError("Unexpected photometry confirmation call site.")
    with TemporaryDirectory(prefix="ecros-photometry-") as scratch:
        elf, raw = (Path(scratch) / name for name in ("photometry.elf", "photometry.bin"))
        subprocess.run(
            ["arm-none-eabi-gcc", "-mcpu=cortex-m3", "-mthumb", "-Os", "-ffreestanding",
             "-nostdlib", "-Wall", "-Wextra", "-Werror", f"-Wl,-Ttext={PATCH:#x}",
             "-Wl,-e,uv5400_confirm_photometry", "-o", str(elf), str(SOURCE)],
            check=True,
        )
        subprocess.run(["arm-none-eabi-objcopy", "-O", "binary", "-j", ".text", str(elf), str(raw)], check=True)
        routine = raw.read_bytes()
    if not routine or PATCH + len(routine) > FLASH_END or any(PATCH + i in memory for i in range(len(routine))):
        raise ValueError("No free space for the photometry confirmation patch.")
    memory.update(enumerate(routine, PATCH))
    memory.update(enumerate(thumb_bl(CALL, PATCH), CALL))
    result = emit_hex(memory, entry)
    if read_hex(result) != (memory, entry):
        raise RuntimeError("Patched HEX failed round-trip verification.")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    image = build(args.base.read_bytes())
    with args.output.open("xb") as file:
        file.write(image)
    print(sha256(image).hexdigest())


if __name__ == "__main__":
    main()
