"""Verify the V5300 timeout patch using the real USART/DMA and LCD board model."""
import argparse
import base64
import json
from pathlib import Path
import subprocess

from emulator.board import BOARD_SCRIPT, ERRORS, checked_frame, evidence, renode_console, verify_image
from emulator.run_v5300 import IMAGE, ROOT, monitor_path
from emulator.verify_board import SCENARIO, require, verify_trace
from tools.disassemble_stm32 import read_bytes, read_hex
from .build import DEFAULT_OUTPUT, build


ORIGINAL_IMAGE = "sysbus LoadHEX @source_firmware/V5300.v1.0.16.hex"
SESSIONS = (
    'v5300_state "before_connect"',
    'v5300_cli "connect"',
    'v5300_state "connected"',
    'emulation RunFor "9"',
    'v5300_state "short_silence"',
    'v5300_cli "gettype"',
    'emulation RunFor "8"',
    'v5300_state "renewed"',
    'v5300_wire "6765" "2.6"',
    'v5300_state "unplugged"',
    'v5300_cli "connect"',
    'v5300_state "reconnected"',
    'v5300_cli "quit" "0.8"',
    'v5300_state "quit"',
)
CURVES = (
    'v5300_cli "curve-get 1"',
    'v5300_cli "connect"',
    'v5300_cli "curve-get 1"',
    'v5300_cli "curve-get 2"',
    'v5300_cli "curve-set 0 m 1"',
    'v5300_cli "curve-set 1 p 1.5000"',
    'v5300_cli "curve-set 1 n 10"',
    'v5300_cli "curve-set 1 m 1000.0000"',
    'v5300_cli "curve-set 1 wl 546"',
    'v5300_cli "curve-set 1 m 2.5000"',
    'v5300_cli "curve-set 1 k -0.1250"',
    'v5300_cli "curve-set 1 l 12"',
    'v5300_cli "curve-set 1 p 3.0000"',
    'v5300_cli "curve-set 1 amax 2.100"',
    'v5300_cli "curve-set 1 n 3"',
    'v5300_cli "curve-set 2 m 2"',
    'v5300_cli "curve-get 1"',
    'v5300_state "before_save"',
    'v5300_cli "curve-save 1"',
    'v5300_state "after_save"',
    'v5300_cli "curve-set 1 m 99"',
    "machine Reset",
    "v5300_release_keys",
    'emulation RunFor "4"',
    'v5300_cli "connect"',
    'v5300_cli "curve-get 1"',
    'v5300_cli "curve-get 2"',
    'v5300_cli "quit" "0.8"',
    'v5300_key "mode" "0.06" "0.24"',
    'v5300_key "mode" "0.06" "0.24"',
    'v5300_key "mode" "0.06" "0.24"',
    'v5300_key "down" "0.06" "0.24"',
    'v5300_state "updated_profile_1"',
)


def _run(script, output):
    log_path = output / f"{script.stem}.log"
    result = subprocess.run(
        renode_console(), cwd=ROOT, input=f"include {monitor_path(script)}\nquit\n",
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
        errors="replace", timeout=240,
    )
    log_path.write_text(result.stdout, encoding="utf-8")
    require(result.returncode == 0 and "V5300_REACHED_MAIN_LOOP" in result.stdout
            and not any(error in result.stdout for error in ERRORS),
            f"Renode did not complete successfully. See {log_path}")
    return result.stdout


def _frames(log):
    return {entry["label"]: checked_frame(entry) for entry in evidence(log, "V5300 LCD ")}


def _raw(frame):
    return base64.b64decode(frame["data_base64"])


def _bitmaps_match_except_soft_sign(before, after):
    original = _raw(before)
    expected = bytearray(original)
    memory, _, _ = read_hex(IMAGE.read_bytes())
    glyph = read_bytes(memory, 0x08008834 + 14 * 0x3B, 14)
    for row, mask in enumerate(glyph, start=24):
        for column in range(8):
            if mask & (0x80 >> column):
                expected[(row // 8) * 128 + 34 + column] |= 1 << (row % 8)
    return expected != original and expected == _raw(after)


def _check_curves(log, previous_profile):
    replies = evidence(log, "V5300 CLI ")
    default = "curve={}\twl=320\tm=1.0000\tk=0.0000\tP=1.0000\tL=10\tAmax=0.000\tn=1"
    updated = "curve=1\twl=546\tm=2.5000\tk=-0.1250\tP=3.0000\tL=12\tAmax=2.100\tn=3"
    commands = [line.split('"')[1] for line in CURVES if line.startswith("v5300_cli")]
    expected = ["Disconnected", "ok.", default.format(1), default.format(2),
                *(["Bad Argument"] * 4), *(["OK"] * 7), "Curve Pending", updated, "OK",
                "OK", "ok.", updated, default.format(2), ""]
    require(len(replies) == len(expected), "Wrong number of calibration exchanges.")
    for reply, command, response in zip(replies, commands, expected):
        require(reply["command"] == command and reply["tx"] == f"{command}\r\n{response}\r\n>",
                f"Unexpected response for {command}: {reply}")
    frames = _frames(log)
    require(frames["before_save"]["config_flash_erases"] + 1 == frames["after_save"]["config_flash_erases"]
            and frames["before_save"]["config_flash_words"] + 220 == frames["after_save"]["config_flash_words"],
            "Curve save did not use the original config-page writer.")
    changed = frames["updated_profile_1"]
    require(changed["mode_id"] == 4 and changed["profile_slot"] == 1
            and changed["matches_firmware_buffer"] and _raw(changed) != _raw(previous_profile),
            "Original mode F did not display updated profile 1 after reset.")
    return replies, frames


def verify(output):
    image = build(output, idle_timeout=True)
    default_image = build(output)
    output = image.parent
    verify_image()
    platform = (ROOT / BOARD_SCRIPT).read_text(encoding="utf-8")
    original = output / "original_idle.resc"
    original.write_text(platform + '\nv5300_state "boot"\nv5300_cli "connect"\n'
                        'v5300_state "remote"\nemulation RunFor "11"\nv5300_state "still_remote"\n',
                        encoding="utf-8")
    baseline = _frames(_run(original, output))
    require(baseline["remote"]["remote"] and baseline["still_remote"]["remote"],
            "The original session did not reproduce the reported failure.")

    compatibility = (ROOT / SCENARIO).read_text(encoding="utf-8").splitlines()[1:]
    patched = output / "patched_session.resc"
    patched.write_text(platform.replace(ORIGINAL_IMAGE, f"sysbus LoadHEX {monitor_path(image)}")
                       + "\n" + "\n".join(compatibility)
                       + '\necho "SESSION_TIMEOUT_TEST"\n' + "\n".join(SESSIONS)
                       + '\necho "CURVE_TEST"\n' + "\n".join(CURVES) + "\n",
                       encoding="utf-8")
    compat_log, marker, session_log = _run(patched, output).partition("SESSION_TIMEOUT_TEST\n")
    require(marker, "Renode did not reach the UART timeout test.")
    session_log, marker, curve_log = session_log.partition("CURVE_TEST\n")
    require(marker, "Renode did not reach the curve test.")
    compatibility_frames, legacy_uart, _, _ = verify_trace(compat_log)
    frames = _frames(session_log)
    replies = evidence(session_log, "V5300 CLI ")

    expected_cells = {
        "before_connect": 1, "connected": 5, "short_silence": 5, "renewed": 5,
        "unplugged": 1, "reconnected": 5, "quit": 1,
    }
    for label, mode in expected_cells.items():
        frame = frames[label]
        require(frame["mode_id"] == mode and frame["remote"] == (mode == 5)
                and frame["display_enabled"] and frame["matches_firmware_buffer"],
                f"Unexpected LCD/session state at {label}: {frame}")

    expected_replies = ("connect\r\nok.\r\n>", "gettype\r\nPE-5300VI\r\n>", "ge",
                        "connect\r\nok.\r\n>", "quit\r\n\r\n>")
    require(tuple(entry["tx"] for entry in replies) == expected_replies,
            f"Unexpected responses, timeout output or stale partial command: {replies}")
    require(_raw(baseline["boot"]) == _raw(compatibility_frames["boot"]), "The patch changed the boot LCD.")
    require(_bitmaps_match_except_soft_sign(baseline["remote"], frames["connected"]),
            "The remote LCD changed outside the stock soft-sign glyph location.")
    require(_raw(frames["unplugged"]) == _raw(frames["quit"]), "Timeout and quit LCD states differ.")
    curve_replies, curve_frames = _check_curves(curve_log, compatibility_frames["profile_1"])

    persistent = output / "patched_persistent.resc"
    persistent.write_text(platform.replace(ORIGINAL_IMAGE, f"sysbus LoadHEX {monitor_path(default_image)}")
                          + '\nv5300_cli "connect"\nemulation RunFor "11"\n'
                            'v5300_state "still_remote"\nv5300_cli "quit" "0.8"\n'
                            'v5300_state "local_again"\necho "CURVE_TEST"\n' + "\n".join(CURVES) + "\n",
                          encoding="utf-8")
    persistent_log = _run(persistent, output)
    persistent_frames = _frames(persistent_log)
    require(persistent_frames["still_remote"]["remote"] and not persistent_frames["local_again"]["remote"],
            "The default patch must preserve idle sessions and support quit.")
    _, marker, persistent_curves = persistent_log.partition("CURVE_TEST\n")
    require(marker, "The default patch did not reach the curve tests.")
    _check_curves(persistent_curves, compatibility_frames["profile_1"])

    evidence_path = output / "verification.json"
    evidence_path.write_text(json.dumps({
        "original_stayed_remote_after_11s": baseline["still_remote"]["remote"],
        "timeout_frames": frames,
        "timeout_uart": replies,
        "legacy_uart_exchanges": len(legacy_uart),
        "legacy_lcd_checkpoints": len(compatibility_frames),
        "curve_uart": curve_replies,
        "curve_frames": curve_frames,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    verify_image()
    print(f"PASS: original reproduces the problem, corrected LCD glyph, timeout, activity renewal, "
          f"reconnect and quit. {len(legacy_uart)} legacy and {len(curve_replies)} curve USART exchanges. "
          f"Evidence: {evidence_path}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    try:
        verify(args.output)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f"V5300 UART session patch: {error}\n")


if __name__ == "__main__":
    main()
