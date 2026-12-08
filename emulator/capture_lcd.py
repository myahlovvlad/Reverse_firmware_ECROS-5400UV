"""Capture the original V5300 display framebuffer from a local Renode run."""

import argparse
import base64
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess

if __package__:
    from .run_v5300 import IMAGE, IMAGE_SHA256, ROOT
else:
    from run_v5300 import IMAGE, IMAGE_SHA256, ROOT


def capture():
    renode = shutil.which("renode")
    if not renode:
        raise ValueError("Renode is unavailable on PATH")
    if hashlib.sha256(IMAGE.read_bytes()).hexdigest() != IMAGE_SHA256:
        raise ValueError("The LCD address is specific to the original V5300 v1.0.16 image")
    commands = ('include @emulator/configs/v5300_boot.resc; emulation RunFor "2.5"; '
                'echo "LCD_FRAME_START"; sysbus ReadBytes 0x2000048F 1024; echo "LCD_FRAME_END"; quit')
    run = subprocess.run([renode, "--disable-gui", "--console", "--plain", "--execute", commands],
                         cwd=ROOT, capture_output=True, timeout=60)
    log = run.stdout.decode("utf-8", errors="replace").replace("\r", "")
    marked = re.search(r"(?ms)^LCD_FRAME_START\s*\[([^]]+)\]\s*LCD_FRAME_END", log)
    if run.returncode or not marked or "[INFO] cpu: V5300_REACHED_MAIN_LOOP" not in log:
        raise ValueError(f"Renode did not reach a complete LCD capture:\n{log[-1800:]}")
    framebuffer = bytes(int(value, 16) for value in re.findall(r"0x[0-9a-fA-F]+", marked[1]))
    if len(framebuffer) != 1024 or not any(framebuffer):
        raise ValueError("Expected a populated 1024-byte LCD framebuffer")
    if hashlib.sha256(IMAGE.read_bytes()).hexdigest() != IMAGE_SHA256:
        raise ValueError("The source image changed during the capture")
    return {
        "width": 128, "height": 64, "packing": "vertical-pages-lsb", "address": "0x2000048F",
        "origin": "Original V5300 in Renode after 2.53 seconds of virtual time",
        "firmware_sha256": IMAGE_SHA256, "frame_sha256": hashlib.sha256(framebuffer).hexdigest(),
        "pixels_on": sum(byte.bit_count() for byte in framebuffer),
        "data_base64": base64.b64encode(framebuffer).decode("ascii"),
    }, log


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "emulator/traces/v5300_lcd")
    args = parser.parse_args()
    try:
        frame, log = capture()
        args.output.mkdir(parents=True, exist_ok=True)
        (args.output / "renode.log").write_text(log, encoding="utf-8")
        (args.output / "frame.json").write_text(json.dumps(frame, indent=2) + "\n", encoding="ascii")
        print(f"128x64, {frame['pixels_on']} on pixels, SHA-256 {frame['frame_sha256']}")
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f"LCD capture failed: {error}\n")


if __name__ == "__main__":
    main()
