"""Capture CP866 receipts and export their measured rows as Russian CSV."""

import argparse
import csv
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory

from .uv5400 import Uv5400Session
from .uv5400_capture_modes import Capture, kinetics, multiwavelength, quantitative
from .uv5400_ru_complete import CP866_PAGE


def photometry(capture):
    capture.choose("single-photometry", 0, 5, seconds=4)
    capture.keys("single-zero", "zero", seconds=12)
    capture.keys("single-table", "enter", expected=6)
    capture.keys("single-measured", "start", seconds=2, expected=6)


def quant_results(capture):
    quantitative(capture)
    capture.keys("quantitative-result-table", "enter", expected=27)
    capture.keys("quantitative-sample", "start", seconds=3, expected=27)


MODES = {
    "photo-single": (photometry, 7, "Фотометрия", ("Номер", "Длина волны, нм", "A", "%T")),
    "photo-multi": (multiwavelength, 7, "Фотометрия", ("Номер", "Длина волны, нм", "A", "%T")),
    "quantitative": (quant_results, 28, "Градуировка", ("Номер", "A", "Концентрация")),
    "kinetics": (kinetics, 56, "Кинетика", ("Время, с", "A", "%T")),
}


def receipt_parts(data):
    output = bytearray()
    cursor = 0
    while cursor < len(data):
        if data[cursor:cursor + 3] == b"\x1dv0":
            if cursor + 8 > len(data):
                raise ValueError("Truncated ESC/POS image header")
            width = int.from_bytes(data[cursor + 4:cursor + 6], "little")
            height = int.from_bytes(data[cursor + 6:cursor + 8], "little")
            start = cursor + 8
            cursor = start + width * height
            if cursor > len(data):
                raise ValueError("Truncated ESC/POS image")
            if output:
                yield output.decode("cp866")
                output.clear()
            yield (width * 8, height, data[start:cursor])
        elif data[cursor:cursor + 2] == b"\x1b@":
            cursor += 2
        elif data[cursor:cursor + 2] == b"\x1bB":
            cursor += 4
        elif data[cursor:cursor + 1] == b"\x1b" or data[cursor:cursor + 2] == b"\x1d!":
            cursor += 3
        else:
            value = data[cursor]
            if value == 10 or value >= 32:
                output.append(value)
            cursor += 1
    if output:
        yield output.decode("cp866")


def decode_receipt(data):
    return "".join(part if isinstance(part, str) else "\n" for part in receipt_parts(data))


def export_receipt(out, mode, title, headers, data):
    if CP866_PAGE + title.encode("cp866") not in data:
        raise ValueError(f"{mode}: the expected Russian title was not printed")
    text = decode_receipt(data)
    number = r"[-+]?\d+(?:\.\d+)?"
    columns = [number] * len(headers)
    if mode == "quantitative":
        columns[-1] = rf"(?:{number}|nan)"
    pattern = re.compile(r"^\s*(" + r")\s+(".join(columns) + r")\s*$")
    rows = [match.groups() for line in text.splitlines() if (match := pattern.fullmatch(line))]
    if not rows:
        raise ValueError(f"{mode}: there are no exported measurement rows")
    (out / f"{mode}.txt").write_text(text, encoding="utf-8")
    with (out / f"{mode}.csv").open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file, delimiter=";")
        writer.writerow(headers)
        writer.writerows(tuple(value.replace(".", ",") for value in row) for row in rows)
    return len(rows)


def write_review(output, summary):
    from PIL import Image

    names = {"photo-single": "Фотометрия · одна длина волны",
             "photo-multi": "Фотометрия · несколько длин волн",
             "quantitative": "Количественный анализ", "kinetics": "Кинетика"}
    sections = []
    for mode, outcome in summary["received"].items():
        articles = []
        if "error" in outcome:
            articles.append(f'<p>{escape(outcome["error"])}</p>')
        else:
            for index, part in enumerate(receipt_parts((output / f"{mode}.bin").read_bytes())):
                if isinstance(part, str):
                    articles.append(f"<pre>{escape(part)}</pre>")
                else:
                    width, height, pixels = part
                    name = f"{mode}-graph-{index}.png"
                    raster = Image.frombytes("1", (width, height), bytes(byte ^ 0xFF for byte in pixels))
                    raster.save(output / name)
                    articles.append(f'<img src="{name}" alt="График из потока ESC/POS">')
            articles.append(f'<p><a href="{mode}.csv" download>CSV</a> · '
                            f'<a href="{mode}.txt" download>Текст</a> · '
                            f'<a href="{mode}.bin" download>ESC/POS</a></p>')
            if "reopened_rows" in outcome:
                reopened = "photo-reopened" if mode == "photo-multi" else "kinetics-reopened"
                articles.append(f'<p><a href="{reopened}.csv" download>CSV после повторного открытия</a></p>')
            if "storage_error" in outcome:
                articles.append(f'<p>{escape(outcome["storage_error"])}</p>')
        sections.append(f"<section><h2>{names[mode]}</h2>{''.join(articles)}</section>")
    page = """<!doctype html><html lang="ru"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ECROS-5400UV · Предпросмотр печати</title>
<style>
body{max-width:61rem;margin:auto;padding:1.5rem;font:16px/1.5 system-ui;background:#eef2f6;color:#182b3b}
main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,27rem),1fr));gap:1rem}
section{padding:1rem;background:white;overflow:auto} h2{font-size:1.1rem}
pre{line-height:1.35;margin:.25rem 0} img{max-width:100%;image-rendering:pixelated}
</style>
<h1>ECROS-5400UV · Предпросмотр печати</h1>
<p>Поток USART2 из прогона Renode. Значения получены от виртуального оптического тракта.
CSV сформирован из полученных строк. В количественном анализе `nan` сохранён из ответа прибора.</p>
"""
    (output / "index.html").write_text(page + "<main>" + "".join(sections) + "</main>\n", encoding="utf-8")


def save_photometry(capture):
    capture.keys("photo-save-prompt", "esc", expected=15)
    capture.choose("photo-save-name", 0, 16)
    capture.keys("photo-save-name-input", 1, 2, 3, 4, expected=16)
    saved = capture.keys("photo-save-confirmed", "enter", seconds=5)
    if saved not in (5, 6):
        raise ValueError(f"Unexpected LCD state after saving photometry: {saved}")


def open_photometry(capture):
    if capture.frames[-1]["screen"] == 5:
        capture.keys("photo-open-table", "enter", expected=6)
    capture.keys("photo-open-directory", "file", expected=17)
    capture.choose("photo-open-saved", 0, 6)


def save_kinetics(capture):
    capture.keys("kinetics-save", "esc", expected=59)
    capture.choose("kinetics-save-name", 0, 60)
    capture.keys("kinetics-save-name-input", 4, 3, 2, 1, expected=60)
    capture.keys("kinetics-saved", "enter", seconds=6, expected=3)


def open_kinetics(capture):
    capture.keys("kinetics-open-directory", "file", expected=61)
    capture.choose("kinetics-open-saved", 0, 48)


def calibrate_fixture_dark(capture):
    capture.choose("settings", 3, 62)
    capture.choose("settings-dark", 3, 66)
    capture.take("dark-fixture", "adc SetSamples 1000 1000")
    capture.keys("dark-active", "enter", expected=66)
    capture.keys("dark-ready", seconds=8, expected=66)
    capture.menu("dark-fixture")
    capture.take("blank-fixture", "adc SetSamples 30000 30000")


def verify_reopened(capture, scratch, output, mode):
    _, prompt, title, headers = MODES[mode]
    if mode == "photo-multi":
        save_photometry(capture)
        open_photometry(capture)
        reopened, screen = "photo-reopened", 6
    else:
        save_kinetics(capture)
        capture.choose("kinetics-enter-again", 2, 48)
        open_kinetics(capture)
        reopened, screen = "kinetics-reopened", 48
    wire = scratch / f"{reopened}.bin"
    path = wire.as_posix().replace(" ", r"\ ")
    capture.session._send(f"usart2 CreateFileBackend @{path} true")
    try:
        capture.keys(f"{reopened}-print", "print", expected=prompt)
        capture.choose(f"{reopened}-print-confirmed", 0, screen, seconds=6)
    finally:
        capture.session._send(f"usart2 CloseFileBackend @{path}")
    data = wire.read_bytes()
    (output / f"{reopened}.bin").write_bytes(data)
    rows = export_receipt(output, reopened, title, headers, data)
    if (output / f"{reopened}.csv").read_bytes() != (output / f"{mode}.csv").read_bytes():
        raise ValueError(f"{mode}: the reopened table differs from the original print")
    return rows


def capture_receipts(image_path, output, modes, *, verify_wavelengths=False, verify_storage=False):
    output.mkdir(parents=True, exist_ok=False)
    results = {}
    with TemporaryDirectory(prefix="ecros-receipts-") as directory:
        scratch = Path(directory)
        image = scratch / "firmware.hex"
        shutil.copyfile(image_path, image)
        session = Uv5400Session(config=scratch / "renode.conf", image=image)
        capture = Capture(session, output)
        try:
            session._start()
            capture.take("logo", 'emulation RunFor "3.5"', expected=0)
            capture.take("diagnostic", 'emulation RunFor "2.5"', expected=1)
            capture.take("warmup", 'emulation RunFor "86"', expected=2, timeout=320)
            capture.keys("main-menu", "esc", expected=3)
            for mode in modes:
                action, prompt, title, headers = MODES[mode]
                wire = scratch / f"{mode}.bin"
                path = wire.as_posix().replace(" ", r"\ ")
                try:
                    capture.menu(mode)
                    if mode == "photo-multi" and (verify_wavelengths or verify_storage):
                        multiwavelength(capture, require_confirmation=True)
                    else:
                        if mode == "kinetics" and verify_storage:
                            calibrate_fixture_dark(capture)
                        action(capture)
                    session._send(f"usart2 CreateFileBackend @{path} true")
                    try:
                        for attempt in range(3):
                            if capture.keys(f"{mode}-print-prompt-{attempt}", "print") == prompt:
                                break
                            capture.keys(f"{mode}-measurement-{attempt}", "start", seconds=3)
                        else:
                            raise ValueError(f"{mode}: did not reach the print dialog")
                        capture.keys(f"{mode}-print-confirmed", "enter", seconds=6)
                    finally:
                        session._send(f"usart2 CloseFileBackend @{path}")
                    data = wire.read_bytes()
                    (output / f"{mode}.bin").write_bytes(data)
                    rows = export_receipt(output, mode, title, headers, data)
                    if mode == "photo-multi" and verify_wavelengths:
                        with (output / f"{mode}.csv").open(encoding="utf-8-sig", newline="") as file:
                            wavelengths = [row["Длина волны, нм"] for row in csv.DictReader(file, delimiter=";")]
                        if wavelengths != ["262,2", "431,4", "585,6", "685,5"]:
                            raise ValueError(f"Unexpected wavelengths in the completed series: {wavelengths}")
                    results[mode] = {"bytes": len(data), "rows": rows}
                    if verify_storage and mode in ("photo-multi", "kinetics"):
                        try:
                            results[mode]["reopened_rows"] = verify_reopened(capture, scratch, output, mode)
                        except (OSError, ValueError) as error:
                            results[mode]["storage_error"] = str(error)
                            print(error, flush=True)
                except (OSError, ValueError) as error:
                    results[mode] = {"error": str(error)}
                    print(error, flush=True)
        finally:
            session.close()
            summary = {"firmware_sha256": sha256(image.read_bytes()).hexdigest(), "received": results}
            (output / "receipts.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
            write_review(output, summary)
    return results


def review_existing(image, output):
    path = output / "receipts.json"
    summary = json.loads(path.read_text(encoding="utf-8"))
    if sha256(image.read_bytes()).hexdigest() != summary["firmware_sha256"]:
        raise ValueError("The image SHA-256 differs from the capture")
    for mode, previous in summary["received"].items():
        raw = output / f"{mode}.bin"
        if not raw.is_file():
            continue
        _, _, title, headers = MODES[mode]
        data = raw.read_bytes()
        rows = export_receipt(output, mode, title, headers, data)
        summary["received"][mode] = {"bytes": len(data), "rows": rows}
        if "error" in previous:
            summary["received"][mode]["initial_export_error"] = previous["error"]
    path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    write_review(output, summary)
    return summary["received"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--modes", nargs="+", choices=MODES, default=list(MODES))
    parser.add_argument("--review-existing", action="store_true")
    parser.add_argument("--verify-wavelengths", action="store_true")
    parser.add_argument("--verify-storage", action="store_true")
    args = parser.parse_args()
    if args.review_existing:
        result = review_existing(args.image, args.output)
    else:
        result = capture_receipts(args.image, args.output, dict.fromkeys(args.modes),
                                  verify_wavelengths=args.verify_wavelengths, verify_storage=args.verify_storage)
    print(json.dumps(result))
    if any("error" in outcome or "storage_error" in outcome for outcome in result.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
