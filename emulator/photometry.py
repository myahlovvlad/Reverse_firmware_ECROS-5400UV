"""Dark-corrected photometry and concentration curves for recorded ADC readings."""

from collections import defaultdict
import csv
from dataclasses import dataclass
from io import StringIO
import math
from statistics import mean


MODES = {"factor", "linear", "quadratic"}
CSV_FIELDS = {"phase", "gain", "wavelength_nm", "counts"}


@dataclass(frozen=True)
class Capture:
    source: str
    wavelength_nm: float | None
    gain: int
    dark: tuple[int, ...]
    reference: tuple[int, ...]
    sample: tuple[int, ...]
    dark_table: tuple[int, ...] | None = None

    def __post_init__(self):
        if not isinstance(self.source, str) or not self.source.strip() or len(self.source) > 160:
            raise ValueError("A capture source of 1–160 characters is required")
        if self.wavelength_nm is not None and (not math.isfinite(self.wavelength_nm) or self.wavelength_nm <= 0):
            raise ValueError("Wavelength must be a positive number in nm")
        if type(self.gain) is not int or not 1 <= self.gain <= 8:
            raise ValueError("Gain must be an integer from 1 to 8")
        for field in ("dark", "reference", "sample"):
            values = tuple(getattr(self, field))
            if not values or len(values) > 10000:
                raise ValueError(f"{field} requires 1–10000 ADC readings")
            if any(type(value) is not int or not 0 <= value <= 65535 for value in values):
                raise ValueError(f"{field} readings must be unsigned 16-bit integers")
            object.__setattr__(self, field, values)
        if self.dark_table is not None:
            if (len(self.dark_table) != 8 or any(type(value) is not int or not 0 <= value <= 65535
                                                 for value in self.dark_table)):
                raise ValueError("The replay dark table requires eight unsigned 16-bit integers")
            if self.dark_table[self.gain - 1] != round(mean(self.dark)):
                raise ValueError("The replay dark table disagrees with the selected gain readings")
            object.__setattr__(self, "dark_table", tuple(self.dark_table))

    @classmethod
    def from_csv(cls, text, source):
        reader = csv.DictReader(StringIO(text.lstrip("\ufeff")))
        if not reader.fieldnames or set(reader.fieldnames) != CSV_FIELDS or len(reader.fieldnames) != len(CSV_FIELDS):
            raise ValueError("CSV columns must be phase,gain,wavelength_nm,counts")
        groups = defaultdict(list)
        wavelengths, settings = set(), set()
        for row in reader:
            try:
                phase, gain, wave, counts = row["phase"], int(row["gain"]), float(row["wavelength_nm"]), int(row["counts"])
                if phase not in {"dark", "reference", "sample"} or not 1 <= gain <= 8 or not 0 <= counts <= 65535:
                    raise ValueError("out of range")
                if None in row or not math.isfinite(wave) or wave <= 0:
                    raise ValueError("invalid wavelength or column count")
            except (TypeError, ValueError) as error:
                raise ValueError(f"Invalid capture data at CSV line {reader.line_num}") from error
            groups[phase, gain].append(counts)
            wavelengths.add(wave)
            if phase != "dark":
                settings.add((gain, wave))
        if len(settings) != 1 or len(wavelengths) != 1:
            raise ValueError("Use one gain and wavelength for reference and sample, plus dark readings at that wavelength")
        gain, wave = next(iter(settings))
        dark_groups = [groups["dark", index] for index in range(1, 9)]
        dark_table = tuple(round(mean(values)) for values in dark_groups) if all(dark_groups) else None
        return cls(source, wave, gain, groups["dark", gain], groups["reference", gain], groups["sample", gain], dark_table)


@dataclass(frozen=True)
class Calibration:
    mode: str = "factor"
    k: float = 1.0
    b: float = 0.0
    q: float = 0.0
    unit: str = "mg/L"
    wavelength_nm: float | None = None
    multiplier: float = 1.0
    path_length_mm: float | None = None
    replicates: int | None = None

    def __post_init__(self):
        if self.mode not in MODES or not all(math.isfinite(value) for value in (self.k, self.b, self.q)):
            raise ValueError("Choose a calibration model and finite coefficients")
        if not isinstance(self.unit, str) or not self.unit.strip() or len(self.unit) > 24:
            raise ValueError("A concentration unit of 1–24 characters is required")
        if self.wavelength_nm is not None and (not math.isfinite(self.wavelength_nm) or self.wavelength_nm <= 0):
            raise ValueError("Calibration wavelength must be positive")
        if not math.isfinite(self.multiplier) or self.multiplier <= 0:
            raise ValueError("F must be positive")
        if self.path_length_mm is not None and (not math.isfinite(self.path_length_mm) or self.path_length_mm <= 0):
            raise ValueError("L must be positive")
        if self.replicates is not None and (type(self.replicates) is not int or not 1 <= self.replicates <= 200):
            raise ValueError("n must be an integer from 1 to 200")

    def concentration(self, absorbance):
        base = self.k * absorbance
        if self.mode != "factor":
            base += self.b
        if self.mode == "quadratic":
            base += self.q * absorbance ** 2
        return base * self.multiplier


@dataclass(frozen=True)
class Measurement:
    dark_counts: float
    reference_counts: float
    sample_counts: float
    transmittance_pct: float
    absorbance: float
    concentration: float
    unit: str


def measure(capture, curve):
    if curve.wavelength_nm is not None and (capture.wavelength_nm is None or
            not math.isclose(curve.wavelength_nm, capture.wavelength_nm, abs_tol=1e-8)):
        raise ValueError("The calibration and the capture must use the same wavelength")
    if any(65535 in values for values in (capture.dark, capture.reference, capture.sample)):
        raise ValueError("ADC saturation at 65535 counts")
    dark, reference, sample = map(mean, (capture.dark, capture.reference, capture.sample))
    if reference <= dark:
        raise ValueError("The reference signal must exceed the dark signal")
    if sample <= dark:
        raise ValueError("The sample signal must exceed the dark signal")
    ratio = (sample - dark) / (reference - dark)
    absorbance = -math.log10(ratio)
    concentration = curve.concentration(absorbance)
    if not math.isfinite(concentration):
        raise ValueError("The calibration result exceeds the numeric range")
    return Measurement(dark, reference, sample, 100 * ratio, absorbance, concentration, curve.unit)


def _dot(left, right):
    return math.fsum(a * b for a, b in zip(left, right))


def fit_calibration(points, mode, unit, wavelength_nm=None):
    """Least-squares fit of C as a function of A using scaled QR."""
    sizes = {"factor": 1, "linear": 2, "quadratic": 3}
    if mode not in sizes or not sizes[mode] <= len(points) <= 1000:
        raise ValueError("The model requires enough calibration standards, up to 1000 points")
    x, y = zip(*points)
    if not all(math.isfinite(value) for value in (*x, *y)):
        raise ValueError("Calibration standards must contain finite values")
    center = mean(x) if mode != "factor" else 0
    scale = max(abs(value - center) for value in x)
    if not scale:
        raise ValueError("Calibration absorbances must contain independent values")
    z = [(value - center) / scale for value in x]
    columns = [z] if mode == "factor" else [[1] * len(x), z]
    if mode == "quadratic":
        columns.append([value ** 2 for value in z])
    orthogonal = []
    upper = [[0.0] * len(columns) for _ in columns]
    for column, values in enumerate(columns):
        residual = list(values)
        for row, vector in enumerate(orthogonal):
            weight = _dot(vector, residual)
            upper[row][column] = weight
            residual = [value - weight * component for value, component in zip(residual, vector)]
        length = math.sqrt(_dot(residual, residual))
        if length <= 1e-12 * math.sqrt(len(x)):
            raise ValueError("Calibration absorbances do not determine the selected model")
        upper[column][column] = length
        orthogonal.append([value / length for value in residual])
    fitted = [0.0] * len(columns)
    for row in reversed(range(len(columns))):
        fitted[row] = (_dot(orthogonal[row], y) - _dot(upper[row], fitted)) / upper[row][row]
    if mode == "factor":
        curve = Calibration(mode, k=fitted[0] / scale, unit=unit, wavelength_nm=wavelength_nm)
    else:
        intercept, slope = fitted[:2]
        quadratic = fitted[2] / scale ** 2 if mode == "quadratic" else 0
        curve = Calibration(mode, k=slope / scale - 2 * quadratic * center,
                            b=intercept - slope * center / scale + quadratic * center ** 2,
                            q=quadratic, unit=unit, wavelength_nm=wavelength_nm)
    average = mean(y)
    total = math.fsum((value - average) ** 2 for value in y)
    error = math.fsum((curve.concentration(a) - c) ** 2 for a, c in points)
    return curve, (1 - error / total if total else None)
