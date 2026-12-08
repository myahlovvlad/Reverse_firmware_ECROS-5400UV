"""Read the ECROS-5400UV CLI command names and handlers from the original HEX."""

import argparse
import json
from pathlib import Path
import struct

from .uv5400_localization import Catalogue


COMMAND_TABLE = 0x080306C8
DISPATCH_TABLE = 0x08004780
COMMAND_COUNT = 57


def command_catalogue(catalogue):
    for index in range(COMMAND_COUNT):
        name_pointer, help_pointer = struct.unpack(
            "<II", catalogue.read(COMMAND_TABLE + 8 * index, 8)
        )
        name = catalogue.string(name_pointer)
        description = catalogue.string(help_pointer).partition(" - ")[2]
        dispatch = struct.unpack("<I", catalogue.read(DISPATCH_TABLE + 4 * index, 4))[0] & ~1
        address = dispatch + 2
        upper, lower = struct.unpack("<HH", catalogue.read(address, 4))
        if upper & 0xF800 != 0xF000 or lower & 0xD000 != 0xD000:
            raise ValueError(f"Unrecognized Thumb BL for {name} at {address:#010x}")
        sign = (upper >> 10) & 1
        i1 = 1 ^ ((lower >> 13) & 1) ^ sign
        i2 = 1 ^ ((lower >> 11) & 1) ^ sign
        displacement = (sign << 24) | (i1 << 23) | (i2 << 22)
        displacement |= ((upper & 0x03FF) << 12) | ((lower & 0x07FF) << 1)
        handler = address + 4 + displacement - (sign << 25)
        yield {"command": name, "help_en": description, "handler": f"0x{handler:08X}"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    data = list(command_catalogue(Catalogue()))
    args.output.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
