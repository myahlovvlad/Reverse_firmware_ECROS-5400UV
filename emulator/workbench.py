"""Serve the ECROS-5300VI photometry and LCD workbench on the local interface."""

import argparse
from dataclasses import asdict
from functools import partial
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import math
from pathlib import Path
from urllib.parse import urlsplit

from .board import BoardSession
from .photometry import Calibration, Capture, fit_calibration, measure
from .measurement_log import extract_first_stable_capture
from .serial_link import InstrumentConnection, SerialSettings


ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "workbench"
FRAME = ROOT / "traces/v5300_lcd/frame.json"


class WorkbenchHandler(SimpleHTTPRequestHandler):
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".mjs": "text/javascript"}
    instrument = InstrumentConnection()

    def json_reply(self, value, status=HTTPStatus.OK):
        response = json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(response)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(response)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/api/serial":
            try:
                self.json_reply({"ports": self.instrument.ports(), "connected": self.instrument.status()})
            except ImportError:
                self.json_reply({"error": "Для подключения установите pyserial."}, HTTPStatus.SERVICE_UNAVAILABLE)
            return
        if path == "/api/lcd":
            try:
                self.json_reply(json.loads(FRAME.read_text(encoding="ascii")))
            except FileNotFoundError:
                self.json_reply({"error": "Снимите кадр командой python emulator/capture_lcd.py"}, HTTPStatus.NOT_FOUND)
            return
        super().do_GET()

    def do_POST(self):
        endpoint = urlsplit(self.path).path
        serial_endpoints = {"/api/serial/detect", "/api/serial/open", "/api/serial/close"}
        local_endpoints = serial_endpoints | {"/api/board"}
        if endpoint not in {"/api/measure", "/api/fit", "/api/capture", "/api/log"} | local_endpoints:
            self.json_reply({"error": "Unknown endpoint"}, HTTPStatus.NOT_FOUND)
            return
        if endpoint in local_endpoints:
            host = f"127.0.0.1:{self.server.server_port}"
            if (self.headers.get("Host") != host or self.headers.get("Origin") not in {None, f"http://{host}"}
                    or self.headers.get_content_type() != "application/json"):
                self.json_reply({"error": "Операция доступна из локальной панели."}, HTTPStatus.FORBIDDEN)
                return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= (512 if endpoint == "/api/board" else 1_000_000):
                raise ValueError("Invalid request size")
            data = json.loads(self.rfile.read(length))
            if endpoint == "/api/board":
                result = self.server.board.act(data["action"], data.get("value"))
            elif endpoint == "/api/capture":
                result = asdict(Capture.from_csv(data["csv"], data["source"]))
            elif endpoint == "/api/log":
                result = extract_first_stable_capture(data["log"])
            elif endpoint == "/api/serial/detect":
                result = self.instrument.detect()
            elif endpoint == "/api/serial/open":
                result = self.instrument.open(SerialSettings(**data))
            elif endpoint == "/api/serial/close":
                self.instrument.close()
                result = {"closed": True}
            elif endpoint == "/api/fit":
                curve, r2 = fit_calibration(data["points"], data["mode"], data["unit"], data.get("wavelength_nm"))
                result = {"curve": asdict(curve), "r2": r2}
            else:
                capture, curve = Capture(**data["capture"]), Calibration(**data["curve"])
                result = asdict(measure(capture, curve))
                dark = result["dark_counts"]
                reference = result["reference_counts"] - dark
                samples = [-math.log10((counts - dark) / reference) for counts in capture.sample if counts > dark]
                concentrations = [curve.concentration(value) for value in samples]
                if len(samples) == len(capture.sample) and all(math.isfinite(value) for value in concentrations):
                    result["series"] = [{"absorbance": value, "concentration": concentration}
                                        for value, concentration in zip(samples[:3], concentrations[:3])]
                    result["concentration_average"] = math.fsum(concentrations) / len(concentrations)
            self.json_reply(result)
        except (ValueError, KeyError, TypeError, ArithmeticError, AttributeError, OSError, ImportError) as error:
            self.json_reply({"error": str(error)}, HTTPStatus.BAD_REQUEST)
        except RuntimeError as error:
            self.json_reply({"error": str(error)}, HTTPStatus.SERVICE_UNAVAILABLE)


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--port", type=int, default=8030)
    options = args.parse_args()
    handler = partial(WorkbenchHandler, directory=str(STATIC))
    with ThreadingHTTPServer(("127.0.0.1", options.port), handler) as server:
        server.board = BoardSession()
        print(f"http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.board.close()
            WorkbenchHandler.instrument.close()


if __name__ == "__main__":
    main()
