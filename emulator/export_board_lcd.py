"""Export Renode evidence in the portable LCD-bitmap-IDE 1.0 project format."""

import base64
from datetime import datetime, timezone


TITLES = {
    "BOOT": "Запуск", "A": "A · Оптическая плотность", "T": "T · Пропускание",
    "C": "C · Концентрация", "REMOTE": "Связь с ПК",
    "F_CODE_TENS": "F · Первая цифра кода", "F_CODE_UNITS": "F · Вторая цифра кода",
}


def portable_project(frames, evidence, timestamp=None):
    now = timestamp or datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    representatives = {"BOOT": None}

    def screen_id(state, label):
        if label is None:
            return state
        if state == "F_PROFILE":
            state = f"F_PROFILE_{frames[label]['profile_slot']}"
        representatives.setdefault(state, label)
        return state

    transitions = []
    labels = {"mode": "Режим", "up": "▲", "down": "▼", "enter": "Ввод"}
    for index, edge in enumerate(evidence, start=1):
        event = edge["event"]
        mechanism, separator, action = event.partition(":")
        condition = None
        if mechanism == "key":
            action, _, guard = action.partition(" [")
            condition = "Код 00, профиль №1" if guard else None
        transitions.append({
            "id": f"renode-{index:02}",
            "from": screen_id(edge["from"], edge["before"]),
            "to": screen_id(edge["to"], edge["after"]),
            "trigger": labels.get(action, action) if separator else {
                "reset_complete": "Загрузка завершена", "reset": "Перезапуск"
            }[event],
            "kind": {"key": "button", "cli": "cli"}.get(mechanism, "system"),
            "condition": condition,
            "source": f"Renode: {edge['before'] or 'reset'} → {edge['after']}",
            "cliCommands": [action] if mechanism == "cli" else [],
        })

    screens, states = [], []
    for state, label in representatives.items():
        title = TITLES.get(state) or f"F · Профиль №{state.rsplit('_', 1)[-1]}"
        sources = [f"Renode LCD GPIO: {label} · {frames[label]['frame_sha256']}"] if label else []
        objects = []
        if label is not None:
            objects.append({
                "id": f"{state}-captured-bitmap", "type": "bitmap", "name": label,
                "x": 0, "y": 0, "width": 128, "height": 64,
                "bytes": list(base64.b64decode(frames[label]["data_base64"])),
                "zIndex": 0, "visible": True, "locked": False, "source": "fsm-lcd-import",
            })
        states.append({
            "id": state, "runtimeId": None, "legacyIds": [], "title": title,
            "subsystem": "ECROS-5300VI", "stateType": "screen", "origin": "Renode",
            "sourceLcd": sources, "initial": state == "BOOT", "final": False,
        })
        screens.append({
            "id": state, "name": title, "description": "\n".join(sources),
            "tags": ["Renode", "LCD128x64"], "createdAt": now, "updatedAt": now,
            "objects": objects, "transitions": [
                {"transitionId": edge["id"], "targetScreenId": edge["to"]}
                for edge in transitions if edge["from"] == state
            ],
        })

    return {
        "projectId": "ecros-5300vi-v5300-renode", "formatVersion": "1.0",
        "name": "ПЭ-5300ВИ · V5300 v1.0.16", "deviceModel": "ПЭ-5300ВИ",
        "firmwareVersion": "V1.0.16", "author": "", "createdAt": now, "updatedAt": now,
        "screens": screens, "stateMachine": {"states": states, "transitions": transitions},
        "fontData": None,
    }
