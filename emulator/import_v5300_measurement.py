"""Convert saved instrument replies into an offline photometry capture CSV."""

import argparse
import csv
from io import StringIO
import math
from pathlib import Path
import re

from .photometry import Capture


def numeric_reply(raw, name):
    text = raw.decode("ascii").strip()
    if not text.endswith(">"):
        raise ValueError(f"{name}: expected the final V5300 prompt '>'")
    lines = [line.strip() for line in text[:-1].splitlines() if line.strip()]
    if any(not re.fullmatch(r"[0-9]{1,5}", line) for line in lines):
        raise ValueError(f"{name}: provide only the numeric response without terminal echo")
    return [int(line) for line in lines]


def to_csv(dark, reference, sample, wavelength_nm):
    if not math.isfinite(wavelength_nm) or wavelength_nm <= 0:
        raise ValueError("Enter the wavelength set on the instrument, in nm")
    dark_values = numeric_reply(dark, "resetdark")
    reference_values = numeric_reply(reference, "rezero")
    samples = numeric_reply(sample, "ge")
    if len(dark_values) != 8 or len(reference_values) != 2 or not 1 <= len(samples) <= 200:
        raise ValueError("Expected eight resetdark values, two rezero values and 1–200 ge readings")
    blank, gain = reference_values
    stream = StringIO()
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(["phase", "gain", "wavelength_nm", "counts"])
    writer.writerows(("dark", index, wavelength_nm, value) for index, value in enumerate(dark_values, 1))
    writer.writerow(["reference", gain, wavelength_nm, blank])
    writer.writerows(("sample", gain, wavelength_nm, value) for value in samples)
    text = stream.getvalue()
    Capture.from_csv(text, "Saved V5300 replies")
    return text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dark", type=Path, required=True, help="Raw text reply of resetdark")
    parser.add_argument("--reference", type=Path, required=True, help="Raw text reply of rezero (counts, gain)")
    parser.add_argument("--sample", type=Path, required=True, help="Raw text reply of ge N")
    parser.add_argument("--wavelength", type=float, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        text = to_csv(args.dark.read_bytes(), args.reference.read_bytes(), args.sample.read_bytes(), args.wavelength)
        with args.output.open("x", encoding="ascii", newline="") as destination:
            destination.write(text)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Capture import: {error}\n")


if __name__ == "__main__":
    main()
