"""Verify the original V5300 end to end and record UART, LCD and FSM evidence."""

import argparse
import json
from pathlib import Path
import subprocess

from .board import ERRORS, checked_frame, evidence, renode_console, verify_image
from .export_board_lcd import portable_project
from .run_v5300 import IMAGE_SHA256, ROOT


TRACE = ROOT / "emulator/traces/v5300_board"
SCENARIO = "emulator/configs/v5300_board_verify.resc"
MODES = {
    "A": (1, 0, None), "T": (2, 0, None), "C": (3, 0, None),
    "F_PROFILE": (4, 0, None), "F_CODE_TENS": (4, 1, 9), "F_CODE_UNITS": (4, 1, 10),
    "REMOTE": (5, 0, None),
}
COMMANDS = (
    "connect", "quit", "rezero", "getdark", "resetdark", "ge", "sa", "ga", "gettype", "getsoftver",
    "help", "company", "getslit", "getsample", "boot", "getslip", "ud", "getsn", "setsn",
)
# The labels refer to frames captured immediately before and after each stimulus.
TRANSITIONS = (
    ("BOOT", "reset_complete", "A", None, "boot"),
    ("A", "cli:connect", "REMOTE", "boot", "remote"),
    ("REMOTE", "key:mode", "REMOTE", "remote", "remote_mode"),
    ("REMOTE", "cli:quit", "A", "remote_mode", "local_again"),
    ("A", "key:mode", "T", "local_again", "mode_t"),
    ("T", "key:mode", "C", "mode_t", "mode_c"),
    ("C", "key:mode", "F_PROFILE", "mode_c", "mode_f"),
    ("F_PROFILE", "key:up", "F_PROFILE", "mode_f", "profile_24"),
    ("F_PROFILE", "key:down", "F_PROFILE", "profile_24", "profile_0"),
    ("F_PROFILE", "key:down", "F_PROFILE", "profile_0", "profile_1"),
    ("F_PROFILE", "key:enter", "F_CODE_TENS", "profile_1", "code_tens"),
    ("F_CODE_TENS", "key:enter", "F_CODE_UNITS", "code_tens", "code_units"),
    ("F_CODE_UNITS", "key:enter [code 00, profile 1]", "F_PROFILE", "code_units", "code_00"),
    ("F_PROFILE", "key:mode", "A", "code_00", "mode_a"),
    ("A", "reset", "A", "mode_a", "warm_boot"),
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def verify_trace(log):
    for marker in ("RESET", "APPLICATION", "MAIN_LOOP"):
        require(f"V5300_REACHED_{marker}" in log, f"Missing boot marker: {marker}")
    require(not any(marker in log for marker in ERRORS), "Renode reported a command or CPU error.")

    replies = evidence(log, "V5300 CLI ")
    keys = evidence(log, "V5300 KEY ")
    dark = [10, 20, 40, 80, 160, 320, 640, 1280]
    expected = [
        ("gettype", ""), ("636f6e", "con"), ("6e6563740d0a", "nect\r\nok.\r\n>"),
        ("connect", ""), ("gettype", "PE-5300VI\r\n>"), ("getsoftver", "V1.0.16\r\n>"),
        ("resetdark", dark), ("getdark", dark), ("rezero", [32000, 1]), ("ge 3", [16128] * 3),
        ("quit", "\r\n>"),
        ("company", "Ecros Group\r\n>"), ("help", "Command List:\r\n" + "\r\n".join(COMMANDS) + "\r\n>"),
        ("connect", "ok.\r\n>"), ("sa 3", "\r\n>"), ("ga", [3]),
        ("getslit", "4\r\n>"), ("getslip", "4\r\n>"), ("getsample", "0\r\n>"),
        ("boot", "Not Supported! Please Power Off!\r\n>"), ("ud", "Not Supported!\r\n>"),
        ("getsn", "SN26040011024\r\n>"),
        ("setsn SN00000000001", "Invalid Command.\r\n>"),
        ("getsn", "SN26040011024\r\n>"), ("736574736e20", "setsn "),
        ("534e30303030303030303030310d", "SN00000000001\r\n\r\n>"),
        ("getsn", "SN00000000001\r\n>"), ("quit", "\r\n>"),
    ]
    require(len(replies) == len(expected), "Unexpected number of USART exchanges.")
    for exchange, (label, response) in zip(replies, expected):
        if "rx_hex" in exchange:
            count = len(bytes.fromhex(label))
            tx = response
        else:
            count = len(label) + 1
            if isinstance(response, list):
                response = "".join(f"{value}\r\n" for value in response) + "\r\n>"
            tx = label + "\r\n" + response
            if label.startswith("setsn "):
                tx = label[:16] + tx
        require(exchange.get("rx_hex", exchange.get("command")) == label, f"Unexpected request: {exchange}")
        require(exchange["dma_bytes"] == count and exchange["idle_events"] == 1, f"Invalid RX evidence: {exchange}")
        require(exchange["dma_half_events"] == int(count >= 16), f"Invalid DMA half-transfer evidence: {exchange}")
        require(exchange["tx"] == tx, f"Unexpected original USART response: {exchange}")
    entered = [record["tx"] for record in keys if record["key"] == "enter"]
    require(len(entered) == 6 and all(item.startswith("wl=320\tT=") for item in entered[:3])
            and "\tC=" in entered[2] and not any(entered[3:]), "Unexpected Enter key UART behavior.")

    frames = {record["label"]: checked_frame(record) for record in evidence(log, "V5300 LCD ")}
    for frame in frames.values():
        require(frame["display_enabled"] and frame["pixels_on"] > 0 and frame["matches_firmware_buffer"],
                f"LCD controller and framebuffer disagree at {frame['label']}.")
    require(frames["local_again"]["adc_last_sample"] == 16128
            and frames["local_again"]["adc_conversions_read"] > frames["remote"]["adc_conversions_read"],
            "The original did not read the sample from AD7705.")
    require(frames["remote"]["frame_sha256"] == frames["remote_mode"]["frame_sha256"],
            "Mode key changed the LCD in a remote session.")
    require([frames[label]["profile_slot"] for label in ("mode_f", "profile_24", "profile_0", "profile_1")] ==
            [0, 24, 0, 1], "Unexpected profile navigation.")
    require(frames["boot"]["config_flash_erases"] == frames["warm_boot"]["config_flash_erases"] == 1
            and frames["boot"]["config_flash_words"] == frames["warm_boot"]["config_flash_words"] == 220,
            "Unexpected configuration page programming or loss on virtual reset.")
    require(frames["warm_boot"]["frame_sha256"] == frames["boot"]["frame_sha256"],
            "Warm boot did not reproduce the startup LCD frame.")

    transitions = []
    for source, event, target, before, after in TRANSITIONS:
        for state, label in ((source, before), (target, after)):
            if label is None:
                continue
            frame = frames[label]
            mode, phase, cursor = MODES[state]
            require(frame["mode_id"] == mode and frame["remote"] == (state == "REMOTE")
                    and (mode != 4 or frame["ui_phase"] == phase)
                    and (cursor is None or frame["cursor_column"] == cursor),
                    f"{label} does not match FSM state {state}.")
        transition = {"from": source, "event": event, "to": target, "before": before, "after": after}
        if event in {"key:up", "key:down"}:
            transition["slot_before"] = frames[before]["profile_slot"]
            transition["slot_after"] = frames[after]["profile_slot"]
        transitions.append(transition)

    return frames, replies, keys, transitions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=TRACE)
    options = parser.parse_args()
    options.output.mkdir(parents=True, exist_ok=True)
    log_path = options.output / "renode.log"
    try:
        verify_image()
        # Send Monitor input through a pipe, preserving Renode's string quoting on Windows.
        completed = subprocess.run(
            renode_console(), input=f"include @{SCENARIO}\nquit\n", cwd=ROOT, timeout=180,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
        )
        log_path.write_text(completed.stdout, encoding="utf-8")
        require(completed.returncode == 0, f"Renode exited with status {completed.returncode}.")
        frames, uart, keys, transitions = verify_trace(completed.stdout)
        verify_image()
        write_json(options.output / "frames.json", frames)
        write_json(options.output / "exchanges.json", {"uart": uart, "keys": keys})
        write_json(options.output / "fsm.json", {
            "firmware_sha256": IMAGE_SHA256, "scenario": SCENARIO, "initial_state": "BOOT",
            "states": {"BOOT": {}, **{
                state: {"mode_id": mode, "ui_phase": phase if mode == 4 else None, "cursor_column": cursor}
                for state, (mode, phase, cursor) in MODES.items()
            }},
            "transitions": transitions,
        })
        write_json(options.output / "v5300.lcdproj", portable_project(frames, transitions))
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        parser.exit(1, f"Board verification failed: {error}\nLog: {log_path}\n")
    print(f"Verified {len(uart)} USART bursts for {len(COMMANDS)} commands, "
          f"{len(keys)} key presses, {len(frames)} LCD frames and "
          f"{len(transitions)} FSM transitions. Evidence: {options.output}")


if __name__ == "__main__":
    main()
