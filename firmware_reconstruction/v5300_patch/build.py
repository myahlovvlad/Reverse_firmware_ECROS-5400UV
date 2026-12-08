"""Build an independently verified, separate HEX for the V5300 UART session patch."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory

from emulator.run_v5300 import IMAGE, IMAGE_SHA256, ROOT
from tools.disassemble_stm32 import read_bytes, read_hex


HERE = Path(__file__).resolve().parent
DEFAULT_OUTPUT = ROOT / ".toolchain/v5300_uart_session"
BODY = 0x08009000
HOOK = 0x08004E56
HALF_HOOK = 0x0800675A
DISPATCH_HOOK = 0x080041A2
CONFIG_PAGE = 0x0800FC00


def _record(kind, offset, data):
    line = bytes((len(data),)) + offset.to_bytes(2, "big") + bytes((kind,)) + data
    return ":" + (line + bytes((-sum(line) & 255,))).hex().upper()


def _emit_hex(memory, entry):
    lines = []
    addresses = sorted(memory)
    position = 0
    upper = None
    while position < len(addresses):
        start = addresses[position]
        if start >> 16 != upper:
            upper = start >> 16
            lines.append(_record(4, 0, upper.to_bytes(2, "big")))

        data = bytearray()
        while position < len(addresses) and len(data) < 16:
            address = addresses[position]
            if address != start + len(data) or address >> 16 != upper:
                break
            data.append(memory[address])
            position += 1
        lines.append(_record(0, start & 0xFFFF, data))

    if entry is not None:
        lines.append(_record(5, 0, entry.to_bytes(4, "big")))
    lines.append(_record(1, 0, b""))
    return ("\n".join(lines) + "\n").encode("ascii")


def _tool(args):
    subprocess.run(args, cwd=ROOT, check=True, timeout=60, capture_output=True)


def _build_fragments(timeout_ms):
    with TemporaryDirectory(prefix="v5300-patch-") as directory:
        work = Path(directory)
        target = ["-mcpu=cortex-m0", "-mthumb"]
        for module in ("session", "curve"):
            _tool(["arm-none-eabi-gcc", *target, "-O2", "-Wall", "-Wextra", "-Werror",
                   "-ffreestanding", "-fno-unwind-tables", "-fno-asynchronous-unwind-tables",
                   f"-DSESSION_TIMEOUT_MS={timeout_ms}",
                   "-c", str(HERE / f"{module}.c"), "-o", str(work / f"{module}.o")])
        _tool(["arm-none-eabi-gcc", *target, "-c", str(HERE / "hook.S"), "-o", str(work / "hook.o")])
        compiled = str(work / "patch.elf")
        _tool(["arm-none-eabi-gcc", *target, "-nostdlib", "-T", str(HERE / "patch.ld"),
               str(work / "session.o"), str(work / "curve.o"), str(work / "hook.o"),
               "-lgcc", "-o", compiled])
        sections = ("text", "hook", "hook_half", "hook_dispatch")
        for section in sections:
            _tool(["arm-none-eabi-objcopy", "-O", "binary", "-j", f".{section}", compiled,
                   str(work / f"{section}.bin")])
        return tuple((work / f"{section}.bin").read_bytes() for section in sections)


def build(output=DEFAULT_OUTPUT, idle_timeout=False):
    output = Path(output).resolve()
    if output.is_relative_to(IMAGE.parent):
        raise ValueError("Choose an output outside source_firmware.")
    source = IMAGE.read_bytes()
    if hashlib.sha256(source).hexdigest() != IMAGE_SHA256:
        raise ValueError("Unexpected original SHA-256.")
    original, _, entry = read_hex(source)
    timeout_ms = 10000 if idle_timeout else 0
    body, hook, half_hook, dispatch_hook = _build_fragments(timeout_ms)
    if not body or BODY + len(body) > CONFIG_PAGE or any(len(site) != 4 for site in (hook, half_hook, dispatch_hook)):
        raise ValueError("Compiled patch does not fit its allowed area.")

    memory = original.copy()
    before_heap = struct.pack("<I", 0x20000BA8)
    after_heap = struct.pack("<I", 0x20000BC8)
    replacements = {
        HOOK: (bytes.fromhex("ff f7 9f f9"), hook),
        HALF_HOOK: (bytes.fromhex("fd f7 2f fd"), half_hook),
        DISPATCH_HOOK: (bytes.fromhex("ff f7 a3 fe"), dispatch_hook),
        0x08004F40: (before_heap, after_heap),
        0x08005214: (before_heap, after_heap),
        0x08008551: (bytes.fromhex("3d"), bytes.fromhex("3b")),
    }
    for address, (old, new) in replacements.items():
        if read_bytes(original, address, len(old)) != old:
            raise ValueError(f"Original patch site differs at {address:#010x}.")
        memory.update(enumerate(new, address))

    if any(address in original for address in range(BODY, BODY + len(body))):
        raise ValueError("Patch code overlaps the original HEX data.")
    memory.update(enumerate(body, BODY))
    patched = _emit_hex(memory, entry)
    if read_hex(patched)[0] != memory or IMAGE.read_bytes() != source:
        raise ValueError("Patched HEX round-trip or original integrity check failed.")

    output.mkdir(parents=True, exist_ok=True)
    image = output / ("V5300.v1.0.16-curve-idle-test.hex" if idle_timeout else "V5300.v1.0.16-curve.hex")
    image.write_bytes(patched)
    image.with_suffix(".json").write_text(json.dumps({
        "original_sha256": IMAGE_SHA256,
        "patched_sha256": hashlib.sha256(patched).hexdigest(),
        "new_code_address": f"{BODY:#010x}",
        "new_code_bytes": len(body),
        "patched_sites": [f"{address:#010x}" for address in replacements],
        "idle_timeout_ms": timeout_ms or None,
    }, indent=2) + "\n", encoding="utf-8")
    return image


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--idle-timeout", action="store_true", help="Experimental 10 s timeout build.")
    args = parser.parse_args()
    try:
        print(build(args.output, args.idle_timeout))
    except subprocess.CalledProcessError as error:
        parser.exit(1, error.stderr.decode(errors="replace") + "\n")
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        parser.exit(1, str(error) + "\n")


if __name__ == "__main__":
    main()
