"""Create an LCD-bitmap IDE project with original ECROS-5400UV trace frames."""

import argparse
import base64
from collections import defaultdict
import json
from pathlib import Path

from .uv5400 import ROOT, checked_frame


TRACES = ROOT / "emulator" / "traces"
PROJECT = ROOT / "ECROS-5400_FSM_RU_v3"
LAYER = "renode-photometry"
BLANK_DONE = "RN.BLANK.DONE"
A = "uv5400_photometry_units"
E = "uv5400_photometry_e_run"
PROBE = "uv5400_single_photometry"
GAIN = "uv5400_photometry_energy"
MODES = "uv5400_modes_replay"
MEASUREMENTS = "uv5400_quantitative_kinetics"
MULTI = "uv5400_multi_capture"

# Each link states which archive screen can be compared to the original.
REFERENCES = {
    "MAINMNU_SEL_PHOT": (A, "menu", 3),
    "PHOT_A_MAIN_PREZERO": (A, "a-before", 5),
    "PHOT_T_MAIN_PREZERO": (E, "t-ready", 5),
    "PHOT_E_MAIN_PREZERO": (E, "energy-ready", 5),
    "PHOT_A_MAIN_ZERO_PROC": (A, "a-zero-request", 5),
    "PHOT_T_MAIN_ZERO_PROC": (E, "t-zero-request", 5),
    "PHOT_E_MAIN_ZERO_PROC": (E, "e-zero-request", 5),
    "PHOT_A_MAIN_ZERO_DONE": (A, "a-zero-after", 5),
    "PHOT_T_MAIN_ZERO_DONE": (E, "t-zero-after", 5),
    "PHOT_E_MAIN_ZERO_DONE": (E, "e-zero-after", 5),
    "PHOT_PAR_MODE": (PROBE, "direct-key-18", 9),
    "PHOT_PAR_MODE_E_IN_GAIN": (E, "gain-changed", 10),
    "PHOT_PAR_MODE_E_IN_GAIN_OK": (E, "gain-enter", 10),
    "PHOT_IN_WL_IN": (PROBE, "single-wavelength", 12),
    "PHOT_A_MEAS_N1_FXD": (A, "a-start-stop", 6),
    "PHOT_T_MEAS_N1_FXD": (E, "t-measure", 6),
    "PHOT_E_MEAS_N1_FXD": (E, "e-measure", 6),
    "PHOT_SAVE_RES_YES": (E, "save-prompt", 15),
    "PHOT_PRNT_YES": (E, "print-prompt", 7),
    "QUANT_CRV_MAIN": (MODES, "quantitative", 18),
    "QUANT_SMODE_CRV_NEW_IN": (MEASUREMENTS, "quantitative-wavelength-input", 33),
    "QUANT_SMODE_CRV_NEW_STD_NUM_QUANTITY": (MODES, "quantitative-number-standards", 21),
    "QUANT_SMODE_CRV_NEW_GRAPH_A_F_C": (MEASUREMENTS, "quantitative-curve-result", 24),
    "MUTLIWAVELENGTH_PAR_NUMBER_WL_IN_WL": (MULTI, "multi-lambda-1-input", 14),
    "KIN_PAR_TIME": (MEASUREMENTS, "kinetic-time", 54),
    "KIN_MEAS_RES_GRAPHICS_A_F_T": (MEASUREMENTS, "kinetic-result", 48),
    "SET_DARK_MAIN": (MODES, "settings-dark", 66),
    "SET_DARKCURR_MEASUR_PROC": (MODES, "settings-dark-refresh", 66),
    "SET_DARKCURR_MEASURED": (MODES, "settings-dark-settled", 66),
    "SET_DATA_TIME": (MODES, "settings-clock", 65),
    "SET_CAL_PROC": (MODES, "settings-calibration", 67),
    "SET_ABOUT_SYS_N191": (MODES, "settings-version", 82),
}


class TraceIndex:
    def __init__(self):
        self.runs = {}

    def get(self, reference):
        run, label, screen = reference
        if run not in self.runs:
            frames = json.loads((TRACES / run / "frames.json").read_text(encoding="utf-8"))
            self.runs[run] = {frame["label"]: checked_frame(frame) for frame in frames}
            if len(self.runs[run]) != len(frames):
                raise ValueError(f"Duplicate Renode frame label: {run}")
        frame = self.runs[run][label]
        if frame["screen"] != screen or not frame["display_enabled"] or not frame["pixels_on"]:
            raise ValueError(f"Unexpected LCD frame: {run}/{label}")
        return frame


def bitmap(key, reference, frame, *, visible, z_index):
    run, label, screen = reference
    return {
        "type": "bitmap", "id": key, "name": f"Renode · ID {screen} · {label}",
        "x": 0, "y": 0, "width": 128, "height": 64,
        "bytes": list(base64.b64decode(frame["data_base64"])),
        "zIndex": z_index, "visible": visible, "locked": True, "source": "fsm-lcd-import",
    }


def add_references(project, trace):
    for screen_id, reference in REFERENCES.items():
        screen = project["screens"][screen_id]
        frame = trace.get(reference)
        top = max((obj["zIndex"] for obj in screen["objects"]), default=-1)
        screen["objects"].append(bitmap(f"{screen_id}-renode", reference, frame,
                                        visible=False, z_index=top + 1))
        run, label, state = reference
        note = (f"Renode · ID {state} · {run}/{label}.png · "
                f"SHA-256 {frame['frame_sha256']}")
        screen["description"] = "\n".join(filter(None, (screen.get("description"), note)))


def add_glossary(project, document):
    contract = project.setdefault("uxContract", {"version": 1})
    entries = contract.setdefault("terminology", [])
    matches = defaultdict(list)
    for entry in document["entries"]:
        preferred = {"en": entry["en"], "ru": entry["ru"]}
        key = f"ecros5400.{entry['key']}"
        entries.append({"intent": key, "preferredLabels": preferred, "description":
                        " · ".join(filter(None, (entry["source"], entry.get("note"))))})
        if "hex_en" in entry:
            matches[entry["hex_en"], entry["hex_ru"]].append(key)
    linked = 0
    for screen in project["screens"].values():
        for obj in screen["objects"]:
            if obj["type"] != "text" or obj.get("globalTextKey"):
                continue
            keys = matches[obj["text"].get("en"), obj["text"].get("ru")]
            if len(keys) == 1:
                obj["globalTextKey"] = keys[0]
                linked += 1
    return linked


class Photometry:
    def __init__(self, project, trace, stamp):
        self.project = project
        self.trace = trace
        self.stamp = stamp
        self.fsm = project["fsm"]
        self.buttons = {button["fsmEventId"]: button["id"]
                        for button in project["controlPanel"]["elements"].values()
                        if button["type"] == "button" and button.get("fsmEventId")}
        self.fsm["layers"][LAYER] = {"id": LAYER, "name": "Renode · Фотометрия", "color": "#2563eb"}
        self.fsm["layerOrder"].append(LAYER)
        self.fsm.setdefault("visibilityPresets", {})[LAYER] = {
            "id": LAYER, "name": "Renode · Фотометрия", "layerIds": [LAYER],
        }
        self.fsm["events"][BLANK_DONE] = {
            "id": BLANK_DONE, "name": "Обнуление завершено", "scope": "global", "sourceStateId": None,
        }
        self.fsm["eventOrder"].append(BLANK_DONE)

    def state(self, name, title, reference, x, y):
        key = f"RN_{name}"
        frame = self.trace.get(reference)
        run, label, screen = reference
        description = f"Исходный HEX · LCD ID {screen} · {run}/{label}.png"
        self.project["screens"][key] = {
            "id": key, "name": title, "description": description, "tags": ["Renode", "LCD128x64"],
            "width": 128, "height": 64, "selectedObjectIds": [],
            "createdAt": self.stamp, "updatedAt": self.stamp, "legacyScreenId": None,
            "objects": [bitmap(f"{key}-lcd", reference, frame, visible=True, z_index=0)],
        }
        self.project["screenOrder"].append(key)
        self.fsm["states"][key] = {
            "id": key, "runtimeId": None, "legacyIds": [], "title": title, "subsystem": LAYER,
            "stateType": "process", "origin": "Renode original HEX", "screenId": key,
            "initial": False, "terminal": False,
        }
        self.fsm["stateOrder"].append(key)
        self.fsm["graphLayout"][key] = {"x": x, "y": y, "z": 0}
        return key

    def edge(self, source, event, target):
        key = f"rn-{source}-{event}-{target}"
        button = self.buttons.get(event)
        if button:
            allowed = self.project["controlPanel"]["elements"][button].get("allowedStates")
            if allowed and source not in allowed:
                allowed.append(source)
        self.fsm["transitions"][key] = {
            "id": key, "from": source, "to": target, "kind": "navigation",
            "condition": None, "source": "Renode: original ECROS-5400UV HEX",
            "backendProcessId": None,
            "trigger": {"eventId": event, "mechanism": "button" if button else "timer",
                        "buttonId": button, "timerMs": None if button else 4000, "fact": None},
        }
        self.fsm["transitionOrder"].append(key)
        return ({"type": "button", "buttonId": button, "expectedStateId": target} if button
                else {"type": "event", "eventId": event, "expectedStateId": target})

    def series(self, prefix, unit, ready, frames, y):
        blank = self.state(f"{prefix}_BLANK", f"{unit} · Обнуление", frames[0], 1280, y)
        zeroed = self.state(f"{prefix}_ZEROED", f"{unit} · Ноль готов", frames[1], 1520, y)
        armed = self.state(f"{prefix}_TABLE", f"{unit} · Таблица", frames[2], 1760, y)
        result = self.state(f"{prefix}_RESULT", f"{unit} · Результат", frames[3], 2000, y)
        return result, [
            self.edge(ready, "UI.ZERO", blank), self.edge(blank, BLANK_DONE, zeroed),
            self.edge(zeroed, "UI.OK", armed), self.edge(armed, "UI.RUN", result),
        ]

    def build(self):
        main = self.state("MAIN", "Renode · Главное меню", (A, "menu", 3), 0, 0)
        a = self.state("A_READY", "A · Фотометрия", (A, "a-before", 5), 240, 0)
        mode = self.state("MODE_A", "Величина · A", (PROBE, "direct-key-18", 9), 480, 0)
        select_t = self.state("SELECT_T", "Курсор · %T", (PROBE, "parameters-choice-down", 9), 720, 0)
        select_e = self.state("SELECT_E", "Курсор · E", (GAIN, "energy-selected", 9), 960, 0)
        mode_t = self.state("MODE_T", "Подтверждено · %T", (PROBE, "parameters-choice-confirm", 9), 720, 200)
        t = self.state("T_READY", "%T · Фотометрия", (E, "t-ready", 5), 1040, 200)
        gain = self.state("GAIN1", "E · Усиление 1", (E, "energy-choice", 10), 960, 400)
        gain2 = self.state("GAIN2", "E · Усиление 2", (E, "gain-changed", 10), 1200, 400)
        apply = self.state("GAIN_APPLIED", "E · Усиление применено", (E, "gain-enter", 10), 1440, 400)
        mode_e = self.state("MODE_E", "Подтверждено · E", (E, "gain-back", 9), 1680, 400)
        energy = self.state("E_READY", "E · Фотометрия", (E, "energy-ready", 5), 1040, 600)
        enter = self.edge(main, "UI.OK", a)
        params = self.edge(a, "UI.PAR", mode)
        choose_t = self.edge(mode, "UI.DOWN", select_t)
        self.edge(mode, "UI.OK", mode)
        leave_mode = self.edge(mode, "UI.ESC", a)
        a_result, a_steps = self.series("A", "A", a, [
            (A, "a-zero-request", 5), (A, "a-zero-after", 5),
            (A, "a-enter", 6), (A, "a-start-stop", 6),
        ], -200)
        t_result, t_steps = self.series("T", "%T", t, [
            (E, "t-zero-request", 5), (E, "t-zero-after", 5),
            (E, "t-measure-armed", 6), (E, "t-measure", 6),
        ], 200)
        e_result, e_steps = self.series("E", "E", energy, [
            (E, "e-zero-request", 5), (E, "e-zero-after", 5),
            (E, "e-measure-armed", 6), (E, "e-measure", 6),
        ], 600)
        save = self.state("SAVE", "A · Подтверждение сохранения", (A, "back-a-0", 15), 2240, -200)
        print_prompt = self.state("PRINT", "E · Подтверждение печати", (E, "print-prompt", 7), 2240, 600)
        return [
            ("a", "A · обнуление, измерение, диалог сохранения",
             [enter, params, leave_mode, *a_steps, self.edge(a_result, "UI.ESC", save)], save),
            ("t", "%T · выбор, обнуление и измерение",
             [enter, params, choose_t, self.edge(select_t, "UI.OK", mode_t),
              self.edge(mode_t, "UI.ESC", t), *t_steps], t_result),
            ("e", "E · выбор усиления, измерение, диалог печати",
             [enter, params, choose_t, self.edge(select_t, "UI.DOWN", select_e),
              self.edge(select_e, "UI.OK", gain), self.edge(gain, "UI.UP", gain2),
              self.edge(gain2, "UI.OK", apply), self.edge(apply, "UI.ESC", mode_e),
              self.edge(mode_e, "UI.ESC", energy), *e_steps,
              self.edge(e_result, "UI.PRN", print_prompt)], print_prompt),
        ]


def integrate(source, glossary):
    project = source["project"]
    if (source.get("kind"), source.get("version"), project["meta"]["modelId"],
        project["display"]["width"], project["display"]["height"]) != (
            "lcd-bitmap-project", 6, "ECROS-5400UV", 128, 64,
        ):
        raise ValueError("Expected an ECROS-5400UV LCD-bitmap IDE schema 6 project")
    if LAYER in project["fsm"]["layers"]:
        raise ValueError("Use the original authoring project as the input")
    trace = TraceIndex()
    add_references(project, trace)
    linked = add_glossary(project, glossary)
    model = Photometry(project, trace, source["savedAt"])
    scenarios = [
        {"id": f"renode-photometry-{key}", "title": f"Renode · {title}",
         "initialStateId": "RN_MAIN", "steps": steps, "expectedFinalStateId": final,
         "expectNoBlockedSteps": True}
        for key, title, steps, final in model.build()
    ]
    project["uxContract"].setdefault("scenarios", []).extend(scenarios)
    project["meta"]["id"] += "-renode"
    project["meta"]["name"] = "ECROS-5400UV · макеты и эталоны Renode"
    return linked, scenarios


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    source = json.loads(args.base.read_text(encoding="utf-8-sig"))
    glossary = json.loads((PROJECT / "glossary.json").read_text(encoding="utf-8"))
    linked, scenarios = integrate(source, glossary)
    with args.output.open("x", encoding="utf-8") as file:
        json.dump(source, file, ensure_ascii=False, separators=(",", ":"))
        file.write("\n")
    print(f"{len(REFERENCES)} reference screens, {linked} linked text objects, {len(scenarios)} IDE scenarios")


if __name__ == "__main__":
    main()
