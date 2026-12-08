"""Run a local Renode monitor and validate its LCD frame records."""

import base64
from contextlib import suppress
import hashlib
import json
from pathlib import Path
from queue import Empty, Queue
import shutil
import subprocess
from threading import Lock, Thread
from time import monotonic


ROOT = Path(__file__).resolve().parents[1]


def renode_console():
    executable = shutil.which("renode")
    if not executable:
        raise ValueError("Renode is unavailable on PATH.")
    return [executable, "--disable-gui", "--console", "--plain"]


def prepare_config(path):
    if not path.exists():
        path.write_text(f"[general]\nhistory-path = {path.with_name('history')}\n", encoding="utf-8")


def evidence(log, prefix):
    return [json.loads(line[len(prefix):]) for line in log.splitlines() if line.startswith(prefix)]


def checked_frame(frame):
    raw = base64.b64decode(frame["data_base64"], validate=True)
    if (frame["width"], frame["height"], frame["packing"]) != (128, 64, "vertical-pages-lsb"):
        raise ValueError("Unexpected LCD format.")
    if (len(raw) != 1024 or hashlib.sha256(raw).hexdigest() != frame["frame_sha256"]
            or sum(value.bit_count() for value in raw) != frame["pixels_on"]):
        raise ValueError("Invalid LCD controller frame.")
    return frame


class RenodeMonitor:
    """Keep one Renode process open between monitor actions."""

    errors = ("There was an error executing command", "Errors during compilation or loading")
    completion_marker = "RENODE_ACTION_COMPLETE"

    def __init__(self, *, config=None):
        self._lock = Lock()
        self._process = None
        self._config = config

    def _read_output(self, process, output):
        try:
            for line in process.stdout:
                output.put(line.rstrip("\r\n"))
        finally:
            output.put(None)

    def _connect(self):
        self._output = Queue()
        command = renode_console()
        if self._config is not None:
            prepare_config(self._config)
            command.extend(("--config", str(self._config)))
        self._process = subprocess.Popen(
            command, cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        self._reader = Thread(target=self._read_output, args=(self._process, self._output), daemon=True)
        self._reader.start()

    def _send(self, command, timeout=60):
        marker = self.completion_marker
        self._process.stdin.write(f'{command}\necho "{marker}"\n')
        self._process.stdin.flush()
        deadline = monotonic() + timeout
        lines = []
        while True:
            try:
                line = self._output.get(timeout=max(0, deadline - monotonic()))
            except Empty as error:
                raise TimeoutError("Renode timed out.\n" + "\n".join(lines[-15:])) from error
            if line is None:
                raise RuntimeError("Renode closed.\n" + "\n".join(lines[-15:]))
            if line == marker:
                break
            lines.append(line)
        log = "\n".join(lines)
        if any(marker in log for marker in self.errors):
            raise RuntimeError(log[-2400:])
        return log

    def _stop(self):
        process, self._process = self._process, None
        if process is None:
            return
        try:
            if process.poll() is None:
                try:
                    process.stdin.write("quit\n")
                    process.stdin.flush()
                    process.wait(timeout=3)
                except (OSError, subprocess.TimeoutExpired):
                    process.kill()
                    process.wait(timeout=5)
        finally:
            self._reader.join(timeout=2)
            with suppress(OSError):
                process.stdin.close()
            process.stdout.close()

    def close(self):
        with self._lock:
            self._stop()
