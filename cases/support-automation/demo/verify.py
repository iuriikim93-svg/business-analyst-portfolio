"""Контроль учебного журнала нулевой линии. Python 3.10+, стандартная библиотека."""
import csv
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIELDS = "ticket line topic route assigned_line assignments notice accepted outcome".split()
CODES = {
    "reply": "Без перевода",
    "missing": "Нет назначения",
    "wrong": "Чужая очередь",
    "duplicate": "Два назначения",
    "silent": "Нет уведомления",
    "waiting": "Нет приёма",
    "accepted": "Передача принята",
}
EXPECTED = {
    "D05": "missing", "D06": "silent", "D09": "waiting",
    "D15": "duplicate", "D18": "wrong",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def classify(row):
    """Первая нарушенная проверка. Статус клиента не меняет технический исход."""
    key = row["ticket"]
    require(key and row["topic"].strip(), "Пустой номер или тема")
    require(row["line"] in {"A", "B"}, key + " неизвестная линия")
    require(row["route"] in {"reply", "rule", "request", "unknown"}, key + " маршрут")
    require(row["outcome"] in {"yes", "no", "unknown"}, key + " результат")
    require(row["assigned_line"] in {"", "A", "B"}, key + " очередь")
    require(row["assignments"] in {"0", "1", "2"}, key + " назначения")
    require(all(row[k] in {"0", "1"} for k in ("notice", "accepted")), key + " флаги")
    none = row["assignments"] == "0"
    require(none == (row["assigned_line"] == ""), key + " несогласованные поля назначения")
    if none:
        require(row["notice"] == row["accepted"] == "0", key + " событие без адресата")
    if row["route"] == "reply":
        require(none, key + " назначение при ответе без перевода")
        return "reply"
    if none:
        return "missing"
    if row["assigned_line"] != row["line"]:
        return "wrong"
    if row["assignments"] != "1":
        return "duplicate"
    if row["notice"] == "0":
        return "silent"
    return "accepted" if row["accepted"] == "1" else "waiting"


def read_rows(path=HERE / "dialogs.csv"):
    with path.open(encoding="utf-8-sig", newline="") as src:
        reader = csv.DictReader(src)
        require(reader.fieldnames == FIELDS, "Проверьте заголовок")
        rows = list(reader)
    require(rows and all(None not in r and None not in r.values() for r in rows),
            "Пустой набор или неверная длина строки")
    require(len({r["ticket"] for r in rows}) == len(rows), "Повторный номер диалога")
    for row in rows:
        classify(row)
    return rows


def metrics(rows):
    states = Counter(map(classify, rows))
    routes = Counter(r["route"] for r in rows)
    # Воспроизводим именно подпись отчёта, включая передачи по правилу.
    return (len(rows), routes["reply"] + routes["rule"], states["reply"],
            len(rows) - states["reply"], states["accepted"],
            sum(r["route"] == "reply" and r["outcome"] == "yes" for r in rows))


def verify(rows):
    require({r["ticket"] for r in rows} == {f"D{i:02}" for i in range(1, 21)}, "Состав набора")
    for r in rows:
        key = r["ticket"]
        expected = EXPECTED.get(key, "reply" if key in
                                {"D01","D02","D03","D04","D11","D12","D13","D14"} else "accepted")
        require(classify(r) == expected, key + " неожиданное состояние")
    for line, target in [("A", (10,6,4,6,3,2)), ("B", (10,6,4,6,4,3)), ("AB", (20,12,8,12,7,5))]:
        part = [r for r in rows if r["line"] in line]
        require(metrics(part) == target, "Итоги " + line)
    by_id = {r["ticket"]: r for r in rows}
    require(by_id["D04"]["outcome"] == "no" and by_id["D15"]["outcome"] == "yes",
            "Контрпримеры с обратной связью")
    # Изменение в памяти не меняет CSV.
    fixed = [dict(r, assigned_line=r["line"], assignments="1", notice="1", accepted="1")
             if r["ticket"] in EXPECTED else r for r in rows]
    require(metrics(fixed) == (20,12,8,12,12,5), "Повторная проверка после исправления")
    for invalid in [dict(by_id["D01"], notice="1"), dict(by_id["D01"], line="Z"),
                    dict(by_id["D01"], assigned_line="A", assignments="1"),
                    dict(by_id["D18"], outcome=""), dict(by_id["D15"], route="other")]:
        try:
            classify(invalid)
        except ValueError:
            continue
        raise AssertionError("Принята некорректная запись")


if __name__ == "__main__":
    sample = read_rows()
    verify(sample)
    if "--json" in sys.argv:
        import json
        print(json.dumps([{**r, "status": classify(r)} for r in sample], ensure_ascii=False))
    else:
        n, closed, reply, sent, ok, yes = metrics(sample)
        print(f"Закрыто ботом по правилу отчёта: {closed}/{n}. Без перевода: {reply}/{n}.")
        print(f"Подтверждена помощь без перевода: {yes}/{reply}. Принято без нарушения: {ok}/{sent}.")
        print(", ".join(f"{r['ticket']} — {CODES[classify(r)]}" for r in sample if r["ticket"] in EXPECTED))
        print("OK. После исправления: 12/12 передач. Исходные данные не изменены.")
