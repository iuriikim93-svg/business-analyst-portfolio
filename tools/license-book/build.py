"""Собрать локальную книгу кейса об отгрузке лицензий из Markdown и схем. Python 3.10+."""
import argparse
import base64
import csv
import json
import re
from pathlib import Path
from urllib.parse import unquote

import markdown
from lxml import html

HERE = Path(__file__).resolve().parent
CASE = HERE.parents[1] / "cases" / "license-fulfillment"
MIME = {
    ".svg": "image/svg+xml",
    ".csv": "text/csv",
    ".sql": "text/plain",
    ".py": "text/plain",
    ".bpmn": "application/xml",
    ".puml": "text/plain",
}
REFERENCES = ("https://www.iiba.org/", "https://scrumguides.org/", "https://kanbanguides.org/")


def page_id(path):
    return path.relative_to(CASE).with_suffix("").as_posix().replace("/", "-").lower()


def require(ok, message):
    if not ok:
        raise ValueError(message)


GROUPS = [
    ('Начало', [
        ('readme', 'За минуту'),
        ('results', 'Что подтверждено'),
        ('leadership-brief', 'Глава для истории поддержки'),
    ]),
    ('История проекта', [
        (page_id(p), re.search(r'^# Часть \w+\. (.*)$', p.read_text(encoding="utf-8"), re.M)[1])
        for p in sorted((CASE / 'story').glob('*.md'))
    ]),
    ('Как менялось решение', [
        ('incident-and-requirements', 'Февральская постановка'),
        ('discovery', 'Опрос и контрпримеры'),
        ('rollout-2024', 'Доработки 2024 года'),
        ('evolution', 'Изменения 2025–2026 годов'),
    ]),
    ('Правила выдачи', [
        ('process-model', 'Модель процесса'),
        ('decision-table', 'Решение перед отправкой'),
        ('playbook', 'Памятка менеджеру'),
        ('release', 'Программа приёмки'),
    ]),
    ('Практикум', [
        ('demo-analysis', 'Собрать письмо'),
        ('demo-shipment-checks', 'Проверить вручную'),
    ]),
    ('Бизнес-анализ', [
        ('process-map', 'Схемы BPMN'),
        ('uml', 'Диаграммы UML'),
        ('requirements', 'Требования и приёмка'),
        ('business-analysis-babok', 'Практики BABOK'),
        ('business-analysis-strategy', 'SWOT и выбор решения'),
        ('business-analysis-process', 'Роли и ответственность'),
    ]),
    ('Управление', [
        ('project-management-gantt', 'План и хронология'),
        ('project-management-backlog', 'Бэклог'),
        ('project-management-kanban', 'Доска и очередь'),
        ('project-management-scrum', 'Пример спринта'),
        ('project-management-retrospective', 'Ретроспектива'),
    ]),
]
PAGES = {key: (group, title) for group, items in GROUPS for key, title in items}
STORY = [key for key, _ in GROUPS[1][1]]


def sidebar():
    result = []
    for group, items in GROUPS:
        result.append(f"<h3>{group}</h3>")
        for pos, (key, title) in enumerate(items, 1):
            prefix = f"{pos}. " if key in STORY else ""
            result.append(f'<a href="#{key}">{prefix}{title}</a>')
    return "".join(result)


def destination(page, href, assets):
    name, _, anchor = href.partition("#")
    path = (page.parent / name).resolve() if name else page
    if path == CASE.parents[1] / "README.md":
        return "#readme"
    require(path.is_file() and path.is_relative_to(CASE), f"{page.name}: {href}")
    if path.suffix == ".md":
        return "#" + page_id(path) + ("~" + anchor if anchor else "")
    mime = MIME[path.suffix]
    encoded = base64.b64encode(path.read_bytes().replace(b"\r\n", b"\n")).decode("ascii")
    url = f"data:{mime};base64,{encoded}"
    require(assets.setdefault(path.name, url) == url, f"Две версии файла {path.name}")
    return path.name


def cover(article):
    article.find("h1").addnext(html.fragment_fromstring(
        '<div class="kicker"><a href="#story-01-letter">Читать историю →</a>'
        '<a href="#results">Сразу к результатам</a><a href="#demo-analysis">Проверить сделку</a></div>'))
    navigation, summary = article.xpath("./p")[:2]
    article.remove(navigation)
    numbers = html.Element("section", {"class": "numbers"})
    targets = ("#discovery~опрос-менеджеров", "#results~мартовский-прототип", "#results~две-июньские-доработки")
    facts = summary.findall("strong")
    require(len(facts) == len(targets), "Проверьте три показателя на обложке")
    for fact, href in zip(facts, targets):
        value, label = fact.text.split(" ", 1)
        if label.startswith("из 13 "):
            value, label = value + " из 13", label[6:]
        numbers.append(html.fragment_fromstring(f'<a href="{href}"><b>{value}</b>{label}</a>'))
    article.replace(summary, numbers)


def render(page, assets):
    key = page_id(page)
    source = page.read_text(encoding="utf-8")
    if key == "readme":
        source = source.replace("[Все кейсы](../../README.md) · ", "")
        source = source.replace("**[Читать интерактивную книгу](https://iuriikim93-svg.github.io/business-analyst-portfolio/license-fulfillment/)** · ", "")
        source = source.replace("**Как я менял процесс отгрузки кодов и лицензий · 2024**", "")
    if key == "leadership-brief":
        # В автономной книге нет остальных томов портфолио.
        source = source.split("[Развитие поддержки](../support-strategy/README.md)")[0]
        source += "[Вернуться к истории отгрузки](story/01-letter.md)"
    body = markdown.markdown(source, extensions=["tables", "fenced_code"])
    article = html.fragment_fromstring(body, create_parent="article")
    article.set("id", key)
    article.set("class", "story" if key in STORY else "data")
    if key != "readme":
        article.set("hidden", "hidden")
    for el in article.xpath(".//h1|.//h2|.//h3|.//h4"):
        slug = re.sub(r"[^\w -]", "", el.text_content().lower()).replace(" ", "-")
        el.set("id", key + "~" + slug)
    for el in article.xpath(".//a"):
        href = el.get("href")
        if href.startswith("https://"):
            require(href.startswith(REFERENCES), f"Проверьте ссылку {href}")
            el.set("target", "_blank")
            el.set("rel", "noopener noreferrer")
            continue
        target = destination(page, href, assets)
        if target.startswith("#"):
            el.set("href", target)
            if target == "#readme" and "Все кейсы" in el.text_content():
                el.text = "К началу"
        else:
            el.set("href", "#")
            el.set("data-asset", target)
            if not target.endswith(".svg"):
                el.set("download", target)
    for image in article.xpath(".//img"):
        image.set("data-asset", destination(page, image.attrib.pop("src"), assets))
        image.set("tabindex", "0")
        image.set("role", "button")
        image.set("title", "Увеличить схему")
    for table in article.xpath(".//table"):
        div = html.Element("div", {"class": "table-scroll"})
        table.addprevious(div)
        div.append(table)
    heading = article.find("h1")
    group = PAGES[key][0]
    if key in STORY:
        heading.text = heading.text.split(". ", 1)[1]
        group += f"   /   Часть {STORY.index(key) + 1} из {len(STORY)}"
    if key == "readme":
        cover(article)
        group = "Отгрузка кодов и лицензий   /   2024"
    tag = html.Element("div", {"class": "tag"})
    tag.text = group
    heading.addprevious(tag)
    return html.tostring(article, encoding="unicode", method="html")


def build():
    assets = {}
    pages = {page_id(p): render(p, assets) for p in sorted(CASE.rglob("*.md"))}
    require(pages.keys() == PAGES.keys(), "Сверьте оглавление с файлами кейса")
    book = (HERE / "reader.html").read_text(encoding="utf-8").strip()
    book = book.replace("{{SIDEBAR}}", sidebar())
    book = book.replace("{{ARTICLES}}", "".join(pages[k] for k in PAGES))
    book = book.replace("{{ASSETS}}", json.dumps(assets))
    sample = {}
    for table in ("orders", "links", "scenarios"):
        with (CASE / "demo" / (table + ".csv")).open(encoding="utf-8-sig", newline="") as stream:
            sample[table] = list(csv.DictReader(stream))
    book = book.replace("{{ROWS}}", json.dumps(sample).replace("<", r"\u003c"))
    tree = html.fromstring(book)
    ids = {x.get("id") for x in tree.xpath("//*[@id]")}
    for el in tree.xpath("//a[@href]"):
        link = el.get("href")
        if link.startswith("#") and link != "#":
            require(unquote(link[1:]) in ids, link)
    for el in tree.xpath("//*[@data-asset]"):
        require(el.get("data-asset") in assets, el.get("data-asset"))
    expected = [p.name for p in CASE.rglob("*") if p.is_file() and p.suffix in MIME]
    require(sorted(assets) == sorted(expected), "Проверьте комплектность приложений")
    return book


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Путь к новому файлу HTML")
    target = parser.parse_args().output.resolve()
    if target.suffix.lower() != ".html" or target.exists():
        parser.error("Укажите новое имя файла с расширением .html")
    result = build()
    with target.open("x", encoding="utf-8", newline="\n") as out:
        out.write(result)
    print(f"{len(PAGES)} разделов · {target}")
