"""Offline functional model of the ECROS-5300VI V5300 v1.0.16 CLI."""

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import re
from statistics import mean
import sys

if __package__:
    from .photometry import Capture
else:
    from photometry import Capture


COMMANDS = (
    "connect", "quit", "rezero", "getdark", "resetdark", "ge", "sa", "ga", "gettype",
    "getsoftver", "help", "company", "getslit", "getsample", "boot", "getslip", "ud",
    "getsn", "setsn",
)
PROMPT = b"\r\n>"
BAD_ARGUMENT = b"Bad Argument" + PROMPT


@dataclass(frozen=True)
class DeviceProfile:
    """Default values reproduce the original in the current Renode setup."""

    serial: str = "SN26040011024"
    initial_gain: int = 8
    zero_gain: int = 8
    slit: int = 4
    sample: int = 0
    initial_dark: tuple[int, ...] = (10, 20, 40, 80, 160, 320, 640, 1280)
    dark_samples: tuple[int, ...] = (0,) * 8
    energy_by_gain: tuple[int, ...] = (0,) * 8

    def __post_init__(self):
        for field in ("initial_gain", "zero_gain"):
            value = getattr(self, field)
            if type(value) is not int or not 1 <= value <= 8:
                raise ValueError(f"{field} must be an integer from 1 to 8")
        for field in ("slit", "sample"):
            value = getattr(self, field)
            if type(value) is not int or not 0 <= value <= 255:
                raise ValueError(f"{field} must be an unsigned byte")
        for field in ("initial_dark", "dark_samples", "energy_by_gain"):
            values = tuple(getattr(self, field))
            if len(values) != 8 or any(type(value) is not int or not 0 <= value <= 65535 for value in values):
                raise ValueError(f"{field} requires eight unsigned 16-bit integers")
            object.__setattr__(self, field, values)
        if not re.fullmatch(r"[ -~]{0,31}", self.serial):
            raise ValueError("serial must contain at most 31 printable ASCII characters")


def numeric_reply(values):
    return b"".join(f"{value}\r\n".encode("ascii") for value in values) + PROMPT


class V5300Twin:
    def __init__(self, profile=None, *, capture=None):
        if capture is not None and capture.dark_table is None:
            raise ValueError("CLI replay requires dark readings for all eight gains")
        self.profile = profile or DeviceProfile()
        self.connected = False
        self.capture = capture
        self.sample_cursor = 0
        self.gain = capture.gain if capture else self.profile.initial_gain
        self.dark = capture.dark_table if capture else self.profile.initial_dark
        self.reference = None
        self.serial = self.profile.serial

    def command(self, line):
        name, _, argument = line.rstrip("\r\n").partition(" ")
        if name not in COMMANDS:
            return b"Invalid Command." + PROMPT
        if argument and name not in {"sa", "ge", "setsn"}:
            return BAD_ARGUMENT
        if name == "help":
            return ("Command List:\r\n" + "\r\n".join(COMMANDS) + "\r\n>").encode("ascii")
        if name == "company":
            return b"Ecros Group" + PROMPT
        if name == "boot":
            reply = b"Not Supported! Please Power Off!" if self.connected else b"Disconnected"
            return reply + PROMPT
        if name == "connect":
            if self.connected:
                return b""
            self.connected = True
            return b"ok." + PROMPT
        if not self.connected:
            return b""
        if name == "quit":
            self.connected = False
            return PROMPT
        if name == "gettype":
            return b"PE-5300VI" + PROMPT
        if name == "getsoftver":
            return b"V1.0.16" + PROMPT
        if name == "getsn":
            return self.serial.encode("ascii") + PROMPT
        if name == "setsn":
            if not re.fullmatch(r"[ -~]{13}", argument):
                return BAD_ARGUMENT
            self.serial = argument
            return PROMPT
        if name == "ud":
            return b"Not Supported!" + PROMPT
        if name in {"getslit", "getslip"}:
            return str(self.profile.slit).encode("ascii") + PROMPT
        if name == "getsample":
            return str(self.profile.sample).encode("ascii") + PROMPT
        if name == "ga":
            return numeric_reply([self.gain])
        if name == "resetdark":
            self.dark = self.capture.dark_table if self.capture else self.profile.dark_samples
            self.reference = None
        if name in {"getdark", "resetdark"}:
            return numeric_reply(self.dark)
        if name == "rezero":
            if self.capture:
                self.gain = self.capture.gain
                self.reference = round(mean(self.capture.reference))
                self.sample_cursor = 0
            else:
                self.gain = self.profile.zero_gain
                self.reference = self.profile.energy_by_gain[self.gain - 1]
            return numeric_reply([self.reference, self.gain])
        if name in {"sa", "ge"}:
            return self.gain_command(name, argument)
        raise AssertionError(f"Declared command has no handler: {name}")

    def gain_command(self, name, argument):
        if name == "ge" and not argument:
            return PROMPT
        argument = argument.strip()
        if not re.fullmatch(r"[0-9]{1,5}", argument):
            return BAD_ARGUMENT
        value = int(argument)
        if name == "sa" and 1 <= value <= 8:
            self.gain = value
            return PROMPT
        if name == "ge" and value <= 200:
            if self.capture and value:
                if self.reference is None or self.gain != self.capture.gain:
                    raise ValueError("Select the recorded gain and run rezero before replaying samples")
                stop = self.sample_cursor + value
                if stop > len(self.capture.sample):
                    raise ValueError("Not enough recorded sample readings")
                readings = self.capture.sample[self.sample_cursor:stop]
                self.sample_cursor = stop
                return numeric_reply(readings)
            value_per_sample = self.profile.energy_by_gain[self.gain - 1]
            return numeric_reply([value_per_sample] * value)
        return BAD_ARGUMENT


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--command", action="append", help="Run a command (repeatable); otherwise read stdin")
    cli.add_argument("--profile", type=Path, help="JSON overrides for DeviceProfile fields")
    cli.add_argument("--capture", type=Path, help="Replay a CSV with dark, reference and sample ADC readings")
    args = cli.parse_args()
    try:
        override = json.loads(args.profile.read_text(encoding="utf-8-sig")) if args.profile else {}
        capture = Capture.from_csv(args.capture.read_text(encoding="utf-8-sig"), args.capture.name) if args.capture else None
        twin = V5300Twin(DeviceProfile(**override), capture=capture)
    except (OSError, ValueError, TypeError) as error:
        cli.error(str(error))
    for line in args.command or sys.stdin:
        if not line.strip():
            continue
        try:
            reply = twin.command(line)
        except ValueError as error:
            cli.exit(1, f"Capture replay: {error}\n")
        sys.stdout.buffer.write(reply)
        sys.stdout.buffer.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
