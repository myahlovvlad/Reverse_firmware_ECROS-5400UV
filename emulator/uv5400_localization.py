"""Edit the ECROS-5400UV V0.5.07 Russian text table and preview a separate HEX."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import struct
import subprocess

from .uv5400 import DIAGNOSTIC_SPEED, IMAGE, IMAGE_SHA256, run, write_png


FLASH_START = 0x08000000
FLASH_END = 0x08040000
TABLE = 0x08030A94
TABLE_ROWS = 304
POOL_START = 0x0803E000
POOL_END = 0x0803F000
LANGUAGE_DEFAULT = 0x0800231A
SCHEMA = "ecros-5400uv-ru-v1"
OPEN_MENU = ['emulation RunFor "92"', 'uv5400_key "esc"', 'emulation RunFor "1"']
OPEN_PHOTOMETRIC = ['uv5400_key "enter"', 'emulation RunFor "4"']
SCREENS = {
    "diagnostic": (1, ['emulation RunFor "6"']),
    "warmup": (2, ['emulation RunFor "92"']),
    "menu": (3, OPEN_MENU),
    "photometric": (5, [*OPEN_MENU, *OPEN_PHOTOMETRIC]),
    "photometric-mode": (11, [*OPEN_MENU, *OPEN_PHOTOMETRIC, "uv5400_key_code 12",
                              'emulation RunFor "1"']),
}


def read_hex(source):
    memory = {}
    start = None
    upper = 0
    ended = False
    for number, raw in enumerate(source.splitlines(), 1):
        if ended or not raw.startswith(b":"):
            raise ValueError(f"Unexpected Intel HEX line {number}.")
        record = bytes.fromhex(raw[1:].decode("ascii"))
        if len(record) < 5 or len(record) != record[0] + 5 or sum(record) & 255:
            raise ValueError(f"Malformed Intel HEX record at line {number}.")
        offset = int.from_bytes(record[1:3], "big")
        kind = record[3]
        data = record[4:-1]
        if kind == 0:
            address = upper + offset
            if not data or not FLASH_START <= address < address + len(data) <= FLASH_END:
                raise ValueError(f"Intel HEX data outside flash at line {number}.")
            if any(address + index in memory for index in range(len(data))):
                raise ValueError(f"Overlapping Intel HEX data at line {number}.")
            memory.update(enumerate(data, address))
        elif kind == 4 and offset == 0 and len(data) == 2:
            upper = int.from_bytes(data, "big") << 16
        elif kind == 5 and offset == 0 and len(data) == 4 and start is None:
            start = int.from_bytes(data, "big")
        elif kind == 1 and offset == 0 and not data:
            ended = True
        else:
            raise ValueError(f"Unsupported Intel HEX record at line {number}.")
    if not ended or start is None:
        raise ValueError("The HEX has no end or entry point record.")
    return memory, start


def record(kind, address, data):
    line = bytes((len(data),)) + address.to_bytes(2, "big") + bytes((kind,)) + data
    return b":" + (line + bytes((-sum(line) & 255,))).hex().upper().encode("ascii")


def emit_hex(memory, entry):
    addresses = sorted(memory)
    lines = []
    index, upper = 0, None
    while index < len(addresses):
        address = addresses[index]
        if address >> 16 != upper:
            upper = address >> 16
            lines.append(record(4, 0, upper.to_bytes(2, "big")))
        data = bytearray()
        while index < len(addresses) and len(data) < 16:
            next_address = addresses[index]
            if next_address != address + len(data) or next_address >> 16 != upper:
                break
            data.append(memory[next_address])
            index += 1
        lines.append(record(0, address & 0xffff, data))
    lines.append(record(5, 0, entry.to_bytes(4, "big")))
    lines.append(record(1, 0, b""))
    return b"\n".join(lines) + b"\n"


class Catalogue:
    def __init__(self, image=IMAGE):
        source = image.read_bytes()
        if sha256(source).hexdigest() != IMAGE_SHA256:
            raise ValueError("The dictionary layout requires the original V0.5.07 RTC HEX.")
        self.memory, self.entry = read_hex(source)
        self.rows = {}
        for text_id in range(TABLE_ROWS):
            entry = TABLE + text_id * 16
            english, _, russian, _ = struct.unpack("<4I", self.read(entry, 16))
            if russian:
                self.rows[text_id] = (self.string(english), self.string(russian))

    def read(self, address, size):
        return bytes(self.memory[address + index] for index in range(size))

    def string(self, address):
        end = address
        while end in self.memory and self.memory[end]:
            end += 1
        if end not in self.memory:
            raise ValueError(f"Unterminated UI string at {address:#010x}.")
        return self.read(address, end - address).decode("utf-8")

    def replacement(self, text_id, value):
        if text_id not in self.rows or not isinstance(value, str):
            raise ValueError(f"Invalid Russian text ID or value: {text_id}")
        if any(ord(character) < 32 or ord(character) == 127 for character in value):
            raise ValueError(f"Control character in text ID {text_id}.")
        return value.encode("utf-8") + b"\0"

    def document(self, edits=None):
        edits = edits or {}
        return {
            "schema": SCHEMA,
            "firmware_sha256": IMAGE_SHA256,
            "strings": [{"id": i, "en": en, "ru": edits.get(i, ru)} for i, (en, ru) in self.rows.items()],
        }

    def load_edits(self, path):
        document = json.loads(path.read_text(encoding="utf-8-sig"))
        if (not isinstance(document, dict) or document.get("schema") != SCHEMA
                or document.get("firmware_sha256") != IMAGE_SHA256
                or not isinstance(document.get("strings"), list)):
            raise ValueError("The dictionary is not for ECROS-5400UV V0.5.07 RTC.")
        edits = {}
        seen = set()
        for row in document["strings"]:
            if not isinstance(row, dict) or type(row.get("id")) is not int:
                raise ValueError("Every dictionary row must have an integer ID.")
            text_id, value = row["id"], row.get("ru")
            if text_id in seen:
                raise ValueError(f"Duplicate dictionary ID {text_id}.")
            seen.add(text_id)
            self.replacement(text_id, value)
            if value != self.rows[text_id][1]:
                edits[text_id] = value
        return edits

    def build(self, edits, *, default_russian=True):
        memory = self.memory.copy()
        next_string = POOL_START
        if any(address in memory for address in range(POOL_START, POOL_END)):
            raise ValueError("The translation area overlaps the original HEX.")
        for text_id, value in sorted(edits.items()):
            data = self.replacement(text_id, value)
            if value == self.rows[text_id][1]:
                continue
            if next_string + len(data) > POOL_END:
                raise ValueError("Edited translations exceed the 4096-byte translation area.")
            memory.update(enumerate(data, next_string))
            pointer = TABLE + text_id * 16 + 8
            memory.update(enumerate(struct.pack("<I", next_string), pointer))
            next_string += len(data)
        if default_russian:
            if self.read(LANGUAGE_DEFAULT, 4) != b"\x00\x22\x1a\x71":
                raise ValueError("Unexpected instruction at the factory language setting.")
            memory[LANGUAGE_DEFAULT] = 2
        result = emit_hex(memory, self.entry)
        if read_hex(result) != (memory, self.entry):
            raise RuntimeError("The exported HEX failed its round-trip check.")
        return result

    def export(self, edits, path, *, default_russian=True):
        data = self.build(edits, default_russian=default_russian)
        with path.open("xb") as stream:
            stream.write(data)
        return sha256(data).hexdigest()


def save_dictionary(catalogue, edits, path):
    if path.exists() and path.samefile(IMAGE):
        raise ValueError("Choose a new JSON file away from the original HEX.")
    path.write_text(json.dumps(catalogue.document(edits), ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")


def preview(image, screen, output):
    expected, commands = SCREENS[screen]
    frame, = run([DIAGNOSTIC_SPEED, *commands, f'uv5400_frame "{screen}"'], output, timeout=360,
                 image=image)
    if frame["screen"] != expected or not frame["display_enabled"] or not frame["pixels_on"]:
        raise RuntimeError(f"Renode did not reach the {screen} screen. See {output / 'renode.log'}.")
    frame["firmware_sha256"] = sha256(image.read_bytes()).hexdigest()
    (output / "frame.json").write_text(json.dumps(frame, indent=2) + "\n", encoding="utf-8")
    write_png(frame, output / "lcd.png")
    return frame


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    extract = commands.add_parser("extract", help="Save the English and Russian dictionary as JSON.")
    extract.add_argument("dictionary", type=Path)
    export = commands.add_parser("export", help="Build a separate modified HEX.")
    export.add_argument("dictionary", type=Path)
    export.add_argument("image", type=Path)
    export.add_argument("--keep-language-default", action="store_true")
    view = commands.add_parser("preview", help="Capture a screen from an exported HEX in Renode.")
    view.add_argument("image", type=Path)
    view.add_argument("screen", choices=SCREENS)
    view.add_argument("output", type=Path)
    commands.add_parser("editor", help="Open the dictionary editor and LCD preview.")
    args = parser.parse_args()
    try:
        if args.action == "editor":
            from .uv5400_text_editor import open_editor
            open_editor(Catalogue())
        elif args.action == "preview":
            print(preview(args.image, args.screen, args.output)["frame_sha256"])
        elif args.action == "extract":
            with args.dictionary.open("x", encoding="utf-8") as stream:
                json.dump(Catalogue().document(), stream, ensure_ascii=False, indent=2)
                stream.write("\n")
        else:
            catalogue = Catalogue()
            print(catalogue.export(catalogue.load_edits(args.dictionary), args.image,
                                   default_russian=not args.keep_language_default))
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
