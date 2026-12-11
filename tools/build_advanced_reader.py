"""Build the local advanced course. Only changed Mermaid figures need mmdc."""

import argparse
import base64
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from build_ai_learning_html import markdown_to_html


ROOT = Path(__file__).resolve().parents[1]
COURSE = ROOT / "advanced-ai-system"
PARTS = ROOT / "tools" / "advanced_reader"
OUTPUT = COURSE / "index.html"
CHART = re.compile(r"^```mermaid\n(.+?)\n```\s*$", re.M | re.S)
CONFIG = {
    "theme": "base", "htmlLabels": False, "deterministicIds": True,
    "fontFamily": "Microsoft YaHei, Noto Sans CJK SC, sans-serif",
    "themeVariables": {
        "primaryColor": "#e8f5ef", "primaryTextColor": "#17392f",
        "primaryBorderColor": "#59937f", "lineColor": "#537267",
        "secondaryColor": "#f9f2df", "tertiaryColor": "#e6f0f6",
        "edgeLabelBackground": "#ffffff", "fontSize": "16px",
    },
}


def digest(source):
    return hashlib.sha256((json.dumps(CONFIG) + source).encode()).hexdigest()


def render_charts(sources, previous, cli, browser):
    cache = dict(re.findall(r'data-digest="([a-f0-9]+)" src="data:image/svg\+xml;base64,([A-Za-z0-9+/=]+)"', previous))
    missing = list(dict.fromkeys(s for s in sources if digest(s) not in cache))
    if not missing:
        return cache
    command = cli or shutil.which("mmdc")
    if not command:
        raise SystemExit("Changed diagrams need Mermaid CLI. Run again with --mmdc PATH (and optionally --browser PATH).")
    with tempfile.TemporaryDirectory() as directory:
        tmp = Path(directory)
        config = tmp / "mermaid.json"
        config.write_text(json.dumps(CONFIG), encoding="utf-8")
        settings = tmp / "browser.json"
        settings.write_text(json.dumps({"executablePath": browser} if browser else {}), encoding="utf-8")
        # Batch a handful at a time to cap Chromium memory on modest machines.
        for offset in range(0, len(missing), 8):
            batch = missing[offset:offset + 8]
            md = tmp / "input.md"
            md.write_text("\n\n".join("```mermaid\n" + s.replace(r"\n", "<br/>") + "\n```" for s in batch), encoding="utf-8")
            args = [command, "-i", str(md), "-o", str(tmp / "chart.svg"), "-c", str(config), "-p", str(settings), "-b", "white"]
            try:
                subprocess.run(args, cwd=tmp, check=True)
            except subprocess.CalledProcessError:
                print("Diagrams in failed batch:\n" + md.read_text(encoding="utf-8"))
                raise
            for i, source in enumerate(batch, 1):
                svg = (tmp / f"chart-{i}.svg").read_bytes()
                cache[digest(source)] = base64.b64encode(svg).decode("ascii")
    return cache


def stage(number):
    return 1 if number <= 5 else 2 if number <= 9 else 3 if number <= 17 else 4


def chapter(path, source, images, links):
    number = path.name[:2]
    charts = []

    def figure(match):
        key = digest(match[1])
        section = re.findall(r"^## (.+)$", source[:match.start()], re.M)[-1]
        label = html.escape(re.sub(r"^\d+\.\s*", "", section), quote=True)
        charts.append(f'<figure class="chart"><button class="zoom" type="button" aria-label="放大图解 · {label}">'
                      f'<img loading="lazy" data-digest="{key}" src="data:image/svg+xml;base64,{images[key]}" alt="{label}流程图">'
                      f'</button><figcaption>图 {number}.{len(charts) + 1}　{label} <span>点击图解可放大</span></figcaption></figure>')
        return f"\n\nCOURSEFIGURE{len(charts)}\n\n"

    body, headings = markdown_to_html(CHART.sub(figure, source))
    for i, figure_html in enumerate(charts, 1):
        body = body.replace(f"<p>COURSEFIGURE{i}</p>", figure_html)
    for filename, target in links.items():
        body = body.replace(f'href="./{filename}"', f'href="#{target}"')
    # The reader has all 28 chapters in one document. Keep heading IDs unique.
    body = re.sub(r'(<h[1-6] id=")', rf'\g<1>ch{number}-', body)
    title = headings[0][1].split("｜", 1)[-1]
    name = path.stem[3:]
    task = next((a for level, t, a in reversed(headings) if level == 2 and re.search("动手|练习|毕业作业", t)), None)
    if task:
        jump = f'<p class="chapter-jump"><a href="#ch{number}-{task}">直接做本章练习 ↓</a>　·　<a href="#catalog">返回专题目录</a></p>'
        body = body.replace("</h1>", "</h1>" + jump, 1)
    return (f'<section class="panel chapter" id="ch{number}" data-label="{html.escape(title, quote=True)}" hidden>'
            f'<div class="eyebrow">第 {stage(int(number))} 阶段　/　专题 {number}</div>{body}'
            f'<footer><a href="#lab-{stage(int(number))}">回到本阶段实验 →</a></footer></section>',
            f'<a href="#ch{number}"><b>{number}</b>{html.escape(name)}</a>')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mmdc", default=os.environ.get("MMDC"))
    parser.add_argument("--browser", default=os.environ.get("CHROME_BIN"))
    options = parser.parse_args(argv)
    lessons = [(p, p.read_text(encoding="utf-8")) for p in sorted(COURSE.glob("[0-9][0-9]-*.md"))]
    if [p.name[:2] for p, _ in lessons] != [f"{n:02}" for n in range(1, 29)]:
        raise ValueError("Expected chapters 01–28.")
    previous = OUTPUT.read_text(encoding="utf-8") if OUTPUT.exists() else ""
    images = render_charts([s for _, text in lessons for s in CHART.findall(text)], previous, options.mmdc, options.browser)
    links = {p.name: f"ch{p.name[:2]}" for p, _ in lessons} | {"README.md": "overview"}
    panels, items = [], [[], [], [], []]
    for p, text in lessons:
        panel, item = chapter(p, text, images, links)
        panels.append(panel)
        items[stage(int(p.name[:2])) - 1].append(item)
    page = (PARTS / "reader.html").read_text(encoding="utf-8")
    for name, value in {
        "CSS": (PARTS / "reader.css").read_text(encoding="utf-8"),
        "JS": (PARTS / "reader.js").read_text(encoding="utf-8"),
        "CHAPTERS": "\n".join(panels),
        **{f"STAGE{i}": "".join(group) for i, group in enumerate(items, 1)},
    }.items():
        page = page.replace(f"<!--{name}-->", value)
    OUTPUT.write_text(page, encoding="utf-8")


if __name__ == "__main__":
    main()
