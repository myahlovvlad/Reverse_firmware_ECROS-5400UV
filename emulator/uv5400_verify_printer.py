"""Capture and verify a Russian photometry receipt on the virtual printer UART."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory

from .uv5400 import Uv5400Session
from .uv5400_capture_modes import Capture
from .uv5400_localization import OPEN_MENU
from .uv5400_ru_complete import CP866_PAGE


def capture_receipt(image_path, output):
    output.mkdir(parents=True, exist_ok=False)
    with TemporaryDirectory(prefix="ecros-print-") as directory:
        temp = Path(directory)
        image = temp / "printer.hex"
        shutil.copyfile(image_path, image)
        wire = temp / "usart2.bin"
        path = wire.as_posix().replace(" ", r"\ ")
        session = Uv5400Session(config=temp / "renode.conf", image=image)
        try:
            session._start()
            capture = Capture(session, output)
            capture.take("main-menu", f"usart2 CreateFileBackend @{path} true",
                         *OPEN_MENU, expected=3, timeout=320)
            capture.keys("photometry", "enter", seconds=4, expected=5)
            capture.keys("blank", "zero", seconds=12)
            capture.keys("table", "enter", expected=6)
            for attempt in range(3):
                capture.keys(f"measurement-{attempt + 1}", "start", seconds=2, expected=6)
                if capture.keys(f"print-confirm-{attempt + 1}", "print") == 7:
                    break
            else:
                raise ValueError("The instrument did not produce a printable measurement")
            capture.keys("print-accepted", "enter", seconds=5)
            session._send(f"usart2 CloseFileBackend @{path}")
        finally:
            session.close()
            if wire.exists():
                shutil.copyfile(wire, output / "usart2.bin")
    return (output / "usart2.bin").read_bytes()


def verify_receipt(data):
    # The photometry receipt uses ESC/POS formatting commands and plain text.
    # Its title selects CP866 before emitting the first Russian byte.
    if CP866_PAGE + "Фотометрия".encode("cp866") not in data:
        raise ValueError("Russian photometry title or ESC/POS page selection is missing")
    text = re.sub(rb"\x1b(?:@|[aEdt].|B..)|\x1d!.", b"", data, flags=re.DOTALL)
    text = re.sub(rb"[\x00-\x09\x0b-\x1f]", b"", text).decode("cp866")
    if "Ном     Дл. волны" not in text or "--- Конец ---" not in text or "656.1" not in text:
        raise ValueError("The captured receipt lacks the Russian headings or measurement")
    return text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    data = capture_receipt(args.image, args.output)
    text = verify_receipt(data)
    (args.output / "receipt.txt").write_text(text, encoding="utf-8")
    report = {"firmware_sha256": sha256(args.image.read_bytes()).hexdigest(),
              "uart": "USART2", "bytes": len(data), "encoding": "cp866",
              "page_command": CP866_PAGE.hex(), "result": "passed"}
    (args.output / "capture-summary.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
