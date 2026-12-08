"""Exercise native result files across separate ECROS emulator launches."""

import csv
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from .uv5400 import IMAGE, Uv5400Session
from .uv5400_capture_modes import Capture, multiwavelength, quantitative
from .uv5400_measurement_receipts import (
    MODES, calibrate_fixture_dark, export_receipt, kinetics, open_kinetics,
    open_photometry, save_kinetics, save_photometry,
)
from .uv5400_storage import FlashState


EXPECTED_ROWS = {"photo-multi": 4, "quantitative": 1, "kinetics": 11}
RESULT_SCREENS = {"photo-multi": 6, "quantitative": 27, "kinetics": 48}


def receipt(capture, scratch, mode):
    _, prompt, title, headers = MODES[mode]
    wire = scratch / f"{mode}.bin"
    escaped = wire.as_posix().replace(" ", r"\ ")
    capture.session._send(f"usart2 CreateFileBackend @{escaped} true")
    try:
        capture.keys(f"{mode}-print", "print", expected=prompt)
        capture.choose(f"{mode}-printed", 0, RESULT_SCREENS[mode], seconds=6)
    finally:
        capture.session._send(f"usart2 CloseFileBackend @{escaped}")
    raw = wire.read_bytes()
    (capture.output / wire.name).write_bytes(raw)
    rows = export_receipt(capture.output, mode, title, headers, raw)
    if rows != EXPECTED_ROWS[mode]:
        raise ValueError(f"{mode}: expected {EXPECTED_ROWS[mode]} printed rows, got {rows}")
    return rows


def save_quantitative(capture):
    capture.keys("quantitative-save", "esc", expected=30)
    capture.choose("quantitative-save-name", 0, 31)
    capture.keys("quantitative-name-input", 1, 2, 3, 4, expected=31)
    capture.keys("quantitative-saved", "enter", seconds=6, expected=19)


def open_quantitative(capture):
    capture.choose("quantitative-enter", 1, 18)
    capture.choose("quantitative-calibration-menu", 0, 19)
    capture.choose("quantitative-curve-directory", 1, 25)
    screen = capture.keys("quantitative-curve-select", "enter")
    if screen == 25:
        capture.menu("before-quantitative-table")
        quantitative(capture)
    elif screen != 24:
        raise ValueError(f"Unexpected quantitative screen when opening the result table: {screen}")
    capture.keys("quantitative-enter-table", "enter", expected=27, seconds=2)
    capture.keys("quantitative-results-directory", "file", expected=32)
    capture.choose("quantitative-result-opened", 0, 27, seconds=2)


def empty_photo_directory(capture):
    capture.choose("photo-empty-enter", 0, 5, seconds=4)
    capture.keys("photo-empty-table", "enter", expected=6)
    capture.keys("photo-empty-directory", "file", expected=17)
    empty = capture.frames[-1]["frame_sha256"]
    capture.keys("photo-empty-back", "esc")
    capture.menu("before-cancelled-series")
    return empty


def check_cancel_save(capture, empty):
    capture.keys("photo-cancel-save-prompt", "esc", expected=15)
    capture.choose("photo-cancel-save", 1, 5)
    capture.keys("photo-cancelled-table", "enter", expected=6)
    capture.keys("photo-directory-after-cancel", "file", expected=17)
    if capture.frames[-1]["frame_sha256"] != empty:
        raise ValueError("Declining the save changed the previously empty directory")
    capture.keys("photo-directory-after-cancel-back", "esc")
    capture.menu("after-cancel")


def write_results(capture, scratch, summary):
    empty = empty_photo_directory(capture)
    multiwavelength(capture, require_confirmation=True)
    check_cancel_save(capture, empty)
    summary["empty_and_cancelled_directory_match"] = True
    capture.choose("photo-confirmed-series", 0, 5, seconds=4)
    capture.keys("photo-confirmed-zero", "zero", seconds=12, expected=5)
    capture.keys("photo-confirmed-table", "enter", expected=6)
    capture.keys("photo-confirmed-measure", "start", seconds=40, expected=6)
    summary["rows"]["photo-multi"] = receipt(capture, scratch, "photo-multi")
    with (capture.output / "photo-multi.csv").open(encoding="utf-8-sig", newline="") as file:
        wavelengths = [row["Длина волны, нм"] for row in csv.DictReader(file, delimiter=";")]
    if wavelengths != ["262,2", "431,4", "585,6", "685,5"]:
        raise ValueError(f"Unexpected wavelengths in the saved series: {wavelengths}")
    save_photometry(capture)
    capture.menu("before-quantitative")
    calibrate_fixture_dark(capture)
    quantitative(capture)
    capture.keys("quantitative-result-table", "enter", expected=27)
    capture.take("sample-fixture", "adc SetSamples 26000 30000")
    capture.keys("quantitative-sample", "start", seconds=6, expected=27)
    summary["rows"]["quantitative"] = receipt(capture, scratch, "quantitative")
    if "nan" in (capture.output / "quantitative.csv").read_text(encoding="utf-8-sig").lower():
        raise ValueError("Quantitative calibration did not produce a finite result")
    save_quantitative(capture)
    capture.menu("before-kinetics")
    capture.take("kinetics-blank-fixture", "adc SetSamples 30000 30000")
    kinetics(capture)
    summary["rows"]["kinetics"] = receipt(capture, scratch, "kinetics")
    save_kinetics(capture)


def read_results(capture, scratch, baseline, summary):
    capture.choose("photo-enter", 0, 5, seconds=3)
    open_photometry(capture)
    summary["rows"]["photo-multi"] = receipt(capture, scratch, "photo-multi")
    capture.menu("before-quantitative")
    open_quantitative(capture)
    summary["rows"]["quantitative"] = receipt(capture, scratch, "quantitative")
    capture.menu("before-kinetics")
    capture.choose("kinetics-enter", 2, 48)
    open_kinetics(capture)
    summary["rows"]["kinetics"] = receipt(capture, scratch, "kinetics")
    for mode in EXPECTED_ROWS:
        original = (baseline / f"{mode}.csv").read_bytes()
        reopened = (capture.output / f"{mode}.csv").read_bytes()
        if original != reopened:
            raise ValueError(f"{mode}: CSV files differ after restarting the emulator")
    summary["csv_matches"] = True
    text = [path.read_text(encoding="utf-8").splitlines()[2:]
            for path in (baseline / "quantitative.txt", capture.output / "quantitative.txt")]
    if text[0] != text[1]:
        raise ValueError("Quantitative report contents differ after reopening the result")
    summary["quantitative_report_matches"] = True


def verify_restart(image, state_dir, output, phase):
    run_dir = output / phase
    run_dir.mkdir(parents=True, exist_ok=False)
    summary = {"pid": os.getpid(), "phase": phase, "rows": {}, "passed": False}
    try:
        digest = sha256((image or IMAGE).read_bytes()).digest()
        profile = FlashState(state_dir, digest).path
        summary["firmware_sha256"] = digest.hex()
        if phase == "save" and profile.exists():
            raise ValueError("Use an empty state directory for the save phase")
        if phase == "open":
            baseline = json.loads((output / "save" / "result.json").read_text(encoding="utf-8"))
            if not baseline["passed"] or baseline["firmware_sha256"] != digest.hex() or not profile.is_file():
                raise ValueError("The previous verified save and its flash profile are required")
        with TemporaryDirectory(prefix="ecros-restart-") as directory:
            scratch = Path(directory)
            session = Uv5400Session(config=scratch / "renode.conf", image=image, state_dir=state_dir)
            capture = Capture(session, run_dir)
            try:
                session._start()
                capture.take("warmup", 'emulation RunFor "92"', expected=2, timeout=320)
                capture.keys("main-menu", "esc", expected=3)
                if phase == "save":
                    write_results(capture, scratch, summary)
                else:
                    read_results(capture, scratch, output / "save", summary)
            finally:
                session.close()
        summary["passed"] = True
    except (OSError, RuntimeError, ValueError) as error:
        summary["error"] = str(error)
        raise
    finally:
        (run_dir / "result.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
                                             encoding="utf-8")
