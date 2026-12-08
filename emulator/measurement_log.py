"""Read timestamped V5300-family terminal logs without assuming a device or wavelength."""

from dataclasses import dataclass, field
import re


LOG_LINE = re.compile(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?)\s+-\s?(.*)$")


@dataclass
class Exchange:
    time: str
    command: str
    reply: list[str] = field(default_factory=list)

    def counts(self, size):
        if len(self.reply) != size or any(not re.fullmatch(r"[0-9]{1,5}", value) for value in self.reply):
            return None
        values = [int(value) for value in self.reply]
        return values if all(value <= 65535 for value in values) else None


def exchanges(text):
    result = []
    for line in text.lstrip("\ufeff").splitlines():
        match = LOG_LINE.fullmatch(line)
        if not match:
            continue
        timestamp, body = match.groups()
        body = body.strip()
        if body.startswith(">") and body[1:].strip():
            result.append(Exchange(timestamp, body[1:].strip()))
        elif not result and body == "connect":
            result.append(Exchange(timestamp, body))
        elif result and body not in {"", ">"}:
            result[-1].reply.append(body)
    return result


def extract_first_stable_capture(text):
    events = exchanges(text)
    model = next((event.reply[0] for event in events if event.command == "gettype" and len(event.reply) == 1), None)
    reference = dark = wavelength = None
    samples = []
    for event in events:
        command, _, argument = event.command.partition(" ")
        if command in {"connect", "quit", "rezero", "swl", "swm", "setfilter", "setlamp", "resetdark", "sa",
                       "d2on", "d2off", "wuon", "wuoff"}:
            if samples:
                break
            reference = event if command == "rezero" else None
            if command in {"connect", "quit", "swl", "swm"}:
                wavelength = None
                if command in {"connect", "quit"}:
                    dark = None
            if command == "resetdark":
                dark = event.counts(8)
        elif command == "getwl" and len(event.reply) == 1 and re.fullmatch(r"[0-9]{1,5}(?:\.[0-9]+)?", event.reply[0]):
            measured_wavelength = float(event.reply[0])
            if samples and measured_wavelength != wavelength:
                break
            if not reference:
                wavelength = measured_wavelength
        elif command == "getdark":
            table = event.counts(8)
            if samples and table != dark:
                break
            if table is not None:
                dark = table
        elif command == "ge" and reference and dark and re.fullmatch(r"[1-9][0-9]{0,2}", argument):
            ref = reference.counts(2)
            batch = event.counts(int(argument))
            if ref and batch and 1 <= ref[1] <= 8:
                samples.extend(batch)
                last_sample_time = event.time
    if not samples:
        raise ValueError("В журнале не найдена серия с опорным отсчётом, темновой таблицей и ответом ge N.")
    blank, gain = reference.counts(2)
    return {"gain": gain, "wavelength_nm": wavelength, "dark": [dark[gain - 1]], "dark_table": dark,
            "reference": [blank], "sample": samples, "reported_type": model,
            "reference_time": reference.time, "last_sample_time": last_sample_time}
