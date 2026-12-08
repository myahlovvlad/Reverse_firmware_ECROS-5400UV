"""Run the original ECROS-5300VI image and capture replies from emulated USART1."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]
IMAGE = ROOT / "source_firmware/V5300.v1.0.16.hex"
IMAGE_SHA256 = "4922ba369b98fc968f2365a16921e4a7b51c011cb51fa1b0405d3a454c27cfb5"
SMOKE = (
    "company", "help", "gettype", "connect", "connect", "getsoftver", "gettype",
    "ga", "sa 3", "ga", "sa 9", "ga", "getslip", "getslit", "getsample", "ud",
    "quit", "quit", "gettype",
)
SCENARIOS = {
    "cli_smoke": SMOKE,
    "optics_probe": ("connect", "getsn", "getdark", "ge", "resetdark", "rezero", "getsoftver"),
    "energy_probe": ("connect", "ge 1", "ge 3", "ge 0", "ge 101", "rezero", "ga", "getdark",
                     "resetdark", "getdark"),
    "maintenance_probe": ("boot", "connect", "boot", "getsn", "setsn A", "setsn TWIN00000001",
                          "getsn", "setsn SN00000000001", "getsn", "swl 546", "getwl", "setfilter 3",
                          "d2on", "getsoftver"),
}


def monitor_path(path):
    return "@" + path.as_posix().replace(" ", "\\ ")


def probe(commands, output, timeout):
    program = shutil.which("renode")
    if not program:
        raise RuntimeError("Renode is unavailable on PATH")
    if hashlib.sha256(IMAGE.read_bytes()).hexdigest() != IMAGE_SHA256:
        raise RuntimeError("The receive-buffer layout is specific to the original V5300 v1.0.16 image")

    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="ecros-v5300-") as temporary:
        scratch = Path(temporary)
        script = ['include @emulator/configs/v5300_boot.resc', 'emulation RunFor "2.5"', 'cpu PC']
        transport = scratch / "usart-transport.bin"
        script.append(f"sysbus.usart1 CreateFileBackend {monitor_path(transport)} true")
        script.extend(f"sysbus.usart1 WriteChar 0x{value:02x}" for value in b"company\r")
        script.extend(['emulation RunFor "0.06"', f"sysbus.usart1 CloseFileBackend {monitor_path(transport)}"])

        captures = []
        for index, command in enumerate(commands):
            path = scratch / f"reply-{index}.bin"
            captures.append(path)
            line = command.encode("ascii") + b"\x00"
            script.append(f"sysbus.usart1 CreateFileBackend {monitor_path(path)} true")
            # The original callback uses this completed line, byte count and flags.
            script.extend(f"sysbus WriteByte 0x{0x2000019A + index:x} 0x{value:x}"
                          for index, value in enumerate(line))
            script.extend([f"sysbus WriteByte 0x200001BA 0x{len(line):x}",
                           "sysbus WriteWord 0x20000164 0x0101", 'emulation RunFor "0.12"',
                           f"sysbus.usart1 CloseFileBackend {monitor_path(path)}"])

        procedure = scratch / "probe.resc"
        procedure.write_text("\n".join(script) + "\n", encoding="ascii")
        result = subprocess.run(
            [program, "--disable-gui", "--console", "--plain", "--execute",
             f"include {monitor_path(procedure)}; quit"],
            cwd=ROOT, capture_output=True, timeout=timeout,
        )
        log = (result.stdout + result.stderr).decode("utf-8", errors="replace")
        (output / "renode.log").write_text(log.replace("\r\n", "\n").replace("\r", ""), encoding="utf-8")
        paths = [transport, *captures]
        if (result.returncode or "There was an error executing command" in log
                or "[INFO] cpu: V5300_REACHED_MAIN_LOOP" not in log
                or not all(path.is_file() for path in paths)):
            raise RuntimeError(f"Incomplete Renode run, see {output / 'renode.log'}")
        if any(f"[INFO] cpu: {marker}" in log for marker in (
            "V5300_HARDFAULT_HANDLER", "V5300_UNEXPECTED_LITERAL_EXECUTION",
        )):
            raise RuntimeError(f"Fault in the original firmware, see {output / 'renode.log'}")
        if hashlib.sha256(IMAGE.read_bytes()).hexdigest() != IMAGE_SHA256:
            raise RuntimeError("The original HEX checksum changed during the run")

        def capture(path):
            raw = path.read_bytes()
            return {"reply": raw.decode("ascii", errors="backslashreplace"), "reply_hex": raw.hex(" ")}

        return {"firmware_sha256": IMAGE_SHA256, "machine_reached_main_loop": True,
                "command_input": "guest completed-line buffer after UART receive",
                "reply_output": "emulated USART1 transmitted bytes",
                "usart_input_probe": {"command": "company\\r", **capture(transport)},
                "commands": [{"command": line, **capture(path)} for line, path in zip(commands, captures)]}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    selection = cli.add_mutually_exclusive_group()
    selection.add_argument("--command", action="append", help="Supply a completed ASCII command (repeatable)")
    selection.add_argument("--scenario", choices=SCENARIOS, default="cli_smoke")
    cli.add_argument("--output", type=Path)
    cli.add_argument("--timeout", type=int, default=60)
    args = cli.parse_args()
    commands = args.command or SCENARIOS[args.scenario]
    artifact = "custom_probe" if args.command else args.scenario
    output = args.output or ROOT / "emulator/traces" / f"v5300_{artifact}"
    if any(not re.fullmatch(r"[ -~]{1,31}", command) for command in commands):
        cli.error("Commands must contain 1–31 printable ASCII characters")
    try:
        evidence = probe(commands, output, args.timeout)
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        cli.exit(1, f"Renode probe failed: {error}\n")
    filename = output / "cli_transcript.json"
    filename.write_text(json.dumps(evidence, indent=2, ensure_ascii=True) + "\n", encoding="ascii")
    for row in evidence["commands"]:
        print(f"{row['command']:<15} {row['reply']!r}")


if __name__ == "__main__":
    main()
