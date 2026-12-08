"""Verify the F103 application in Renode at the CDC transport boundary."""

import argparse
from pathlib import Path
import subprocess

from .board import ERRORS, checked_frame, evidence, renode_console
from .run_v5300 import ROOT
from .verify_board import require, write_json


TRACE = ROOT / "emulator/traces/v5300_f103"
SCRIPT = "emulator/configs/v5300_f103_verify.resc"
REFERENCE = {
    "A": "fe3268352d38b964e4ff7588367961500522e2225fc94c4d5253ce2344d5dd6f",
    "F0": "9af2dde0061a6427f80d28bc1028adbd6f455d9c216f61f8577f3ae7068bc47a",
    "F1": "19e17dbd243fcf6a5bf62f4417c4dfe9ad8628c2b57361dc62600b900cdf61eb",
    "remote": "dec368f7a2f356cd57ed17c80b9b8911a2676ccf6ad8a87dd2d4894b5968acbe",
    "measured_a": "e0c1a657c050938af774ea5e113ff6600905f9e7c131699c38a66e322e55335f",
    "measured_t": "a25bebc6dcc26cab02073386102537a10541371b172f61a866b6d0ae72d1c3b1",
    "measured_c": "8d25e493a79ce4ebb777d240f3c4b2b3dd86e40c52f86b396af01036056fd33c",
}


def verify(output):
    output.mkdir(parents=True, exist_ok=True)
    run = subprocess.run(renode_console(), input=f"include @{SCRIPT}\nquit\n", cwd=ROOT,
                         text=True, encoding="utf-8", errors="replace", stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, timeout=150)
    log_path = output / "renode.log"
    log_path.write_text(run.stdout, encoding="utf-8")
    require(run.returncode == 0 and not any(marker in run.stdout for marker in ERRORS),
            f"Renode reported an error. See {log_path}")

    frames = {frame["label"]: checked_frame(frame) for frame in evidence(run.stdout, "V5300 F103 LCD ")}
    require(all(frame["display_enabled"] and frame["pixels_on"] > 0 for frame in frames.values()),
            "The F103 did not render every requested screen.")
    require(len({frames[label]["frame_sha256"] for label in ("A", "T", "C", "F0", "F24", "F1")}) == 6,
            "Local mode and profile actions did not produce distinct screens.")
    require(frames["idle"]["frame_sha256"] == frames["remote"]["frame_sha256"]
            and frames["unplugged"]["frame_sha256"] == frames["A"]["frame_sha256"],
            "Idle or physical-link event did not produce the expected screen.")
    comparisons = {label: frames[label]["frame_sha256"] == reference for label, reference in REFERENCE.items()}
    require(all(comparisons.values()), f"F103 frame differs from the original fixture: {comparisons}")

    exchanges = evidence(run.stdout, "V5300 F103 EXCHANGE ")
    measurements = [item["tx"] for item in exchanges if item.get("key") == "enter"]
    standard = "wl=320\tT=100.0\tA=0.000\t"
    require(measurements == [standard + "\r\n"] * 2
            + [standard + "p=1\t#=0\ta=001.000000\tb=000.000000\tC=0.0000\r\n"],
            f"Unexpected Enter measurement rows: {measurements}")

    default = "wl=320\tm=1.0000\tk=0.0000\tP=1.0000\tL=10\tAmax=0.000\tn=1"
    saved = default.replace("wl=320\tm=1.0000", "wl=546\tm=2.5000")
    expected = (
        "ok.", "PE-5300VI", "V1.0.16", "curve=7\t" + default, "OK", "OK", "OK", "OK",
        "ok.", "curve=7\t" + saved, "", "ok.", "curve=7\t" + saved, "curve=8\t" + default,
        "10\r\n20\r\n40\r\n80\r\n160\r\n320\r\n640\r\n1280\r\n",
        "32000\r\n1\r\n", "16128\r\n16128\r\n16128\r\n", "",
    )
    replies = [item for item in exchanges if "command" in item]
    require(len(replies) == len(expected), f"Unexpected number of replies in {log_path}")
    for reply, response in zip(replies, expected):
        require(reply["tx"] == reply["command"] + "\r\n" + response + "\r\n>",
                f"Unexpected reply: {reply}")
    write_json(output / "verification.json", {"transport": "CDC byte-stream and link event fixture",
               "original_frame_matches": comparisons, "frames": frames, "exchanges": exchanges})
    print(f"PASS: {len(frames)} LCD frames, {len(replies)} commands, 3 local outputs, "
          f"EEPROM reset and CDC link loss. Evidence: {output}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=TRACE)
    options = parser.parse_args()
    try:
        verify(options.output)
    except (OSError, KeyError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f"F103 verification: {error}\n")


if __name__ == "__main__":
    main()
