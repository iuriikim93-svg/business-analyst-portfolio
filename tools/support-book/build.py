"""Собрать локальную книгу из Markdown и схем технической поддержки. Python 3.10+."""
import argparse
import base64
import json
import re
import runpy
from pathlib import Path
from urllib.parse import unquote

import markdown
from lxml import html

HERE = Path(__file__).resolve().parent
CASE = HERE.parents[1] / "cases" / "support-strategy"
MIME = {
    ".svg": "image/svg+xml",
    ".csv": "text/csv",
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
    ("Главное", [
        ("readme", "За минуту"),
        ("decisions", "Люди, бюджет и продажи"),
        ("results", "Результаты и расчёты"),
    ]),
    ("История проекта", [
        (page_id(p), re.search(r"^# Часть \w+\. (.*)$", p.read_text(encoding="utf-8"), re.M)[1])
        for p in sorted((CASE / "story").glob("*.md"))
    ]),
    ("Управление", [
        ("department", "Три направления"),
        ("delivery", "Этапы и передача"),
        ("analysis", "Требования и BABOK"),
        ("process-models", "Схемы BPMN и UML"),
    ]),
    ("План 2023 года", [
        ("strategy-2023", "Стратегия поддержки"),
        ("market-segmentation", "Сегменты рынка"),
        ("operating-model", "Линии и кадровый резерв"),
        ("roadmap-and-measures", "Меры и показатели"),
    ]),
    ("Практикум", [
        ("demo-strategy-review", "Три сценария ротации"),
        ("demo-coverage", "Кого отпустить с линии?"),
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
    # Git на Windows может заменить LF на CRLF при извлечении текстовых приложений.
    content = path.read_bytes().replace(b"\r\n", b"\n")
    encoded = base64.b64encode(content).decode("ascii")
    url = f"data:{mime};base64,{encoded}"
    require(assets.setdefault(path.name, url) == url, f"Две версии файла {path.name}")
    return path.name


def cover(article):
    subtitle, navigation, summary = article.xpath("./p")[:3]
    subtitle.set("class", "subtitle")
    subtitle.addnext(html.fragment_fromstring(
        '<div class="kicker"><a href="#decisions">Решения за три минуты →</a>'
        '<a href="#story-01-call">Читать историю</a>'
        '<a href="#results">Результаты и расчёты</a></div>'))
    article.remove(navigation)
    numbers = html.Element("section", {"class": "numbers"})
    targets = ("#department", "#story-01-call", "#results~качество-ответов")
    facts = summary.findall("strong")
    require(len(facts) == len(targets), "Проверьте три показателя на обложке")
    for fact, href in zip(facts, targets):
        value, label = fact.text.split(" ", 1)
        if label.startswith("п. п. "):
            value += " п. п."
            label = label.removeprefix("п. п. ")
        numbers.append(html.fragment_fromstring(f'<a href="{href}"><b>{value}</b>{label}</a>'))
    article.replace(summary, numbers)


def exercise():
    # Из тех же данных и той же функции, что и таблица в практикуме.
    check = runpy.run_path(str(CASE / "demo" / "verify.py"))["coverage"]
    slots = [("early", "optics"), ("early", "software"),
             ("late", "optics"), ("late", "software")]
    scenarios = []
    for leave in ([], ["E1"], ["E5"], ["E1", "E5"]):
        for trained in ([], ["N1"], ["N2"], ["N3"]):
            count, missing, ok = check(leave, trained)
            require(missing.issubset(slots), "Изменилась матрица навыков")
            scenarios.append([count, [s not in missing for s in slots], ok])
    widget = (HERE / "transfer.html").read_text(encoding="utf-8")
    return html.fragment_fromstring(widget.replace("{{SCENARIOS}}", json.dumps(scenarios)))


def render(page, assets):
    key = page_id(page)
    source = page.read_text(encoding="utf-8")
    if key == "readme":
        source = source.replace("**[Читать интерактивную книгу](https://kimyu.ru/books/support-strategy/)** · ", "")
        source = source.replace("[Все кейсы](../../README.md) · ", "")
        # Не встраиваем другие кейсы в автономную копию.
        source = re.sub(r"## Связанные кейсы[\s\S]*?(?=## Что здесь историческое)", "", source)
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
        if key == "demo-coverage":
            # Stack the decision tables on narrow screens. Keep real column headers for assistive technology.
            labels = [th.text_content().strip() for th in table.xpath("./thead/tr/th")]
            if 2 <= len(labels) <= 4:
                table.set("class", "mobile-records")
                for row in table.xpath("./tbody/tr"):
                    for cell, label in zip(row.xpath("./td"), labels):
                        cell.set("data-field", label)
        table.addprevious(div)
        div.append(table)
    if key == "demo-coverage":
        article.xpath(".//div[@class='table-scroll']")[0].addprevious(exercise())
    heading = article.find("h1")
    group = PAGES[key][0]
    if key in STORY:
        heading.text = heading.text.split(". ", 1)[1]
        group += f"   /   Часть {STORY.index(key) + 1} из {len(STORY)}"
    if key == "readme":
        cover(article)
        group = "Клиентский сервис   /   2019–2026"
    tag = html.Element("div", {"class": "tag"})
    tag.text = group
    heading.addprevious(tag)
    return html.tostring(article, encoding="unicode", method="html")


def build():
    assets = {}
    pages = {page_id(p): render(p, assets) for p in CASE.rglob("*.md")}
    require(pages.keys() == PAGES.keys(), "Сверьте оглавление с файлами кейса")
    # Общая вёрстка книжной версии. Шаблон эталонного кейса остаётся неизменным.
    book = (HERE.parent / "service-center-book" / "reader.html").read_text(encoding="utf-8").strip()
    title = (CASE / "README.md").read_text(encoding="utf-8").splitlines()[0].removeprefix("# ")
    book = book.replace("От одного сервисного центра до партнёрской сети", title)
    book = book.replace("Сервисный центр", "Клиентский сервис").replace("#story-01-keys", "#story-01-call")
    book = book.replace("#112e3d", "#142e4b").replace("#086756", "#06675c")
    book = book.replace("</style>", (HERE / "leadership.css").read_text(encoding="utf-8") + "</style>")

    book = book.replace("{{SIDEBAR}}", sidebar())
    book = book.replace("{{ARTICLES}}", "".join(pages[k] for k in PAGES))
    book = book.replace("{{ASSETS}}", json.dumps(assets))
    tree = html.fromstring(book)
    ids = {x.get("id") for x in tree.xpath("//*[@id]")}
    for el in tree.xpath("//a[@href]"):
        link = el.get("href")
        if link.startswith("#") and link != "#":
            require(unquote(link[1:]) in ids, link)
    for el in tree.xpath("//*[@data-asset]"):
        require(el.get("data-asset") in assets, el.get("data-asset"))
    require(len(assets) == 16, "Проверьте комплектность приложений")
    return book


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Путь к новому файлу HTML")
    target = parser.parse_args().output.resolve()
    if target.suffix.lower() != ".html" or target.exists():
        parser.error("Укажите новое имя файла с расширением .html")
    result = build()
    with target.open("x", encoding="utf-8") as out:
        out.write(result)
    print(f"{len(PAGES)} разделов · {target}")
