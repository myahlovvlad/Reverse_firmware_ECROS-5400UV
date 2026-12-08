"""Build the version-pinned Russian operator LCD image for ECROS-5400UV."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import struct
import subprocess
from tempfile import TemporaryDirectory

from .uv5400 import ROOT
from .uv5400_localization import Catalogue, FLASH_END, POOL_END, emit_hex, read_hex


DICTIONARY = ROOT / "emulator" / "examples" / "uv5400-ru-complete.json"
ASSEMBLY = Path(__file__).with_name("uv5400_ru_lcd.S")
LCD_DRAW = 0x080152FC
FORMAT_TEXT = 0x080293B4
WELCOME_BITMAPS = (0x08033088, 0x08033488)
WARMUP_TIMER_Y = 0x0801E2CE
WARMUP_SKIP = "Любая кнопка - пропуск"
CALLS = (
    (0x0801B394, LCD_DRAW, "ru_length"),
    (0x0801B3B4, LCD_DRAW, "ru_mm"),
    (0x0801BCA2, LCD_DRAW, "ru_kb"),
    (0x0801BCC4, LCD_DRAW, "ru_kb"),
    (0x080199D2, FORMAT_TEXT, "ru_file_k"),
    (0x08019A0C, FORMAT_TEXT, "ru_file_b"),
    (0x08019A2E, FORMAT_TEXT, "ru_file_b_small"),
)
PRINT_BANNER = 0x08006850
PRINT_TEXT = 0x08006630
PRINT_END = 0x08006654
CP866_PAGE = b"\x1bt\x11"  # ESC/POS page 17 on supported printers.
PRINT_LABELS = (
    ((0x08006930,), PRINT_END, "r0", 0x0802E928, "--- Конец ---\n"),
    ((0x08006970,), PRINT_BANNER, "r0", 0x0802E93C, "Фотометрия"),
    ((0x08006988,), PRINT_TEXT, "r0", 0x0802E948, "Ном     Дл. волны  A      %T\n"),
    ((0x08006B24,), PRINT_BANNER, "r0", 0x0802E9AC, "Градуировка"),
    ((0x08006B66, 0x08006EAA, 0x08007070), FORMAT_TEXT, "r2", 0x0802E9BC, "Длина волны = %.1f нм\n"),
    ((0x08006BC2,), FORMAT_TEXT, "r2", 0x0802E9D4, "%d.   A=%5.3f   C=%5.3f \n"),
    ((0x08006C06,), FORMAT_TEXT, "r2", 0x0802E9F0, "%d.  A=%6.4f  C=%6.4f \n"),
    ((0x08006C28, 0x08007080), PRINT_TEXT, "r0", 0x0802EA0C, "График:\n"),
    ((0x08006C5C,), FORMAT_TEXT, "r2", 0x0802EA18, "A = %.3f x C \n"),
    ((0x08006CA2,), FORMAT_TEXT, "r2", 0x0802EA2C, "A = %.3f x C %.3f \n"),
    ((0x08006CD4, 0x08006EE4), FORMAT_TEXT, "r2", 0x0802EA48, "A = %.3f x C + %.3f \n"),
    ((0x08006D0C, 0x08006EF4), PRINT_TEXT, "r0", 0x0802EA70, "Ном       A         Конц.\n"),
    ((0x08006E68,), PRINT_BANNER, "r0", 0x0802EACC, "Коэффициенты"),
    ((0x0800702E,), PRINT_BANNER, "r0", 0x0802EAD8, "Кинетика"),
    ((0x0800709A,), PRINT_TEXT, "r0", 0x0802EAE0, "Время      A           %T\n"),
)


def thumb_bl(address, target):
    displacement = target - address - 4
    if displacement % 2 or not -(1 << 24) <= displacement < (1 << 24):
        raise ValueError("Thumb BL target is out of range or unaligned")
    bits = displacement & ((1 << 25) - 1)
    sign = (bits >> 24) & 1
    j1 = 1 ^ sign ^ ((bits >> 23) & 1)
    j2 = 1 ^ sign ^ ((bits >> 22) & 1)
    first = 0xF000 | (sign << 10) | ((bits >> 12) & 0x3FF)
    second = 0xD000 | (j1 << 13) | (j2 << 11) | ((bits >> 1) & 0x7FF)
    return struct.pack("<HH", first, second)


def printer_routines(catalogue):
    calls = []
    routines = []
    labels = []
    for index, (addresses, target, register, old_address, text) in enumerate(PRINT_LABELS):
        name = f"ru_print_{index}"
        label = f"printer_text_{index}"
        if target == FORMAT_TEXT:
            tokens = r"%[0-9.]*[df]"
            if re.findall(tokens, catalogue.string(old_address)) != re.findall(tokens, text):
                raise ValueError(f"Printer format arguments changed at {old_address:#010x}")
        payload = text.encode("cp866")
        if target == PRINT_BANNER:
            payload = CP866_PAGE + payload
        calls.extend((address, target, name) for address in addresses)
        routines.append(f"localized {name}, {register}, {label}, {target:#x}")
        labels.append(f"{label}: .byte " + ", ".join(str(byte) for byte in payload + b"\0"))
    return calls, "\n".join([*routines, ".ltorg", *labels, ""])


def build_lcd_routines(calls, extra):
    with TemporaryDirectory(prefix="ecros-ru-") as directory:
        build = Path(directory)
        source = build / "lcd.S"
        source.write_text(ASSEMBLY.read_text(encoding="utf-8") + "\n" + extra, encoding="utf-8")
        obj, elf, binary = (build / name for name in ("lcd.o", "lcd.elf", "lcd.bin"))
        subprocess.run(["arm-none-eabi-as", "-mcpu=cortex-m3", "-mthumb",
                        "-o", str(obj), str(source)], check=True)
        subprocess.run(["arm-none-eabi-ld", f"-Ttext={POOL_END:#x}", "-e", "ru_length",
                        f"--defsym=lcd_draw={LCD_DRAW | 1:#x}",
                        f"--defsym=format_text={FORMAT_TEXT | 1:#x}",
                        "-o", str(elf), str(obj)], check=True)
        subprocess.run(["arm-none-eabi-objcopy", "-O", "binary", "-j", ".text",
                        str(elf), str(binary)], check=True)
        output = subprocess.check_output(["arm-none-eabi-nm", "--defined-only", str(elf)], text=True)
        symbols = {}
        needed = {symbol for _, _, symbol in calls}
        for line in output.splitlines():
            address, _, name = line.split()
            if name in needed:
                entry = int(address, 16)
                if entry & 1:
                    raise ValueError(f"Unaligned LCD routine {name}")
                symbols[name] = entry
        return binary.read_bytes(), symbols


def read_logo(path):
    from PIL import Image

    with Image.open(path) as image:
        if image.size != (128, 64) or image.mode != "1":
            raise ValueError("The boot logo must be a monochrome 128x64 PNG")
        # PIL uses horizontal MSB-first packing and white represents pixel-off.
        return bytes(value ^ 0xFF for value in image.tobytes())


def build_image(catalogue, edits, *, default_russian=True, printer_cp866=False, logo=None):
    for text_id, (_, original_russian) in catalogue.rows.items():
        text = edits.get(text_id, original_russian)
        if any(not (" " <= char <= "~" or "А" <= char <= "я" or char == "λ") for char in text):
            raise ValueError(f"Russian LCD string {text_id} uses a character outside the original glyph set")
    memory, entry = read_hex(catalogue.build(edits, default_russian=default_russian))
    if edits.get(120) == WARMUP_SKIP:
        # Keep the dictionary phrase intact and break the LCD line at a word boundary.
        slot = 0x08030A94 + 120 * 16 + 8
        pointer = struct.unpack("<I", bytes(memory[slot + i] for i in range(4)))[0]
        memory[pointer + len("Любая кнопка -".encode("utf-8"))] = 10
        if catalogue.read(WARMUP_TIMER_Y, 2) != b"\x2d\x21":
            raise ValueError("Unexpected warm-up countdown position")
        memory[WARMUP_TIMER_Y] = 50
    printer_calls, extra = printer_routines(catalogue) if printer_cp866 else ([], "")
    calls = (*CALLS, *printer_calls)
    code, symbols = build_lcd_routines(calls, extra)
    if POOL_END + len(code) > FLASH_END or any(POOL_END + i in memory for i in range(len(code))):
        raise ValueError("No free flash range for the localized LCD routines")
    memory.update(enumerate(code, POOL_END))
    for address, target, name in calls:
        if catalogue.read(address, 4) != thumb_bl(address, target):
            raise ValueError(f"Unexpected original LCD call at {address:#010x}")
        destination = symbols[name]
        if not POOL_END <= destination < POOL_END + len(code):
            raise ValueError(f"Invalid linked LCD routine {name}")
        memory.update(enumerate(thumb_bl(address, destination), address))
    if logo is not None:
        bitmap = read_logo(logo)
        for address in WELCOME_BITMAPS:
            memory.update(enumerate(bitmap, address))
    result = emit_hex(memory, entry)
    if read_hex(result) != (memory, entry):
        raise ValueError("Russian LCD HEX failed round-trip verification")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--dictionary", type=Path, default=DICTIONARY)
    parser.add_argument("--keep-language-default", action="store_true")
    parser.add_argument("--printer-cp866", action="store_true", help="Add Russian ESC/POS print labels.")
    parser.add_argument("--logo", type=Path, help="Replace the boot image with a 128x64 monochrome PNG.")
    args = parser.parse_args()
    catalogue = Catalogue()
    edits = catalogue.load_edits(args.dictionary)
    image = build_image(catalogue, edits, default_russian=not args.keep_language_default,
                        printer_cp866=args.printer_cp866, logo=args.logo)
    with args.image.open("xb") as file:
        file.write(image)
    print(json.dumps({"dictionary_rows": len(catalogue.rows), "changed_strings": len(edits),
                      "localized_lcd_calls": len(CALLS),
                      "localized_printer_calls": sum(len(spec[0]) for spec in PRINT_LABELS)
                      if args.printer_cp866 else 0, "sha256": sha256(image).hexdigest()}))


if __name__ == "__main__":
    main()
