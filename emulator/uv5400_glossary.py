"""Build the bilingual ECROS-5400UV vocabulary from the HEX and the FSM archive."""

import argparse
import csv
from html import escape
from io import StringIO
import json

from .uv5400 import IMAGE_SHA256, ROOT
from .uv5400_localization import Catalogue


PROJECT = ROOT / "ECROS-5400_FSM_RU_v3"
BUTTONS = "Словарь_кнопок_панели.json"
FIRMWARE_SOURCE = "Таблица HEX"
PANEL_SOURCE = "Архив панели"
MODEL_SOURCE = "Двойник"
SOURCES = (FIRMWARE_SOURCE, PANEL_SOURCE, MODEL_SOURCE)

# Preferred wording is kept apart from the bytes already present in the image.
PREFERRED = {
    7: ("Wavelength calibration", "Калибровка λ"),
    11: ("Warm-up", "Прогрев"),
    12: ("Main menu", "Главное меню"),
    14: ("Photometry", "Фотометрия"),
    16: ("Measurement quantity", "Величина"),
    17: ("Photometry mode", "Режим фотометрии"),
    18: ("Single wavelength", "Одна λ"),
    19: ("Multiple wavelengths", "Несколько λ"),
    24: ("Wavelength entry", "Ввод длины волны"),
    25: ("Quantitative analysis", "Колич. анализ"),
    26: ("Calibration curve", "Градуировка"),
    27: ("New curve", "Новая градуировка"),
    30: ("Std. Curve Files", "Файлы градуировок"),
    32: ("Quantitative results", "Файлы колич. изм."),
    41: ("Kinetics", "Кинетика"),
    42: ("Kinetic settings", "Параметры кинетики"),
    43: ("Measurement quantity", "Величина"),
    46: ("Measurement time", "Время измерения"),
    47: ("Kinetic results", "Данные кинетики"),
    48: ("Kinetic files", "Файлы кинетики"),
    49: ("Settings", "Настройки"),
    56: ("File information", "Информация о файлах"),
    58: ("Backup files", "Резервные копии"),
    59: ("Configuration files", "Файлы настроек"),
    60: ("Restore defaults", "Сброс настроек"),
    62: ("About", "О системе"),
    71: ("Single/Double Beam", "Одно-/двух-лучевая схема"),
    105: ("Print results", "Печать результатов"),
    107: ("Save results?", "Сохранить результаты?"),
    110: ("Energy", "Энергия"),
    119: ("Warm-up", "Прогрев"),
    120: ("Any key to Skip", "Любая кнопка - пропуск"),
    128: ("Open file", "Открыть файл"),
    129: ("Number of standards (2–8)", "Число стандартов (2–8)"),
    134: ("A = K * c + B", "A = K * c + B"),
    136: ("Length (mm) =", "Длина (мм) ="),
    144: ("mmol/L", "ммоль/л"),
    151: ("Date: ", "Дата: "),
    154: ("Moving to wavelength…", "Установка λ…"),
    159: ("Export to USB", "Записать на USB"),
    169: ("BLANK", "НОЛЬ"),
    178: ("BLANK", "НОЛЬ"),
    181: ("MOVING", "УСТАНОВКА"),
}

NOTES = {
    18: "Один канал измерения по длине волны. Не путать с однолучевой оптической схемой.",
    32: "Тип сохранённого результата сверяется по маршруту открытия и содержимому файла.",
    108: "A · оптическая плотность.",
    109: "%T · коэффициент пропускания в процентах.",
    110: "На числовом экране оригинала отображается E.",
    120: "Русский слот исходного HEX показывает ESC. В Renode проверен пропуск также кнопкой ↓.",
    129: "Диапазон 2–8 указан в строке исходного HEX.",
    137: "Строка исходного HEX содержит диапазон 10–1200. Граничные значения проверяются отдельно.",
    144: "Исходные RU/EN различаются в тысячу раз по обозначению. Замена подписи требует проверки расчёта.",
    169: "Контекст холостой пробы. В фотометрии встречается также ID 178.",
}

MODEL_TERMS = (
    ("absorbance", "Absorbance", "Оптическая плотность", [108]),
    ("transmittance", "Transmittance", "Пропускание", [109]),
    ("energy", "Energy", "Энергия", [110]),
    ("replicate", "Replicate", "Параллельное измерение", []),
    ("blanking", "Blanking", "Обнуление по эталону", [169, 178]),
    ("sample", "Sample", "Проба", []),
    ("standard", "Calibration standard", "Стандартный образец", [129, 131]),
    ("interval", "Sampling interval", "Шаг измерений", []),
    ("internal", "Internal memory", "Внутренняя память", []),
    ("usb", "USB storage", "USB-накопитель", [159]),
    ("preview", "Print preview", "Предпросмотр печати", [105, 126]),
    ("terminal", "Virtual terminal", "Виртуальный терминал", [13, 121]),
    ("interrupted", "Measurement interrupted", "Измерение прервано", []),
    ("confirm-stop", "Press START/STOP to stop", "Для остановки нажмите СТАРТ/СТОП", []),
)


def glossary(catalogue):
    entries = []
    for text_id, (english, russian) in catalogue.rows.items():
        preferred_en, preferred_ru = PREFERRED.get(text_id, (english, russian))
        entries.append({
            "key": f"hex-{text_id:03}", "source": FIRMWARE_SOURCE, "text_ids": [text_id],
            "en": preferred_en, "ru": preferred_ru, "hex_en": english, "hex_ru": russian,
            "note": NOTES.get(text_id, ""),
        })
    for index, row in enumerate(json.loads((PROJECT / BUTTONS).read_text(encoding="utf-8-sig")), 1):
        entries.append({
            "key": f"key-{index:02}", "source": PANEL_SOURCE, "text_ids": [],
            "en": row["EN"], "ru": row["RU"],
        })
    entries.extend({
        "key": key, "source": MODEL_SOURCE, "text_ids": ids, "en": en, "ru": ru,
    } for key, en, ru, ids in MODEL_TERMS)
    ids = set(catalogue.rows)
    if not set(PREFERRED).union(NOTES) <= ids or any(set(row["text_ids"]) - ids for row in entries):
        raise ValueError("Glossary references an unknown firmware text ID")
    return {"schema": "ecros-5400uv-glossary-v1", "firmware_sha256": IMAGE_SHA256, "entries": entries}


def render_html(document):
    headings = "Источник", "ID в HEX", "English", "Русский", "Исходные строки EN / RU", "Примечание"
    header = "".join(f'<th scope="col">{escape(label)}</th>' for label in headings)
    rows = []
    for row in document["entries"]:
        ids = ", ".join(map(str, row["text_ids"]))
        original = f'{row["hex_en"]} / {row["hex_ru"]}' if "hex_en" in row else ""
        fields = row["source"], ids, row["en"], row["ru"], original, row.get("note", "")
        columns = "".join(f"<td>{escape(value)}</td>" for value in fields)
        rows.append(f'<tr id="{escape(row["key"])}" data-source="{escape(row["source"])}">{columns}</tr>')
    options = "".join(f'<option>{escape(source)}</option>' for source in SOURCES)
    return f"""<!doctype html>
<html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>ECROS-5400UV · Словарь RU/EN</title>
<style>
body{{max-width:90rem;margin:0 auto;padding:1.25rem;font:16px/1.5 system-ui;color:#172d40;background:#f2f6fa}}
a{{color:#1b537c}} input,select{{font:inherit;margin:.25rem;padding:.25rem}}
.scroll{{overflow:auto}} table{{width:100%;border-collapse:collapse;background:white}}
th,td{{border-bottom:1px solid #c9d8e2;text-align:left;padding:.45rem;vertical-align:top}}
th{{background:#e0eaf4}} td:nth-child(5){{white-space:pre-wrap}}
</style></head><body>
<h1>Словарь ECROS-5400UV · RU/EN</h1>
<p>Предлагаемые термины и исходные надписи связаны с ID строк в прошивке.
Строки с источником «Двойник» используются в сценариях. Их появление в оригинальном HEX проверяется отдельно.</p>
<p><a href="index.html">Проект FSM</a> · <a href="scenarios.html">Сценарии</a>
 · <a href="glossary.json" download>Скачать JSON</a> · <a href="glossary.csv" download>Скачать CSV</a></p>
<label>Термин или ID <input id="query" type="search"></label>
<label>Источник <select id="origin"><option value="">Все источники</option>{options}</select></label>
<span id="count" aria-live="polite">{len(rows)}</span>
<div class="scroll"><table><thead><tr>{header}</tr></thead><tbody>{''.join(rows)}</tbody></table></div>
<script>
const query = document.querySelector("#query");
const origin = document.querySelector("#origin");
const count = document.querySelector("#count");
const rows = [...document.querySelectorAll("tbody tr")];
function filter() {{
    const text = query.value.trim().toLocaleLowerCase();
    let visible = 0;
    for (const row of rows) {{
        const searchable = row.id + " " + row.textContent.toLocaleLowerCase();
        row.hidden = !searchable.includes(text)
            || (origin.value !== "" && row.dataset.source !== origin.value);
        if (!row.hidden) visible += 1;
    }}
    count.textContent = visible;
}}
query.addEventListener("input", filter);
origin.addEventListener("change", filter);
</script></body></html>
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    document = glossary(Catalogue())
    entries = document["entries"]
    stream = StringIO(newline="")
    fields = "key", "source", "text_ids", "en", "ru", "hex_en", "hex_ru", "note"
    writer = csv.DictWriter(stream, fieldnames=fields)
    writer.writeheader()
    writer.writerows({**row, "text_ids": " ".join(map(str, row["text_ids"]))} for row in entries)
    outputs = {
        "glossary.json": (json.dumps(document, ensure_ascii=False, indent=2) + "\n").encode("utf-8"),
        "glossary.csv": stream.getvalue().encode("utf-8-sig"),
        "glossary.html": render_html(document).encode("utf-8"),
    }
    for name, output in outputs.items():
        path = PROJECT / name
        if args.check:
            if path.read_bytes() != output:
                raise SystemExit(f"Needs regeneration: {path}")
        else:
            path.write_bytes(output)
    print(f"{len(entries)} entries")


if __name__ == "__main__":
    main()
