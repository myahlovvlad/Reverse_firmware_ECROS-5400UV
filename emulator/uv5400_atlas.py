"""Build the ECROS-5400UV LCD atlas from validated Renode frames."""

import argparse
import base64
from collections import defaultdict
from html import escape
import json
from pathlib import Path
import struct
from urllib.parse import quote

from .uv5400 import IMAGE_SHA256, ROOT, checked_frame
from .uv5400_localization import Catalogue, TABLE, TABLE_ROWS
from .uv5400_glossary import PREFERRED


TRACES = ROOT / "emulator" / "traces"
ATLAS = TRACES / "uv5400-screen-atlas.html"
ORIGINAL_RUNS = (
    "uv5400_menu_esc", "uv5400_sections", "uv5400_settings_and_multi",
    "uv5400_files_and_multi", "uv5400_photometry_units", "uv5400_photometry_e_run",
    "uv5400_modes_replay", "uv5400_quantitative_deep", "uv5400_multi_capture",
    "uv5400_quantitative_kinetics",
)
EDITED_RUNS = (
    "uv5400_localization/photometric-mode",
    "uv5400_ru_requested/settings-review",
    "uv5400_ru_requested/release/receipts",
)
STATE_CASES = 0x08017758
STATE_COUNT = 93


def descriptors(catalogue):
    def word(address):
        return struct.unpack("<I", catalogue.read(address, 4))[0]

    for state in range(STATE_COUNT):
        target = word(STATE_CASES + 4 * state) & ~1
        opcode = struct.unpack("<H", catalogue.read(target, 2))[0]
        if opcode >> 8 != 0x4b:
            raise ValueError(f"Unexpected descriptor implementation for state {state}")
        address = word(((target + 4) & ~3) + 4 * (opcode & 255))
        text_id = struct.unpack("<H", catalogue.read(address, 2))[0]
        title = PREFERRED.get(text_id, catalogue.rows.get(text_id, ("", "")))[1]
        if not title and text_id < TABLE_ROWS:
            pointer = word(TABLE + 16 * text_id)
            title = catalogue.string(pointer) if pointer else ""
        yield state, address, title


def art(run):
    folder = TRACES / run
    metadata = folder / "frames.json"
    if not metadata.exists():
        metadata = folder / "frame.json"
    if not metadata.exists():
        return
    document = json.loads(metadata.read_text(encoding="utf-8"))
    standalone = isinstance(document, dict)
    for frame in [document] if standalone else document:
        checked_frame(frame)
        if frame["display_enabled"] and frame["pixels_on"]:
            picture = folder / ("lcd.png" if standalone else frame["label"] + ".png")
            if not picture.is_file():
                if frame.get("expected_screen", frame["screen"]) not in (None, frame["screen"]):
                    continue
                raise ValueError(f"Missing atlas image: {picture}")
            yield frame, picture, metadata


def render(catalogue):
    groups = defaultdict(list)
    seen = set()
    states = set()
    for run in (*ORIGINAL_RUNS, *EDITED_RUNS):
        edited = run in EDITED_RUNS
        for frame, picture, metadata in art(run):
            state = frame["screen"]
            identity = state, frame["frame_sha256"], edited
            if identity in seen:
                continue
            seen.add(identity)
            if not edited:
                states.add(state)
            png = quote(picture.relative_to(TRACES).as_posix())
            pixels = base64.b64encode(picture.read_bytes()).decode("ascii")
            trace = quote(metadata.relative_to(TRACES).as_posix())
            source = "Изменённый HEX" if edited else "Исходный HEX"
            label = escape(frame["label"])
            groups[state].append(
                f'<figure><a href="{png}"><img width="256" height="128" loading="lazy"'
                f' src="data:image/png;base64,{pixels}" alt="{label}"></a><figcaption><code>{label}</code><br>'
                f'{source} · <a href="{trace}">Запись кадра</a></figcaption></figure>'
            )
    cards = []
    rows = []
    for state, address, title in descriptors(catalogue):
        title = escape(title) or "—"
        pictures = groups[state]
        link = f'<a href="#frame-{state}">{len(pictures)} кадр.</a>' if pictures else "Кадр предстоит снять"
        rows.append(
            f'<tr><td>{state}</td><td>{title}</td><td><code>0x{address:08X}</code></td>'
            f'<td>{link}</td></tr>'
        )
        if pictures:
            cards.append(
                f'<section id="frame-{state}"><h2>{state} · {title}</h2>'
                f'<div class="cards">{"".join(pictures)}</div></section>'
            )
    page = f"""<!doctype html>
<html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>ECROS-5400UV · Атлас LCD</title>
<style>
body{{max-width:90rem;margin:0 auto;padding:1.25rem;font:16px/1.5 system-ui;color:#172d40;background:#eef4f8}}
a{{color:#1b537c}} section{{margin-top:1.65rem}} h2{{font-size:1.12rem;margin-bottom:.5rem}}
.cards{{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,17rem),1fr));gap:.65rem}}
figure{{margin:0;padding:.65rem;background:white;border-radius:.45rem;border:1px solid #c5d5e1}}
img{{display:block;max-width:100%;height:auto;image-rendering:pixelated}} figcaption{{font-size:.84rem;overflow-wrap:anywhere}}
details{{margin-top:1rem}} summary{{cursor:pointer;font-weight:600}}
table{{border-collapse:collapse;margin-top:.55rem}} th,td{{padding:.25rem .55rem;text-align:left;border-bottom:1px solid #bfcfda}}
</style></head><body>
<h1>Атлас экранов ECROS-5400UV</h1>
<p>LCD 128×64 · {len(states)} ID с кадрами исходного HEX · {len(seen)} разных кадров</p>
<p><a href="../../ECROS-5400_FSM_RU_v3/scenarios.html">Сценарии</a> ·
<a href="../../ECROS-5400_FSM_RU_v3/glossary.html">Словарь RU/EN</a> ·
<a href="uv5400_ru_requested/release/receipts/index.html">Печать и CSV</a></p>
<p><a href="#frame-5">Фотометрия</a> · <a href="#frame-18">Количественный анализ</a> ·
<a href="#frame-13">Многоволновой режим</a> · <a href="#frame-48">Кинетика</a> ·
<a href="#frame-62">Настройки</a></p>
<details><summary>Исходный образ и виртуальная периферия</summary>
<p>Имя файла <code>UV5400V0.5.07_RTC.hex</code>. Экран «О системе» показывает <code>Soft Ver: V0.5.06</code>.
Показания получены с виртуальной периферией и тестовым АЦП.</p>
<p>SHA-256 <code>{IMAGE_SHA256}</code></p></details>
<details><summary>Реестр {STATE_COUNT} записей таблицы состояний</summary>
<table><thead><tr><th>ID</th><th>Заголовок</th><th>Дескриптор</th><th>Кадры</th></tr></thead>
<tbody>{"".join(rows)}</tbody></table></details>
{"".join(cards)}</body></html>
"""
    return page, len(states), len(seen)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    page, states, frames = render(Catalogue())
    if args.check:
        if ATLAS.read_text(encoding="utf-8") != page:
            raise SystemExit("Atlas needs regeneration")
    else:
        ATLAS.write_text(page, encoding="utf-8")
    print(f"{states} original LCD IDs, {frames} distinct frames")


if __name__ == "__main__":
    main()
