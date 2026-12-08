"""Generate separate English, Russian and redesigned editable LCD-bitmap projects."""

import argparse
from copy import deepcopy
from itertools import groupby
import json
from pathlib import Path

from .uv5400 import ROOT
from .uv5400_ide_project import TraceIndex
from .uv5400_ru_complete import DICTIONARY, read_logo


OUTPUT = ROOT / "ECROS-5400_FSM_RU_v3"
NAMES = {"en": "Renode_EN", "ru": "Renode_RUS", "modified": "modify_RUS"}


def text(identifier, x, y, en, ru, *, language, font="1"):
    return {"id": identifier, "type": "text", "x": x, "y": y,
            "fontVariant": font, "pendingTranslation": False,
            "text": {"en": en, "ru": ru}, "displayLanguage": language,
            "visible": True, "locked": False, "source": "user", "zIndex": 0}


def rule(identifier, x0, y, x1):
    return {"id": identifier, "type": "line", "x0": x0, "y0": y, "x1": x1, "y1": y,
            "visible": True, "locked": False, "source": "user", "zIndex": 0}


def replay_objects(screen_id, language):
    entries = []
    rules = []
    if screen_id.startswith("RN_MAIN"):
        selected = {"RN_MAIN": 0, "RN_MAIN_QUANT": 1, "RN_MAIN_KINETIC": 2, "RN_MAIN_SETTINGS": 3}[screen_id]
        entries = [(0, 0, "12:01", "12:01"), (68, 0, "01/01/2000", "01/01/2000")]
        for i, (en, ru) in enumerate((
            ("Photometric", "Фотометрия"), ("Quantitative", "Колич. анализ"),
            ("Kinetic", "Кинетика"), ("Setup", "Настройки"),
        )):
            marker = "> " if i == selected else "  "
            entries.append((0, 13 + i * 12, marker + en, marker + ru))
        rules = [(0, 11, 127)]
    elif screen_id == "RN_QUANT":
        entries = [(0, 0, "Quantitative", "Колич. анализ"),
                   (0, 13, "> Standard Curve", "> Градуировка"),
                   (0, 25, "  Coefficient", "  Коэффициенты"),
                   (0, 37, "  Unit", "  Единицы"), (92, 37, "μg/L", "мкг/л"),
                   (0, 49, "  Cuvette", "  Кювета"), (107, 49, "10", "10")]
        rules = [(0, 11, 127)]
    elif screen_id == "RN_KINETIC":
        entries = [(0, 0, "656.1 nm", "656.1 нм"), (78, 0, "0.000 A", "0.000 A"),
                   (0, 13, "2.000", "2.000"), (23, 30, "A", "A"),
                   (0, 47, "-1.000", "-1.000"), (39, 55, "0", "0"), (112, 55, "20", "20")]
        rules = [(40, 10, 127), (40, 52, 127)]
    elif screen_id == "RN_SETTINGS":
        entries = [(0, 0, "Setup", "Настройки"),
                   (0, 13, "> D2 Lamp", "> D2-лампа"), (103, 13, "ON", "вкл"),
                   (0, 25, "  W Lamp", "  W-лампа"), (103, 25, "ON", "вкл"),
                   (0, 37, "  Date & Time", "  Дата и время"),
                   (0, 49, "  Dark Current", "  Темновой ток")]
        rules = [(0, 11, 127)]
    elif screen_id in ("RN_WL_SINGLE", "RN_WL_MULTI"):
        single = screen_id == "RN_WL_SINGLE"
        single_marker, multi_marker = ("> ", "  ") if single else ("  ", "> ")
        entries = [(0, 0, "Photometric Mode", "Режим фотометрии"),
                   (0, 13, single_marker + "Single-λ", single_marker + "Одна λ"),
                   (0, 25, multi_marker + "Multi-λ", multi_marker + "Несколько λ")]
        rules = [(0, 11, 127)]
    elif screen_id == "RN_WL_LIST":
        entries = [(0, 0, "Multi-λ", "Несколько λ")]
        entries.extend((0, 13 + i * 12, f"{marker}λ{i + 1}   656.1 nm",
                        f"{marker}λ{i + 1}   656.1 нм")
                       for i, marker in enumerate(("> ", "  ", "  ", "  ")))
        rules = [(0, 11, 127)]
    elif screen_id.startswith(("RN_MODE_", "RN_SELECT_")):
        entries = [(0, 0, "Photometric Set", "Величина")]
        selected = {"RN_MODE_A": 0, "RN_SELECT_T": 1, "RN_SELECT_E": 2,
                    "RN_MODE_T": 1, "RN_MODE_E": 2}[screen_id]
        for i, (en, ru) in enumerate((("A", "A"), ("%T", "%T"), ("Energy", "Энергия"))):
            caret = "> " if i == selected else "  "
            entries.append((2, 15 + i * 13, caret + en, caret + ru))
        rules = [(0, 11, 127)]
    elif screen_id.startswith("RN_GAIN"):
        gain = "1" if screen_id == "RN_GAIN1" else "2"
        entries = [(0, 0, "Gain", "Усиление"), (3, 16, f"Gain    {gain}", f"Усиление  {gain}"),
                   (3, 31, "Energy  30000", "Энергия  30000")]
        rules = [(0, 11, 127)]
    elif screen_id in ("RN_SAVE", "RN_PRINT"):
        en, ru = ("Save?", "Сохранить?") if screen_id == "RN_SAVE" else ("Print Data", "Распечатать")
        entries = [(0, 0, en, ru), (3, 16, "> Yes", "> Да"), (3, 30, "  No", "  Нет")]
        rules = [(0, 11, 127)]
    else:
        unit = {"A": "A", "T": "%T", "E": "E"}[screen_id.split("_")[1]]
        readout = {"A": "0.000", "%T": "0.0", "E": "30000"}[unit]
        if screen_id.endswith(("_TABLE", "_RESULT")):
            entries = [(0, 0, "656.1 nm", "656.1 нм"), (0, 14, "No.", "Ном"),
                       (44, 14, "λ", "λ"), (91, 14, unit, unit)]
            if screen_id.endswith("_RESULT"):
                entries += [(0, 28, "1", "1"), (44, 28, "656.1", "656.1"),
                            (91, 28, readout, readout)]
            rules = [(0, 11, 127), (0, 25, 127)]
        else:
            entries = [(0, 0, "Photometric", "Фотометрия"), (30, 18, "656.1 nm", "656.1 нм"),
                       (28, 40, f"{readout} {unit}", f"{readout} {unit}")]
            if screen_id.endswith("_BLANK"):
                entries.append((89, 0, "BLANK", "НОЛЬ"))
            rules = [(0, 11, 127)]
    objects = [text(f"{screen_id}-text-{i}", x, y, en, ru, language=language)
               for i, (x, y, en, ru) in enumerate(entries)] + [
        rule(f"{screen_id}-rule-{i}", x0, y, x1) for i, (x0, y, x1) in enumerate(rules)
    ]
    if screen_id == "RN_KINETIC":
        objects.extend({**rule(f"kinetic-axis-{x}", x, 10, x), "y1": 52} for x in (40, 127))
    return objects


def add_boot_screen(project, language):
    template = project["screens"]["RN_MAIN"]
    key = "BOOT_LOGO"
    if language == "en":
        objects = [text("boot-welcome", 40, 27, "WELCOME", "", language=language)]
    else:
        pixels = read_logo(DICTIONARY.with_name("logo_ecros_lcd.png"))
        objects = []
        for y in range(64):
            for on, group in groupby(range(128), lambda x: pixels[y * 16 + x // 8] & (0x80 >> (x % 8)) != 0):
                if on:
                    x0, *rest = group
                    objects.append(rule(f"logo-{y}-{x0}", x0, y, rest[-1] if rest else x0))
    project["screens"][key] = {
        **template, "id": key, "name": "Welcome" if language == "en" else "Заставка ЭКРОСХИМ",
        "description": "LCD ID 0", "legacyScreenId": None, "objects": objects,
    }
    project["screenOrder"].insert(0, key)


def add_model_scenarios(project):
    quantitative = tuple(
        f"QUANT_SMODE_CRV_NEW_ST_{standard}_PAR_{parallel}_MEAS"
        for parallel in (1, 2, 3) for standard in (1, 2, 3, 4)
    )
    for name, title, states in (
        ("parallel-a", "Макет · фотометрия A, три параллели",
         ("PHOT_A_MEAS_N1_FXD", "PHOT_A_MEAS_N2_FXD", "PHOT_A_MEAS_N3_FXD")),
        ("parallel-t", "Макет · фотометрия %T, три параллели",
         ("PHOT_T_MEAS_N1_FXD", "PHOT_T_MEAS_N2_FXD", "PHOT_T_MEAS_N3_FXD")),
        ("parallel-e", "Макет · фотометрия E, три параллели",
         ("PHOT_E_MEAS_N1_FXD", "PHOT_E_MEAS_N2_FXD", "PHOT_E_MEAS_N3_FXD")),
        ("parallel-q", "Макет · количественный анализ, третья параллель",
         quantitative[:-1]),
        ("multi-menu", "Макет · отдельный многоволновой режим",
         ("MAINMNU_SEL_MW", "MUTLIWAVELENGTH_PAR_MODE")),
    ):
        for before, after in zip(states, states[1:]):
            if not any(edge["from"] == before and edge["to"] == after and
                       edge["trigger"]["eventId"] == "UI.OK" for edge in project["fsm"]["transitions"].values()):
                raise ValueError(f"Missing authoring transition: {before} -> {after}")
        project["uxContract"]["scenarios"].append({
            "id": name, "title": title, "initialStateId": states[0],
            "steps": [{"type": "button", "buttonId": "button-21", "expectedStateId": state}
                      for state in states[1:]],
            "expectedFinalStateId": states[-1], "expectNoBlockedSteps": True,
        })


def add_menu_routes(project, language):
    trace = TraceIndex()
    fsm = project["fsm"]
    screens = project["screens"]
    buttons = {button.get("fsmEventId"): button for button in project["controlPanel"]["elements"].values()
               if button["type"] == "button"}
    source = "uv5400_sections"
    groups = (
        ("QUANT", "Quantitative", "Колич. анализ", (source, "after-quantitative", 3),
         (source, "quantitative", 18)),
        ("KINETIC", "Kinetic", "Кинетика", ("uv5400_modes_replay", "settings-back-0", 3),
         (source, "kinetic", 48)),
        ("SETTINGS", "Setup", "Настройки", (source, "after-settings", 3),
         (source, "settings", 62)),
    )

    def add_state(key, title, reference, x, y, selection):
        frame = trace.get(reference)
        if frame["selection"] != selection:
            raise ValueError(f"Unexpected menu selection for {key}")
        run, label, lcd_id = reference
        screens[key] = {
            **screens["RN_MAIN"], "id": key, "name": title,
            "description": f"LCD ID {lcd_id} · {run}/{label}.png · SHA-256 {frame['frame_sha256']}",
        }
        project["screenOrder"].append(key)
        fsm["states"][key] = {**fsm["states"]["RN_MAIN"], "id": key, "title": title, "screenId": key}
        fsm["stateOrder"].append(key)
        fsm["graphLayout"][key] = {"x": x, "y": y, "z": 0}

    def edge(start, event, end):
        button = buttons[event]
        allowed = button.get("allowedStates")
        if allowed and start not in allowed:
            allowed.append(start)
        key = f"rn-{start}-{event}-{end}"
        if key not in fsm["transitions"]:
            fsm["transitions"][key] = {
                "id": key, "from": start, "to": end, "kind": "navigation", "condition": None,
                "source": "Renode: original ECROS-5400UV HEX", "backendProcessId": None,
                "trigger": {"eventId": event, "mechanism": "button", "buttonId": button["id"],
                            "timerMs": None, "fact": None},
            }
            fsm["transitionOrder"].append(key)
        return {"type": "button", "buttonId": button["id"], "expectedStateId": end}

    previous = "RN_MAIN"
    down_steps = []
    for index, (suffix, en, ru, selector, destination) in enumerate(groups, 1):
        title = en if language == "en" else ru
        selected, opened = f"RN_MAIN_{suffix}", f"RN_{suffix}"
        add_state(selected, f"Renode · {title}", selector, -250 * index, 0, index)
        add_state(opened, title, destination, -250 * index, 220, 0)
        down_steps.append(edge(previous, "UI.DOWN", selected))
        edge(selected, "UI.UP", previous)
        enter = edge(selected, "UI.OK", opened)
        leave = edge(opened, "UI.ESC", selected)
        project["uxContract"]["scenarios"].append({
            "id": f"renode-menu-{suffix.lower()}", "title": title, "initialStateId": "RN_MAIN",
            "steps": [*down_steps, enter, leave], "expectedFinalStateId": selected,
            "expectNoBlockedSteps": True,
        })
        previous = selected

    mode = "uv5400_modes_replay"
    title = "Multiple wavelengths" if language == "en" else "Несколько длин волн"
    add_state("RN_WL_SINGLE", "λ", (mode, "multi-mode", 11), 240, -420, 0)
    add_state("RN_WL_MULTI", title, (mode, "kinetics-back-0", 11), 490, -420, 1)
    add_state("RN_WL_LIST", title, (mode, "multi-wavelength-list", 13), 740, -420, 0)
    steps = [
        edge("RN_MAIN", "UI.OK", "RN_A_READY"),
        edge("RN_A_READY", "UI.WL", "RN_WL_SINGLE"),
        edge("RN_WL_SINGLE", "UI.DOWN", "RN_WL_MULTI"),
        edge("RN_WL_MULTI", "UI.OK", "RN_WL_LIST"),
        edge("RN_WL_LIST", "UI.ESC", "RN_WL_MULTI"),
        edge("RN_WL_MULTI", "UI.ESC", "RN_A_READY"),
    ]
    edge("RN_WL_MULTI", "UI.UP", "RN_WL_SINGLE")
    edge("RN_WL_SINGLE", "UI.ESC", "RN_A_READY")
    project["uxContract"]["scenarios"].append({
        "id": "renode-photometry-multi-menu", "title": title, "initialStateId": "RN_MAIN",
        "steps": steps, "expectedFinalStateId": "RN_A_READY", "expectNoBlockedSteps": True,
    })


def variant(source, dictionary, mode):
    result = deepcopy(source)
    project = result["project"]
    language = "en" if mode == "en" else "ru"
    result["language"] = language
    project["authoringLanguage"] = language
    project["meta"]["id"] += "-" + NAMES[mode]
    project["meta"]["name"] = "ECROS-5400UV-" + NAMES[mode]
    project["meta"]["description"] = {
        "en": "Editable stock English preview. The verified menu and photometry paths are available in Runtime. "
              "Other FSM screens are archived drafts.",
        "ru": "Редактируемый предпросмотр штатной русской прошивки. Проверенные сценарии меню и фотометрии "
              "доступны в рабочей области «Выполнение». Остальные экраны содержат архивные макеты.",
        "modified": "Редактируемый макет новой логики. Сценарии параллельных измерений и отдельного "
                    "многоволнового режима доступны в рабочей области «Выполнение».",
    }[mode]
    add_menu_routes(project, language)
    labels = {row["en"]: row for row in dictionary["strings"] if row["en"]}
    localized = {f"ecros5400.hex-{row['id']:03d}": row["ru"] for row in dictionary["strings"]}
    for term in project["uxContract"]["terminology"]:
        if term["intent"] in localized:
            term["preferredLabels"]["ru"] = localized[term["intent"]]
    for key, screen in project["screens"].items():
        if key.startswith("RN_"):
            screen["objects"] = replay_objects(key, language)
        else:
            screen["objects"] = [obj for obj in screen["objects"]
                                 if obj["type"] != "bitmap" or not obj["id"].endswith("-renode")]
        for obj in screen["objects"]:
            if obj["type"] == "text":
                obj["displayLanguage"] = language
                entry = labels.get(obj["text"].get("en"))
                if entry is not None:
                    obj["globalTextKey"] = f"ecros5400.hex-{entry['id']:03d}"
                    if language == "ru":
                        obj["text"]["ru"] = entry["ru"]
    add_boot_screen(project, language)
    if mode == "modified":
        add_model_scenarios(project)
    else:
        for state in project["fsm"]["states"].values():
            state["initial"] = state["id"] == "RN_MAIN"
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, default=OUTPUT / "ECROS-5400UV-Renode.lcdproj")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    source = json.loads(args.base.read_text(encoding="utf-8-sig"))
    dictionary = json.loads(DICTIONARY.read_text(encoding="utf-8"))
    for mode, suffix in NAMES.items():
        result = variant(source, dictionary, mode)
        path = args.output / f"ECROS-5400UV-{suffix}.lcdproj"
        with path.open("x", encoding="utf-8") as file:
            json.dump(result, file, ensure_ascii=False, separators=(",", ":"))
            file.write("\n")
        print(path.name, len(result["project"]["screens"]))


if __name__ == "__main__":
    main()
