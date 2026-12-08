"""Drive the original V5300 on the Renode board through its virtual peripherals."""

import hashlib
from .renode_monitor import RenodeMonitor, checked_frame, evidence, renode_console
from .run_v5300 import IMAGE, IMAGE_SHA256, ROOT


BOARD_SCRIPT = "emulator/configs/v5300_board.resc"
KEYS = frozenset({"mode", "up", "down", "enter"})
ERRORS = (
    "There was an error executing command",
    "Errors during compilation or loading",
    "Fatal error",
    "V5300_HARDFAULT_HANDLER",
)


def verify_image():
    if hashlib.sha256(IMAGE.read_bytes()).hexdigest() != IMAGE_SHA256:
        raise ValueError("Unexpected SHA-256 for the original V5300 v1.0.16 HEX.")


class BoardSession(RenodeMonitor):
    """Keep one Renode machine running between panel actions."""

    errors = ERRORS

    def _start(self):
        verify_image()
        self._connect()
        log = self._send(f"include @{BOARD_SCRIPT}", timeout=90)
        if "V5300_REACHED_MAIN_LOOP" not in log:
            raise RuntimeError("The original firmware did not reach its main loop.\n" + log[-2000:])

    def act(self, action="frame", value=None):
        if action == "key" and isinstance(value, str) and value in KEYS:
            commands = f'v5300_key "{value}"'
        elif action == "adc" and type(value) is int and 0 <= value <= 65535:
            commands = f'v5300_adc "{value}"; emulation RunFor "0.5"'
        elif action == "cli" and isinstance(value, str) and 1 <= len(value) <= 31 and all(
            32 <= ord(char) <= 126 for char in value
        ):
            wire = (value + "\r").encode("ascii").hex()
            command = value.split(" ", 1)[0]
            duration = {"resetdark": "4", "rezero": "2", "ge": "5", "quit": "0.8"}.get(command, "0.4")
            commands = f'v5300_wire "{wire}" "{duration}"'
        elif action == "tick":
            commands = 'emulation RunFor "0.2"'
        elif action in {"frame", "reset"}:
            commands = ""
        else:
            raise ValueError("Expected a front-panel key, a 16-bit ADC count or a printable ASCII CLI command.")

        with self._lock:
            if action == "reset":
                self._stop()
            try:
                if self._process is None:
                    self._start()
                log = self._send((commands + "; " if commands else "") + 'v5300_state "panel"')
                frames = evidence(log, "V5300 LCD ")
                if len(frames) != 1:
                    raise RuntimeError("Renode did not return one LCD frame.\n" + log[-2000:])
                return {"frame": checked_frame(frames[0]),
                        "exchanges": evidence(log, "V5300 CLI ") + evidence(log, "V5300 KEY ")}
            except (OSError, RuntimeError, ValueError):
                self._stop()
                raise
