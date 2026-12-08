"""Serial session controlled by the local operator dialog."""

from dataclasses import asdict, dataclass
import re
from threading import Lock


@dataclass(frozen=True)
class SerialSettings:
    port: str = ""
    baudrate: int = 115200
    bytesize: int = 8
    parity: str = "N"
    stopbits: float = 1
    flow: str = "none"

    def __post_init__(self):
        if type(self.baudrate) is not int or self.baudrate not in {9600, 19200, 38400, 57600, 115200, 230400}:
            raise ValueError("Недопустимая скорость порта.")
        if type(self.bytesize) is not int or self.bytesize not in {7, 8} or self.parity not in {"N", "E", "O"}:
            raise ValueError("Недопустимые параметры битов данных или чётности.")
        if type(self.stopbits) not in {int, float} or self.stopbits not in {1, 1.5, 2}:
            raise ValueError("Недопустимое число стоп-битов.")
        if self.flow not in {"none", "xonxoff", "rtscts", "dsrdtr"} or not isinstance(self.port, str):
            raise ValueError("Недопустимый порт или режим управления потоком.")


def available_ports():
    from serial.tools.list_ports import comports
    return comports()


def open_port(**settings):
    from serial import Serial
    return Serial(**settings)


class InstrumentConnection:
    def __init__(self, serial_factory=open_port, port_list=available_ports):
        self.serial_factory = serial_factory
        self.port_list = port_list
        self._lock = Lock()
        self._port = None
        self._identification = None

    def ports(self):
        result = []
        for item in self.port_list():
            usb = item.vid is not None
            fallback = "USB-последовательный порт" if usb else "Последовательный порт"
            label = item.description if item.description and "\ufffd" not in item.description else fallback
            result.append({"port": item.device, "label": label, "usb": usb})
        return result

    def detect(self):
        candidates = [item for item in self.ports() if item["usb"]]
        if not candidates:
            raise ValueError("USB-последовательный порт прибора не найден. Можно выбрать порт вручную.")
        if len(candidates) != 1:
            raise ValueError("Найдено несколько USB-портов. Выберите порт прибора вручную.")
        return asdict(SerialSettings(port=candidates[0]["port"]))

    @staticmethod
    def _reply(port, command):
        port.write(command.encode("ascii") + b"\r")
        raw = port.read_until(expected=b">", size=2048)
        if raw == b">":
            raw += port.read_until(expected=b">", size=2047)
        text = raw.decode("ascii", errors="replace")
        return [line for prefix in text.split(">") for item in prefix.splitlines()
                if (line := item.strip()) and line.casefold() != command.casefold()]

    def open(self, settings):
        with self._lock:
            if self._port is not None:
                raise ValueError("Соединение уже открыто.")
            if not settings.port or settings.port not in {item["port"] for item in self.ports()}:
                raise ValueError("Выберите доступный последовательный порт.")
            port = self.serial_factory(port=settings.port, baudrate=settings.baudrate, bytesize=settings.bytesize,
                                       parity=settings.parity, stopbits=settings.stopbits, timeout=1.5,
                                       write_timeout=1.5, xonxoff=settings.flow == "xonxoff",
                                       rtscts=settings.flow == "rtscts", dsrdtr=settings.flow == "dsrdtr")
            try:
                port.reset_input_buffer()
                if not any(line.casefold() == "ok." for line in self._reply(port, "connect")):
                    raise ValueError("Прибор не ответил «ok.» на connect. Проверьте порт и параметры.")
                models = self._reply(port, "gettype")
                versions = self._reply(port, "getsoftver")
                model = next((line for line in models if re.fullmatch(r"[A-Z0-9][A-Z0-9. /_-]{0,39}", line, re.I)
                              and line not in {"Invalid Command.", "Bad Argument"}), None)
                version = next((line for line in versions if re.fullmatch(r"[vV]?\d+(?:\.\d+){1,4}", line)), None)
                profile = "PE-5300VI V5300" if model == "PE-5300VI" and version == "V1.0.16" else "unknown"
                self._identification = {"port": settings.port, "model": model, "version": version, "profile": profile}
                self._port = port
                return self._identification.copy()
            except BaseException:
                port.close()
                raise

    def status(self):
        with self._lock:
            return self._identification.copy() if self._identification else None

    def close(self):
        with self._lock:
            if self._port is not None:
                port = self._port
                self._port = self._identification = None
                try:
                    port.write(b"quit\r")
                finally:
                    port.close()
