"""Capture original ECROS-5400UV startup in Renode."""

import argparse
import base64
from contextlib import ExitStack
from hashlib import sha256
import json
from pathlib import Path
import shutil
import struct
import subprocess
from tempfile import TemporaryDirectory
import zlib

from .renode_monitor import RenodeMonitor, checked_frame, evidence, prepare_config, renode_console
from .uv5400_storage import FlashState


ROOT = Path(__file__).resolve().parents[1]
IMAGE = ROOT / "UV5400V0.5.07_RTC.hex"
IMAGE_SHA256 = "fbd207a9910e86908a19fba3ce16f1f0e494e6a6e8b16c2e4bed1daa6549962b"
BOOT = "emulator/configs/uv5400_boot.resc"
PLATFORM = "emulator/configs/uv5400_platform.resc"
FRAME_PREFIX = "UV5400_FRAME "
PANEL_KEYS = frozenset({"up", "down", "enter", "esc", "menu"})
ERRORS = (
    "There was an error executing command",
    "Errors during compilation or loading",
    "UV5400_HARDFAULT",
    "UV5400_STARTUP_ERROR",
)
DIAGNOSTIC_SPEED = "cpu PerformanceInMips 18; timer4 Frequency 288000000"


def verify_original():
    if not IMAGE.is_file():
        raise FileNotFoundError(f"Place the original {IMAGE.name} at the project root.")
    if sha256(IMAGE.read_bytes()).hexdigest() != IMAGE_SHA256:
        raise ValueError("Unexpected ECROS-5400UV HEX SHA-256.")


class Uv5400Session(RenodeMonitor):
    """Drive the original image through its LCD and matrix keyboard."""

    errors = ERRORS

    def __init__(self, *, config=None, image=None, state_dir=None):
        super().__init__(config=config)
        self._image = image
        self._state_dir = state_dir
        self._resources = ExitStack()
        self._flash = None

    def _start(self):
        verify_original()
        try:
            saved = None
            if self._state_dir is not None:
                digest = sha256((self._image or IMAGE).read_bytes()).digest()
                self._flash = self._resources.enter_context(FlashState(self._state_dir, digest))
                saved = self._flash.read()
            self._connect()
            if self._image is None:
                boot = f"include @{BOOT}"
            else:
                path = self._image.resolve().as_posix().replace(" ", r"\ ")
                boot = f"include @{PLATFORM}; sysbus LoadHEX @{path}"
            self._send(f"{boot}; {DIAGNOSTIC_SPEED}")
            if saved is not None:
                with TemporaryDirectory(prefix="ecros-flash-") as directory:
                    path = Path(directory) / "flash.bin"
                    path.write_bytes(saved)
                    self._flash_command("load", path, "UV5400_SPI_FLASH_LOADED")
        except BaseException:
            self._stop()
            raise

    def _flash_command(self, action, path, marker):
        argument = json.dumps(path.as_posix(), ensure_ascii=False)
        log = self._send(f"uv5400_{action}_flash {argument}", timeout=45)
        if marker not in log.splitlines():
            raise RuntimeError("Renode не завершил перенос SPI Flash.\n" + log[-1200:])

    def _checkpoint(self):
        if self._flash is None or self._process is None or self._process.poll() is not None:
            return
        with TemporaryDirectory(prefix="ecros-flash-") as directory:
            path = Path(directory) / "flash.bin"
            self._flash_command("dump", path, "UV5400_SPI_FLASH_DUMPED")
            data = path.read_bytes()
        self._flash.write(data)

    def _stop(self):
        try:
            super()._stop()
        finally:
            self._resources.close()
            self._flash = None

    def close(self):
        with self._lock:
            self._checkpoint()
            self._stop()

    def frame(self, *, seconds=0, key=None, reset=False, finish_wavelengths=False, adc_samples=None):
        matrix_key = type(key) is int and 0 <= key < 24 and key != 8
        if key is not None and not matrix_key and key not in PANEL_KEYS:
            raise ValueError("Unknown ECROS-5400UV key.")
        if not 0 <= seconds <= 120:
            raise ValueError("Advance time must be between 0 and 120 seconds.")
        commands = []
        if adc_samples is not None:
            main, reference = adc_samples
            if any(type(sample) is not int or not 0 <= sample <= 65535 for sample in (main, reference)):
                raise ValueError("ADC samples must be 16-bit integer counts.")
            commands.append(f"adc SetSamples {main} {reference}")
        if finish_wavelengths:
            commands.append("uv5400_finish_wavelengths")
        if matrix_key:
            commands.append(f"uv5400_key_code {key}")
        elif key is not None:
            commands.append(f'uv5400_key "{key}"')
        if seconds:
            commands.append(f'emulation RunFor "{seconds:g}"')
        commands.append('uv5400_frame "panel"')
        with self._lock:
            if reset:
                self._checkpoint()
                self._stop()
            try:
                if self._process is None:
                    self._start()
                log = self._send("; ".join(commands), timeout=240)
                frames = evidence(log, FRAME_PREFIX)
                if len(frames) != 1:
                    raise RuntimeError("Renode did not return a single LCD frame.\n" + log[-1800:])
                return checked_frame(frames[0])
            except (OSError, RuntimeError, ValueError):
                self._stop()
                raise

    def cli(self, command):
        """Send an ASCII command over the modeled USART3 data link."""
        data = cli_line(command)
        with self._lock, TemporaryDirectory(prefix="ecros-cli-") as directory:
            if self._process is None:
                raise RuntimeError("Сначала запустите виртуальный прибор.")
            wire = Path(directory) / "usart3.bin"
            path = wire.as_posix().replace(" ", r"\ ")
            self._send(f"usart3 CreateFileBackend @{path} true")
            try:
                writes = [f"usart3 WriteChar {value}" for value in data]
                duration = 16 if data.split()[0] in (b"opto", b"zeroorder", b"movemotor", b"adjustwl") else 1
                self._send("; ".join([*writes, f'emulation RunFor "{duration}"']), timeout=240)
            finally:
                self._send(f"usart3 CloseFileBackend @{path}")
            return wire.read_bytes().decode("ascii", errors="replace")


def cli_line(command):
    command = command.strip()
    if not command.isascii() or not command.isprintable() or not 1 <= len(command) <= 63:
        raise ValueError("Введите команду из 1–63 печатных символов ASCII.")
    return command.encode("ascii") + b"\r"


def run(commands, output, timeout=600, *, image=None):
    verify_original()
    output.mkdir(parents=True, exist_ok=True)
    log_path = output / "renode.log"
    try:
        with TemporaryDirectory(prefix="uv5400-renode-") as directory:
            scratch = Path(directory)
            boot = [f"include @{BOOT}"]
            if image is not None:
                firmware = scratch / "preview.hex"
                shutil.copyfile(image, firmware)
                path = firmware.as_posix().replace(" ", r"\ ")
                boot = [f"include @{PLATFORM}", f"sysbus LoadHEX @{path}"]
            command = "; ".join([*boot, *commands, "quit"])
            config = scratch / "renode.conf"
            prepare_config(config)
            result = subprocess.run(
                [*renode_console(), "--config", str(config), "--execute", command],
                cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                encoding="utf-8", errors="replace", timeout=timeout,
            )
    except subprocess.TimeoutExpired as error:
        log = (error.stdout or b"").decode("utf-8", errors="replace")
        log_path.write_text(log.replace(str(ROOT), "<workspace>"), encoding="utf-8")
        raise RuntimeError(f"Renode timed out after {timeout} seconds. See {log_path}.") from error
    log = result.stdout
    log_path.write_text(log.replace(str(ROOT), "<workspace>"), encoding="utf-8")
    result.check_returncode()
    if any(marker in log for marker in ERRORS):
        raise RuntimeError(f"Firmware startup reported an error. See {output / 'renode.log'}.")
    frames = [checked_frame(frame) for frame in evidence(log, FRAME_PREFIX)]
    if not frames or "UV5400_RESET" not in log or "UV5400_INSTRUMENT_STARTUP" not in log:
        raise RuntimeError(f"Expected startup evidence is missing. See {output / 'renode.log'}.")
    verify_original()
    return frames


def lcd_pixels(data):
    colors = (b"\xa4\xc9\xec", b"\x0d\x29\x58")
    return b"".join(
        colors[(data[(y // 8) * 128 + x] >> (y % 8)) & 1]
        for y in range(64)
        for x in range(128)
    )


def write_png(frame, path):
    def chunk(name, data):
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))

    pixels = lcd_pixels(base64.b64decode(checked_frame(frame)["data_base64"]))
    rows = b"".join(b"\0" + pixels[start:start + 384] for start in range(0, len(pixels), 384))
    header = struct.pack(">IIBBBBB", 128, 64, 8, 2, 0, 0, 0)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
                     + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def capture(seconds, output):
    if not 0 < seconds <= 120:
        raise ValueError("Capture time must be in (0, 120] virtual seconds.")
    frame, = run([f'emulation RunFor "{seconds:g}"', "cpu PC", 'uv5400_frame "cold-boot"'], output)
    (output / "frame.json").write_text(json.dumps(frame, indent=2) + "\n", encoding="utf-8")
    if not frame["display_enabled"] or not frame["pixels_on"]:
        raise RuntimeError("The LCD did not produce a visible frame at the requested time.")
    write_png(frame, output / "lcd.png")
    return frame


def verify_menu(output, skip, wait_warmup=False, accelerate_warmup=False):
    commands = [
        DIAGNOSTIC_SPEED,
        'emulation RunFor "2"', 'uv5400_frame "logo"',
        'emulation RunFor "4"', 'uv5400_frame "diagnostic"',
        'emulation RunFor "86"', 'uv5400_frame "warmup"',
    ]
    if accelerate_warmup:
        commands.extend([
            "timer4 Frequency 72000000", "nvic Frequency 1152000000",
            'emulation RunFor "73.5"', 'uv5400_frame "warmup-before-timeout"',
            'emulation RunFor "4"', "nvic Frequency 72000000",
        ])
    elif wait_warmup:
        commands.extend([
            "timer4 Frequency 72000000", "cpu PerformanceInMips 4",
            'emulation RunFor "1180"', 'uv5400_frame "warmup-before-timeout"',
            'emulation RunFor "30"', "cpu PerformanceInMips 18",
        ])
    else:
        commands.append(f'uv5400_key "{skip}"')
    commands.extend([
        'emulation RunFor "1"', 'uv5400_frame "menu"',
        'uv5400_key "down"', 'uv5400_frame "down"',
        'uv5400_key "up"', 'uv5400_frame "up"',
        'uv5400_key "enter"', 'emulation RunFor "4"', 'uv5400_frame "photometric"',
        'uv5400_key "esc"', 'emulation RunFor "1"', 'uv5400_frame "esc"',
        'uv5400_key "enter"', 'emulation RunFor "4"', 'uv5400_frame "photometric-again"',
        'uv5400_key "menu"', 'emulation RunFor "1"', 'uv5400_frame "menu-key"',
    ])
    frames = run(commands, output, timeout=1200 if wait_warmup else 600)
    (output / "frames.json").write_text(json.dumps(frames, indent=2) + "\n", encoding="utf-8")
    for frame in frames:
        write_png(frame, output / f"{frame['label']}.png")
    expected = {
        "warmup": (2, 9), "menu": (3, 0), "down": (3, 1), "up": (3, 0),
        "photometric": (5, 0), "esc": (3, 0),
        "photometric-again": (5, 0), "menu-key": (3, 0),
    }
    if wait_warmup or accelerate_warmup:
        expected["warmup-before-timeout"] = (2, 9)
    by_label = {frame["label"]: frame for frame in frames}
    for label, state in expected.items():
        frame = by_label[label]
        if (frame["screen"], frame["selection"]) != state or not frame["pixels_on"]:
            raise RuntimeError(f"Unexpected LCD or UI state at {label}. See {output / 'frames.json'}.")
    if by_label["down"]["frame_sha256"] == by_label["up"]["frame_sha256"]:
        raise RuntimeError("Arrow key actions produced the same LCD frame.")
    if wait_warmup or accelerate_warmup:
        before, after = (by_label[name] for name in ("warmup-before-timeout", "menu"))
        started = before["warmup_started_ms"]
        if not before["firmware_tick_ms"] - started < 1_200_000 <= after["firmware_tick_ms"] - started:
            raise RuntimeError("Automatic warmup exit did not cross the expected firmware tick threshold.")
    return frames


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=float, default=0.7, help="Virtual capture time.")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--verify-menu", action="store_true", help="Check the menu and keyboard sequence.")
    skip = parser.add_mutually_exclusive_group()
    skip.add_argument("--skip", choices=("esc", "down"), default="esc")
    skip.add_argument("--wait-warmup", action="store_true", help="Wait for the firmware countdown.")
    skip.add_argument("--accelerate-warmup", action="store_true", help="Check the countdown with a 16x SysTick.")
    args = parser.parse_args()
    if (args.wait_warmup or args.accelerate_warmup) and not args.verify_menu:
        parser.error("Warmup timing options require --verify-menu")
    scenario = "accelerated" if args.accelerate_warmup else "timeout" if args.wait_warmup else args.skip
    name = f"uv5400_menu_{scenario}" if args.verify_menu else "uv5400_boot"
    output = args.output or ROOT / "emulator" / "traces" / name
    try:
        if args.verify_menu:
            frames = verify_menu(output, args.skip, args.wait_warmup, args.accelerate_warmup)
            print(f"{len(frames)} menu and startup frames verified and saved in {output}.")
        else:
            frame = capture(args.seconds, output)
            print(f"{frame['pixels_on']} LCD pixels active. Capture saved in {output}.")
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
