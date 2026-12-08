"""Capture ECROS-5400UV measurement and settings screens from the original HEX."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from .uv5400 import FRAME_PREFIX, IMAGE, ROOT, Uv5400Session, checked_frame, evidence, write_png
from .uv5400_localization import OPEN_MENU


KEYS = {"start": 0, "enter": 1, "esc": 2, "point": 4, "zero": 6, "file": 7, "wavelength": 12,
        "print": 13, "down": 14, "parameters": 18, "up": 20}
DIGITS = {0: 5, 1: 23, 2: 22, 3: 21, 4: 17, 5: 16, 6: 15, 7: 11, 8: 10, 9: 9}


class Capture:
    def __init__(self, session, output):
        self.session = session
        self.output = output
        self.frames = []

    def take(self, label, *commands, expected=None, timeout=90):
        log = self.session._send("; ".join([*commands, f'uv5400_frame "{label}"']), timeout=timeout)
        with (self.output / "renode.log").open("a", encoding="utf-8") as file:
            file.write(log.replace(str(ROOT), "<workspace>") + "\n")
        frame, = evidence(log, FRAME_PREFIX)
        checked_frame(frame)
        frame["commands"] = list(commands)
        frame["expected_screen"] = expected
        if frame["display_enabled"] and frame["pixels_on"]:
            write_png(frame, self.output / f"{label}.png")
        self.frames.append(frame)
        (self.output / "frames.json").write_text(
            json.dumps(self.frames, indent=2, ensure_ascii=False) + "\n", encoding="utf-8",
        )
        state = frame["screen"]
        print(label, state, frame["selection"], frame["diagnostic_step"], flush=True)
        if expected is not None and state != expected:
            raise ValueError(f"{label}: expected LCD state {expected}, got {state}")
        return state

    def keys(self, label, *keys, expected=None, seconds=0):
        commands = [f"uv5400_key_code {DIGITS[key] if isinstance(key, int) else KEYS[key]}"
                    for key in keys]
        if seconds:
            commands.append(f'emulation RunFor "{seconds:g}"')
        return self.take(label, *commands, expected=expected)

    def menu(self, label):
        for step in range(7):
            frame = self.frames[-1]
            if frame["screen"] == 3:
                return
            if frame["screen"] in (15, 30, 41, 59):
                keys = ("down", "enter") if frame["selection"] == 0 else ("enter",)
            else:
                keys = ("esc",)
            self.keys(f"{label}-back-{step}", *keys)
        raise ValueError(f"{label}: current operation did not return to the main menu")

    def choose(self, label, item, state, *, seconds=0):
        difference = item - self.frames[-1]["selection"]
        arrows = ["down" if difference > 0 else "up"] * abs(difference)
        return self.keys(label, *arrows, "enter", expected=state, seconds=seconds)


def quantitative(capture):
    capture.choose("quantitative", 1, 18)
    capture.choose("quantitative-unit", 2, 45)
    capture.keys("quantitative-from-unit", "esc", expected=18)
    capture.choose("quantitative-cuvette", 3, 46)
    capture.keys("quantitative-from-cuvette", "esc", expected=18)
    capture.choose("quantitative-curves", 0, 19)
    capture.choose("quantitative-open-curve", 1, 25)
    capture.keys("quantitative-from-open-curve", "esc", expected=19)
    capture.choose("quantitative-new-curve", 0, 20)
    capture.choose("quantitative-number-standards", 0, 21)
    capture.keys("quantitative-wavelength", "wavelength", expected=33)
    capture.keys("quantitative-wavelength-input", 5, 4, 6, "point", 0)
    page = capture.keys("quantitative-wavelength-confirm", "enter", seconds=4)
    if page == 33:
        capture.keys("quantitative-wavelength-return", "esc", expected=21)
    elif page != 21:
        raise ValueError(f"Unexpected LCD state after wavelength confirmation: {page}")
    capture.keys("quantitative-standard-count-entered", 2)
    capture.keys("quantitative-standard-1", "enter", expected=22)
    capture.keys("quantitative-blank", "zero")
    capture.keys("quantitative-blank-result", seconds=4, expected=22)
    for number, sample in ((1, 28000), (2, 24000)):
        capture.keys(f"quantitative-standard-{number}-concentration", number)
        capture.keys(f"quantitative-standard-{number}-preview", "enter", expected=23)
        capture.take(f"quantitative-standard-{number}-fixture", f"adc SetSamples {sample} 30000")
        capture.keys(f"quantitative-standard-{number}-measuring", "start", seconds=3, expected=23)
        next_state = 22 if number == 1 else 24
        capture.keys(f"quantitative-standard-{number}-result", "enter", expected=next_state)
    capture.keys("quantitative-curve-result", seconds=2)


def photometry(capture):
    capture.choose("photometric", 0, 5, seconds=4)
    capture.keys("photometric-wavelength-mode", "wavelength", expected=11)
    capture.choose("photometric-wavelength-entry", 0, 12)
    capture.keys("photometric-mode-back", "esc", expected=11)
    capture.keys("photometric-ready", "esc", expected=5)
    capture.keys("photometric-parameter", "parameters", expected=9)
    capture.choose("photometric-energy-gain", 2, 10)
    capture.keys("photometric-parameter-back", "esc", expected=9)
    capture.choose("photometric-absorbance", 0, 9)
    capture.keys("photometric-parameter-applied", "esc", expected=5)
    capture.keys("photometric-zero", "zero")
    capture.keys("photometric-zero-finished", seconds=4)
    capture.keys("photometric-data", "enter", expected=6)
    capture.keys("photometric-measured", "start", expected=6)
    capture.keys("photometric-print", "print", expected=7)
    capture.choose("photometric-print-declined", 1, 6)
    capture.keys("photometric-save", "esc", expected=15)
    capture.choose("photometric-save-declined", 1, 5)


def multiwavelength(capture, *, require_confirmation=False):
    capture.choose("multi-photometry", 0, 5, seconds=3)
    capture.keys("multi-mode", "wavelength", expected=11)
    capture.choose("multi-wavelength-list", 1, 13)
    for index, digits in enumerate(((2, 6, 2, "point", 2), (4, 3, 1, "point", 4),
                                    (5, 8, 5, "point", 6), (6, 8, 5, "point", 5))):
        capture.choose(f"multi-lambda-{index + 1}", index, 14)
        if require_confirmation and index == 0:
            capture.keys("multi-out-of-range", 1, 0, 0, "enter", expected=14)
            capture.keys("multi-cancel-draft", "esc", expected=13)
            capture.choose("multi-lambda-1-reopen", 0, 14)
        capture.keys(f"multi-lambda-{index + 1}-input", *digits)
        if capture.keys(f"multi-lambda-{index + 1}-confirm", "enter") != 13:
            if require_confirmation:
                raise ValueError(f"λ{index + 1}: ВВОД не подтвердил длину волны")
            capture.keys(f"multi-lambda-{index + 1}-return", "esc", expected=13)
    capture.keys("multi-configured")
    if require_confirmation:
        capture.take("multi-ready", "uv5400_finish_wavelengths", expected=5)
    else:
        capture.keys("multi-return-mode", "esc", expected=11)
        capture.keys("multi-ready", "esc", expected=5)
    capture.keys("multi-zero-request", "zero")
    capture.keys("multi-zero-settled", seconds=12)
    if capture.frames[-1]["screen"] == 5:
        capture.keys("multi-run-table", "enter", expected=6)
    capture.keys("multi-run-request", "start")
    capture.keys("multi-run-settled", seconds=40 if require_confirmation else 12)


def kinetics(capture):
    capture.choose("kinetic", 2, 48)
    capture.keys("kinetic-wavelength", "wavelength", expected=58)
    capture.keys("kinetic-wavelength-cancel", "esc", expected=48)
    capture.keys("kinetic-settings", "parameters", expected=49)
    for index, label, state in ((0, "mode", 50), (1, "upper", 52), (2, "lower", 53),
                                (3, "time", 54), (4, "data", 55)):
        capture.choose(f"kinetic-{label}", index, state)
        if state == 54:
            capture.keys("kinetic-time-entry", 1, 0)
            capture.keys("kinetic-time-apply", "enter")
        if capture.frames[-1]["screen"] != 49:
            page = capture.keys(f"kinetic-from-{label}", "esc")
            if page == 48:
                capture.keys(f"kinetic-settings-after-{label}", "parameters", expected=49)
            elif page != 49:
                raise ValueError(f"Could not return to kinetic settings from {label}: {page}")
    capture.keys("kinetic-ready", "esc", expected=48)
    capture.keys("kinetic-zero", "zero")
    capture.keys("kinetic-zero-settled", seconds=4)
    capture.keys("kinetic-run", "start")
    capture.keys("kinetic-result", seconds=14)


def settings(capture):
    capture.choose("settings", 3, 62)
    for index, label, state in ((0, "d2", 63), (1, "w", 64), (2, "clock", 65),
                                (3, "dark", 66), (5, "lamp-switch", 68),
                                (6, "files", 69), (7, "reset-confirm", 81), (8, "version", 82)):
        capture.choose(f"settings-{label}", index, state)
        if state == 66:
            capture.keys("settings-dark-refresh", "enter")
            capture.keys("settings-dark-settled", seconds=6)
        if state == 69:
            capture.choose("settings-files-list", 1, 71)
            for entry, group, screen in ((0, "photometry", 72), (1, "curves", 73),
                                         (2, "coefficients", 74), (3, "kinetics", 75)):
                capture.choose(f"settings-files-{group}", entry, screen)
                capture.keys(f"settings-files-back-{group}", "esc", expected=71)
            capture.keys("settings-back-from-files-list", "esc", expected=69)
        capture.keys(f"settings-back-{label}", "esc", expected=62)
    capture.choose("settings-calibration", 4, 67)
    capture.keys("settings-calibration-after", seconds=25)


MODES = {mode.__name__: mode for mode in (photometry, quantitative, multiwavelength, kinetics, settings)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--image", type=Path, help="Load a derived HEX in the same platform.")
    parser.add_argument("--modes", nargs="+", choices=MODES, default=list(MODES))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    errors = {}
    with TemporaryDirectory(prefix="uv5400-monitor-") as directory:
        scratch = Path(directory)
        image = None
        if args.image:
            image = scratch / "candidate.hex"
            shutil.copyfile(args.image, image)
        image_sha256 = sha256((image or IMAGE).read_bytes()).hexdigest()
        session = Uv5400Session(config=scratch / "renode.conf", image=image)
        capture = Capture(session, args.output)
        try:
            session._start()
            capture.take("diagnostic", 'emulation RunFor "6"', expected=1)
            capture.take("warmup", 'emulation RunFor "86"', expected=2, timeout=320)
            capture.take("main-menu", *OPEN_MENU[1:], expected=3)
            for name in dict.fromkeys(args.modes):
                try:
                    capture.menu(name)
                    MODES[name](capture)
                except ValueError as error:
                    errors[name] = str(error)
                    print(error, flush=True)
        except (OSError, RuntimeError, ValueError) as error:
            errors["renode"] = str(error)
            raise
        finally:
            session.close()
            (args.output / "capture-summary.json").write_text(
                json.dumps({"firmware_sha256": image_sha256, "frames": len(capture.frames),
                            "errors": errors}, indent=2) + "\n",
                encoding="utf-8",
            )
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
