"""Connection to an ECROS UART or a paired Bluetooth SPP serial port."""

from time import monotonic

from serial import Serial
from serial.tools.list_ports import comports

from .uv5400 import cli_line


class SerialCli:
    def __init__(self):
        self.port = None

    @staticmethod
    def devices():
        return [entry.device for entry in comports()]

    def close(self):
        if self.port is not None:
            self.port.close()
            self.port = None

    def exchange(self, device, command, *, timeout=20):
        payload = cli_line(command)
        if self.port is None or self.port.port != device:
            self.close()
            port = Serial(baudrate=115200, timeout=0.12, write_timeout=2)
            port.port = device
            port.dtr = False
            port.rts = False
            port.open()
            self.port = port
        try:
            self.port.write(payload)
            received = bytearray()
            deadline = monotonic() + timeout
            while monotonic() < deadline:
                received.extend(self.port.read(max(1, self.port.in_waiting)))
                if received.endswith(b">"):
                    break
        except OSError:
            self.close()
            raise
        return received.decode("ascii", errors="replace")
