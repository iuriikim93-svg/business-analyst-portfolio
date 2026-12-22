"""Автономная книга «Чат-бот в поддержке. Кто решил вопрос клиента?». Python 3.10+, Markdown и lxml."""
import argparse
import base64
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote

import markdown
from lxml import html

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CASE = ROOT / "cases" / "support-automation"
TEMPLATE = HERE.parent / "service-center-book" / "reader.html"
MIME = {".svg": "image/svg+xml", ".bpmn": "application/xml", ".csv": "text/csv", ".json": "application/json",
        ".py": "text/plain", ".sql": "text/plain", ".puml": "text/plain"}
TITLE = "Чат-бот в поддержке. Кто решил вопрос клиента?"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def key(path):
    return path.relative_to(CASE).with_suffix("").as_posix().replace("/", "-").lower()


CHAPTERS = [(key(p), re.search(r"^# Часть \w+\. (.+)$", p.read_text("utf-8"), re.M)[1])
            for p in sorted((CASE / "story").glob("*.md"))]
STORY = [k for k, _ in CHAPTERS]
GROUPS = [
    ("Начало", [("readme", "За минуту"), ("results", "Что удалось проверить")]),
    ("История проекта", CHAPTERS),
    ("Работа аналитика", [
        ("choice", "Варианты и экономика"), ("scenarios", "Намерения клиентов"),
        ("knowledge", "База знаний и команда"), ("requirements", "Требования и приёмка"),
        ("process-models", "Схемы BPMN и UML"), ("analysis", "BABOK и SWOT"),
        ("delivery", "План и управление")]),
    ("Практикум", [
        ("demo-answer-review", "Принять или отклонить ответ ИИ"),
        ("demo-analysis", "Разобрать 20 диалогов"),
    ]),
]
PAGES = {k: (group, title) for group, items in GROUPS for k, title in items}


def sidebar():
    lines = []
    for group, items in GROUPS:
        lines.append(f"<h3>{group}</h3>")
        for pos, (k, title) in enumerate(items, 1):
            marker = f"{pos}. " if k in STORY else ""
            lines.append(f'<a href="#{k}">{marker}{title}</a>')
    return "".join(lines)


def asset(path, assets):
    require(path.is_file() and path.is_relative_to(CASE), path)
    data = base64.b64encode(path.read_bytes().replace(b"\r\n", b"\n")).decode()
    url = f"data:{MIME[path.suffix]};base64,{data}"
    require(assets.setdefault(path.name, url) == url, path.name)
    return path.name


def add_cover(article):
    subtitle, navigation, summary = article.xpath("./p")[:3]
    subtitle.set("class", "subtitle")
    intro = summary.getnext()
    intro.set("class", "lede")
    article.remove(navigation)
    subtitle.addnext(intro)
    intro.addnext(html.fragment_fromstring(
        '<div class="kicker"><a href="#story-01-signal">Читать историю →</a>'
        '<a href="#results">Результаты</a><a href="#demo-answer-review">Проверить ответы ИИ</a></div>'))
    numbers = html.Element("section", {"class":"numbers"})
    targets = ("первые-сценарии", "две-линии", "проверка-отчёта")
    labels = summary.findall("strong")
    require(len(labels) == len(targets), "Проверьте показатели на обложке")
    for label, to in zip(labels, targets):
        n = re.fullmatch(r"(\d+) (.+)", label.text)
        require(n, f"Проверьте подпись показателя {label.text}")
        numbers.append(html.fragment_fromstring(
            f'<a href="#results~{to}"><b>{n[1]}</b>{n[2]}</a>'))
    article.replace(summary, numbers)


def render(p, assets):
    k = key(p)
    group = PAGES[k][0]
    source = p.read_text("utf-8")
    if k == "readme":
        source = source.replace("**[Читать интерактивную книгу](https://kimyu.ru/books/support-automation/)** · ", "")
        source = re.sub(r"## Связанные кейсы[\s\S]*?(?=## Об источниках)", "", source)
    body = markdown.markdown(source, extensions=["tables", "fenced_code"])
    if k == "demo-answer-review":
        require(body.count("<!-- REVIEW -->") == 1, "Не найдена точка подключения проверки ответов")
        body = body.replace("<!-- REVIEW -->", (HERE / "review.html").read_text("utf-8"))
    if k == "demo-analysis":
        require(body.count("<!-- LAB -->") == 1, "Не найдена точка подключения практикума")
        body = body.replace("<!-- LAB -->", (HERE / "lab.html").read_text("utf-8"))
    article = html.fragment_fromstring(body, create_parent="article")
    article.set("id", k)
    article.set("class", "story" if k in STORY else "data")
    if k != "readme":
        article.set("hidden", "hidden")
    for node in article.xpath(".//h1|.//h2|.//h3|.//h4"):
        slug = re.sub(r"[^\w -]", "", node.text_content().lower()).replace(" ", "-")
        node.set("id", k + "~" + slug)
    for el in article.xpath(".//a[@href]"):
        ref = el.get("href")
        fname, _, anchor = ref.partition("#")
        dest = (p.parent / fname).resolve() if fname else p
        if dest == ROOT / "README.md":
            el.set("href", "#readme")
            continue
        require(dest.is_file() and dest.is_relative_to(CASE), f"{p.name}: {ref}")
        if dest.suffix == ".md":
            el.set("href", "#" + key(dest) + ("~" + anchor if anchor else ""))
        else:
            el.set("href","#")
            el.set("data-asset", asset(dest, assets))
            if dest.suffix != ".svg":
                el.set("download",dest.name)
    for im in article.xpath(".//img"):
        im.set("data-asset", asset((p.parent / im.attrib.pop("src")).resolve(), assets))
        im.set("role","button")
        im.set("tabindex","0")
        im.set("title","Увеличить схему")
    for table in article.xpath(".//table"):
        div = html.Element("div", {"class":"table-scroll", "tabindex":"0"})
        table.addprevious(div)
        div.append(table)
    heading = article.find("h1")
    if k == "readme":
        add_cover(article)
        group = "Нулевая линия   /   Кейс руководителя ТП"
    if k in STORY:
        pos = STORY.index(k) + 1
        heading.text = heading.text.split(". ", 1)[1]
        group = f"История проекта   /   Часть {pos} из {len(STORY)}"
        article.xpath("./p")[-1].set("class", "pager")
    tag = html.Element("div", {"class":"tag"})
    tag.text = group
    heading.addprevious(tag)
    return html.tostring(article, encoding="unicode", method="html")


def build():
    assets = {}
    docs = {key(p):p for p in CASE.rglob("*.md")}
    require(docs.keys() == PAGES.keys(), f"Оглавление: {docs.keys() ^ PAGES.keys()}")
    sections = "".join(render(docs[k], assets) for k in PAGES)
    files = {f.name for f in CASE.rglob("*") if f.suffix in MIME}
    require(files == assets.keys(), f"Приложения: {files ^ assets.keys()}")
    # Используем одни и те же тесты при запуске из терминала и сборке книги.
    scripts = []
    for check, script, token in [("verify.py", "lab.js", "/*DATA*/"),
                                  ("review.py", "review.js", "/*REVIEW_DATA*/")]:
        raw = subprocess.check_output(
            [sys.executable, "-X", "utf8", str(CASE / "demo" / check), "--json"])
        data = json.dumps(json.loads(raw), ensure_ascii=False).replace("<", r"\u003c")
        js = (HERE / script).read_text("utf-8")
        require(js.count(token) == 1, f"Проверьте шаблон {script}")
        scripts.append("<script>" + js.replace(token, data) + "</script>")

    book = TEMPLATE.read_text("utf-8").strip()
    book = re.sub(r"<title>.*?</title>", f"<title>{TITLE}</title>", book)
    book = book.replace("Сервисный центр", "Нулевая линия").replace("#story-01-keys", "#"+STORY[0])
    book = book.replace("От одного сервисного центра до партнёрской сети", TITLE)
    book = book.replace("{{SIDEBAR}}",sidebar()).replace("{{ARTICLES}}",sections)
    book = book.replace("{{ASSETS}}",json.dumps(assets))
    book = book.replace("</style>",(HERE/"style.css").read_text("utf-8")+"</style>",1)
    book = book.replace("</header>",'<a href="#demo-answer-review">Практикум</a></header>',1)
    book = book.replace("</body>", "".join(scripts) + "</body>")

    tree = html.fromstring(book)
    ids = tree.xpath("//*[@id]/@id")
    require(len(ids)==len(set(ids)), "Повтор якоря")
    for href in tree.xpath("//a/@href"):
        require(href.startswith("#") and (href == "#" or unquote(href[1:]) in ids),href)
    for name in tree.xpath("//*[@data-asset]/@data-asset"):
        require(name in assets,name)
    require(not tree.xpath("//script[@src]|//img[@src]|//iframe|//link[@href]"),"Внешний ресурс")
    return book


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("output",type=Path,help="Новое имя файла .html")
    target = ap.parse_args().output.resolve()
    if target.suffix.lower() != ".html" or target.exists():
        ap.error("Нужно свободное имя с расширением .html")
    with_text = build()
    with target.open("x", encoding="utf-8", newline="\n") as out:
        out.write(with_text)
    print(f"{len(PAGES)} разделов · {len(STORY)} глав · {target}")
