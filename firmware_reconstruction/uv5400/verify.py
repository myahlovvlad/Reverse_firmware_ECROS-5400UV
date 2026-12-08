"""Verify the multiwavelength controller on the host and on Cortex-M3 in Renode."""

from argparse import ArgumentParser
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def verify(output=None, host_gcc=False):
    sources = [str(HERE / "multiwavelength.c"), str(HERE / "verify_multiwavelength.c")]
    options = ["-std=c11", "-Wall", "-Wextra", "-Werror", "-O2"]
    with TemporaryDirectory(prefix="uv5400-multiwavelength-") as directory:
        scratch = Path(directory)
        elf = scratch / "verify.elf"
        native = None
        if host_gcc:
            host = scratch / "verify.exe"
            subprocess.run(["gcc", *options, *sources, "-o", str(host)], check=True, timeout=60)
            native = subprocess.check_output([str(host)], text=True, timeout=15)
            print(native, end="")
        subprocess.run([
            "arm-none-eabi-gcc", *options, "-mcpu=cortex-m3", "-mthumb", "-ffreestanding",
            "-fno-builtin", "-fno-unwind-tables", "-fno-asynchronous-unwind-tables",
            "-ffunction-sections", "-fdata-sections", "-DUV5400_TEST_CORTEX_M3",
            "-nostdlib", "-Wl,--gc-sections", "-T", str(HERE / "selftest.ld"),
            *sources, "-o", str(elf),
        ], check=True, timeout=60)
        renode = shutil.which("renode")
        if renode is None:
            raise FileNotFoundError("Renode is unavailable on PATH.")
        image = elf.as_posix().replace(" ", r"\ ")
        command = ('include @emulator/configs/uv5400_platform.resc; '
                   f'sysbus LoadELF @{image}; emulation RunFor "0.02"; '
                   'echo "UV5400_SELFTEST_RESULT"; sysbus ReadDoubleWord 0x20000000; quit')
        run = subprocess.run([
            renode, "--disable-gui", "--console", "--plain", "--config", str(scratch / "renode.conf"),
            "--execute", command,
        ], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=70)
        log = (run.stdout + run.stderr).replace(str(ROOT), "<workspace>")
        log = log.replace(str(scratch), "<build>").replace(scratch.as_posix(), "<build>")
        if output is not None:
            output.mkdir(parents=True, exist_ok=True)
            if native is not None:
                (output / "host.log").write_text(native, encoding="utf-8")
            (output / "renode.log").write_text(log, encoding="utf-8")
        outcome = re.search(r"(?m)^UV5400_SELFTEST_RESULT\s+(0x[0-9a-fA-F]+)", log)
        if run.returncode or not outcome or int(outcome[1], 16) != 0x54000000:
            raise RuntimeError(log[-2800:])
        if output is not None:
            shutil.copyfile(elf, output / elf.name)
        print("Renode Cortex-M3: 0x54000000 (all checks passed).")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Save the Renode log and the test ELF.")
    parser.add_argument("--host-gcc", action="store_true", help="Also run the tests with native GCC.")
    args = parser.parse_args()
    verify(args.output, args.host_gcc)
