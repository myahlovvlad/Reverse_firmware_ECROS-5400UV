"""Render an offline scenario review from the project catalogue."""

import argparse
from collections import Counter
from html import escape
import json
from pathlib import Path
from urllib.parse import quote


PROJECT = Path(__file__).resolve().parent
TRACES = PROJECT.parent / "emulator" / "traces"
PHASES = ("До", "В процессе", "Результат")


def archive_picture(reference, archive):
    matches = [path for path in archive if reference in (path.stem, path.stem.split(" ", 1)[0])]
    if len(matches) != 1:
        raise ValueError(f"Expected one archive image for {reference!r}: {matches}")
    path, = matches
    return path.relative_to(PROJECT).as_posix(), path.stem, "Архив проекта"


def renode_picture(reference):
    path = TRACES / reference
    if not path.is_file():
        raise ValueError(f"Missing Renode image: {reference}")
    frames = json.loads(path.with_name("frames.json").read_text(encoding="utf-8"))
    frame, = [frame for frame in frames if frame["label"] == path.stem]
    url = f"../emulator/traces/{reference}"
    return url, path.stem, f"Renode · LCD ID {frame['screen']}"


def figure(picture):
    url, title, source = picture
    url = quote(url)
    title = escape(title)
    return (f'<figure><a href="{url}" title="{title}">'
            f'<img src="{url}" alt="{title}" loading="lazy"></a>'
            f'<figcaption>{escape(source)}</figcaption></figure>')


def render_phase(name, phase, archive):
    pictures = [renode_picture(ref) for ref in phase["renode"]]
    pictures.extend(archive_picture(ref, archive) for ref in phase["archive"])
    if pictures:
        evidence = '<div class="pictures">' + "".join(map(figure, pictures)) + "</div>"
    elif phase.get("instant"):
        evidence = '<p class="state">Мгновенный переход</p>'
    else:
        evidence = '<p class="state">Кадр предстоит снять</p>'
    return f'<div class="phase"><h4>{name}</h4><p>{escape(phase["expect"])}</p>{evidence}</div>'


def render_details(scenario, archive):
    outcomes = scenario.get("outcome_frames", {})
    connections = scenario.get("connection_images", [])
    details = []
    if outcomes:
        entries = []
        for outcome, reference in outcomes.items():
            if outcome not in scenario["outcomes"]:
                raise ValueError(f"Unexpected outcome {outcome!r} for {scenario['id']}")
            if isinstance(reference, dict):
                picture = figure(renode_picture(reference["renode"]))
            elif reference:
                picture = figure(archive_picture(reference, archive))
            else:
                picture = "Кадр предстоит снять"
            entries.append(f"<li><strong>{escape(outcome.capitalize())}</strong> {picture}</li>")
        details.append('<h4>Кадры по исходам</h4><ul class="pictures">' + "".join(entries) + "</ul>")
    if connections:
        pictures = []
        for reference in connections:
            url, title, _ = archive_picture(reference, archive)
            pictures.append(figure((url, title, "Иллюстрация подключения")))
        details.append('<h4>Подключение</h4><div class="pictures">' + "".join(pictures) + "</div>")
    return "".join(details)


def render(document):
    modes = document["modes"]
    scenarios = document["scenarios"]
    ids = [scenario["id"] for scenario in scenarios]
    if len(set(ids)) != len(ids) or set(modes) != {scenario["mode"] for scenario in scenarios}:
        raise ValueError("Invalid scenario IDs or modes")
    if any(len(scenario["phases"]) != len(PHASES) for scenario in scenarios):
        raise ValueError("Every scenario must have three phases")

    archive = sorted((PROJECT / "images").rglob("*.png"))
    grouped = {mode: [] for mode in modes}
    for scenario in scenarios:
        phases = "".join(render_phase(name, phase, archive)
                         for name, phase in zip(PHASES, scenario["phases"], strict=True))
        outcomes = ", ".join(scenario["outcomes"])
        details = render_details(scenario, archive)
        grouped[scenario["mode"]].append(
            f'<article id="{escape(scenario["id"])}"><h3>{escape(scenario["title"])}</h3>'
            f'<p class="outcomes">{escape(scenario["id"])} · {escape(outcomes)}</p>'
            f'<div class="phases">{phases}</div>{details}</article>')
    sections = "".join(
        f'<section id="{mode}"><h2>{escape(title)}</h2>{"".join(grouped[mode])}</section>'
        for mode, title in modes.items())
    nav = "".join(f'<a href="#{mode}">{escape(title)}</a>' for mode, title in modes.items())
    return f"""<!doctype html>
<html lang="ru">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>ECROS-5400UV · Сценарии</title>
<style>
*{{box-sizing:border-box}} body{{max-width:1420px;margin:auto;padding:1rem 1.25rem 3rem;
font:16px/1.5 system-ui,sans-serif;color:#192f42;background:#eef3f7}}
h1,h2,h3,h4,p{{margin:.35rem 0 .6rem}} header{{margin-bottom:1.6rem}}
nav{{display:flex;flex-wrap:wrap;gap:.4rem 1rem;margin:.85rem 0}}
a{{color:#1b537c}} section{{margin:1.5rem 0 2rem}} article{{background:white;padding:1rem;
border:1px solid #c4d4df;border-radius:.5rem;margin:.75rem 0;scroll-margin:1rem}}
.outcomes,.state,figcaption{{font-size:.85rem;color:#425a6d}}
.phases{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:1rem;margin-top:.8rem}}
.phase{{padding:.75rem;background:#f5f8fb;border-radius:.4rem}}
.pictures{{display:flex;gap:.45rem;flex-wrap:wrap;align-items:flex-start}}
ul.pictures{{list-style:none;padding:0}} ul.pictures li{{padding:.4rem;background:#f5f8fb}}
figure{{margin:0;max-width:100%}} img{{display:block;width:128px;height:64px;
max-width:100%;object-fit:contain;image-rendering:pixelated}}
@media(max-width:760px){{.phases{{grid-template-columns:1fr}}}}
</style></head>
<body>
<header><h1>Пользовательские сценарии ECROS-5400UV</h1>
<p>{len(scenarios)} сценариев. Списки исходов задают работу для проверки. Кадры привязаны к фазам,
и одной фазе могут соответствовать разные исходы, например успех, ошибка и отмена.</p>
<p>Renode показывает кадры исходного HEX с виртуальной периферией. Архивные изображения взяты
из комплекта FSM. Карточки с ожидаемым поведением служат спецификацией для двойника.</p>
<nav aria-label="Файлы проекта"><a href="index.html">Обзор проекта</a>
<a href="photometry.html">FSM фотометрии</a><a href="scenarios_fsm.md">Маршруты FSM</a>
<a href="scenarios.json">Реестр сценариев</a>
<a href="glossary.html">Словарь RU/EN</a>
<a href="../emulator/traces/uv5400-screen-atlas.html">Атлас Renode</a></nav>
<nav aria-label="Режимы">{nav}</nav>
</header>
<main>{sections}</main></body></html>
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Verify the generated page is current.")
    args = parser.parse_args()
    document = json.loads((PROJECT / "scenarios.json").read_text(encoding="utf-8"))
    output = render(document)
    path = PROJECT / "scenarios.html"
    if args.check:
        if path.read_text(encoding="utf-8") != output:
            raise SystemExit("Scenario page needs regeneration.")
    else:
        path.write_text(output, encoding="utf-8")
    phases = [phase for scenario in document["scenarios"] for phase in scenario["phases"]]
    counts = Counter("evidence" if phase["archive"] or phase["renode"]
                     else "instant" if phase.get("instant") else "capture needed" for phase in phases)
    print(f"{len(document['scenarios'])} scenarios, {len(phases)} phases: {dict(counts)}")


if __name__ == "__main__":
    main()
