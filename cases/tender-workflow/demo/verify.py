"""Локальный учебный пример. Python 3.10+, стандартная библиотека."""
import csv
import unittest
from datetime import date
from pathlib import Path
from statistics import median

BASE = Path(__file__).resolve().parent
LIMITS = {"1": (-10, 50), "2": (-20, 50)}


def read_csv(name):
    with (BASE / name).open(encoding="utf-8-sig", newline="") as src:
        items = list(csv.DictReader(src))
    return unique(items)


def unique(items):
    result = {}
    for item in items:
        key = item["id"]
        if not key or result.setdefault(key, item) != item:
            raise ValueError(f"Пустой ключ или конфликт версий {key!r}")
    return list(result.values())


def decide(title, version):
    """Только предложение метки. Код не получает достоверный исход на входе."""
    if version not in ("A", "B", "C"):
        raise ValueError(version)
    text = title.casefold()
    negative = any(term in text for term in ("услуги", "работы", "монтаж"))
    product = "измерител" in text
    if version == "A":
        return "keep" if product and not negative else "skip"
    if version == "C" and "доступа к сети измерений" in text:
        return "keep"
    if product:
        return "keep"
    return "skip" if negative else "check"


def replay(items, version):
    lost, manual, extra = [], [], []
    for item in unique(items):
        result = decide(item["title"], version)
        if result == "skip" and item["review"] == "keep":
            lost.append(item["id"])
        if result == "check":
            manual.append(item["id"])
        if result == "keep" and item["review"] == "skip":
            extra.append(item["id"])
    return lost, manual, extra


def rate(part, total):
    return f"{part}/{total}" if total else "н/д"


def check_package(revision, low, high, evidence):
    """Сверяет уже извлечённые поля. Выбор модели и подача здесь невозможны."""
    required = LIMITS.get(revision)
    range_status = "unknown"
    if required and low != "" and high != "":
        a, b = int(low), int(high)
        if a <= b:
            range_status = "pass" if a <= required[0] and b >= required[1] else "fail"
    document_status = {
        "matching_passport": "pass",
        "other_passport": "mismatch",
        "reference": "missing",
    }.get(evidence, "missing")
    action = "review" if range_status == document_status == "pass" else "clarify"
    return range_status, document_status, action


def measure_queue(rows, cutoff):
    """Срез на конец дня. Для завершённых дел считаем длительность в днях."""
    active, blocked, cycles = {}, [], []
    for r in unique(rows):
        if not r["started"]:
            if r["finished"]:
                raise ValueError(r["id"])
            continue
        start = date.fromisoformat(r["started"])
        end = date.fromisoformat(r["finished"]) if r["finished"] else None
        if end and end < start:
            raise ValueError(r["id"])
        if start > cutoff:
            continue
        if end is None or end > cutoff:
            active[r["id"]] = (cutoff - start).days
            if r["blocker"]:
                blocked.append(r["id"])
        elif end == cutoff:
            cycles.append((end - start).days)
    return active, blocked, cycles


class Tests(unittest.TestCase):
    def test_examples(self):
        rows = read_csv("fixtures.csv")
        self.assertEqual(len(rows), 10)
        for r in rows:
            with self.subTest(case=r["id"]):
                actual = check_package(r["revision"], r["minimum"], r["maximum"], r["document"])
                expected = tuple(r["expected_" + k] for k in ("range", "document", "action"))
                self.assertEqual(actual, expected)
                self.assertIn(actual[-1], {"review", "clarify"})

    def test_filter(self):
        cases = read_csv("stream.csv")
        self.assertEqual(replay(cases, "A")[0], ["S02", "S03", "S04", "S12"])
        self.assertEqual(replay(cases, "B")[0], ["S02", "S04"])
        self.assertEqual(replay(cases, "C"), (["S04"], ["S08", "S09", "S12"], ["S10"]))

    def test_no_outcome_leak(self):
        r = read_csv("stream.csv")[1]
        changed = dict(r, outcome="closed")
        self.assertEqual(replay([r], "C"), replay([changed], "C"))

    def test_duplicate(self):
        r = read_csv("stream.csv")[0]
        self.assertEqual(len(unique([r, r])), 1)
        with self.assertRaises(ValueError):
            unique([r, dict(r, title="Другое название")])

    def test_unknown_revision(self):
        self.assertEqual(check_package("3", "-40", "65", "matching_passport")[-1], "clarify")

    def test_invalid_bounds(self):
        self.assertEqual(check_package("2", "60", "50", "matching_passport")[0], "unknown")

    def test_empty_denominator(self):
        self.assertEqual(rate(0, 0), "н/д")

    def test_queue(self):
        active, blocked, cycles = measure_queue(read_csv("queue.csv"), date(2030, 10, 7))
        self.assertEqual(active, {"Q03": 5, "Q04": 0, "Q05": 2, "Q06": 1})
        self.assertEqual(blocked, ["Q03", "Q05"])
        self.assertEqual(sorted(cycles), [1, 3])
        self.assertEqual(median(cycles), 2)

    def test_invalid_date(self):
        r = read_csv("queue.csv")[0]
        with self.assertRaises(ValueError):
            measure_queue([dict(r, finished="2030-09-01")], date(2030, 10, 7))


def report():
    rows = read_csv("stream.csv")
    positive = {r["id"] for r in rows if r["review"] == "keep"}
    success = {r["id"] for r in rows if r["outcome"] == "success"}
    for version in ("A", "B", "C"):
        lost, manual, extra = replay(rows, version)
        print(version, "ложный отсев", rate(len(lost), len(positive)),
              "в успешной группе", rate(len(success.intersection(lost)), len(success)),
              "сомнение", rate(len(manual), len(rows)), "лишний отбор", len(extra))
    for r in read_csv("fixtures.csv"):
        print(r["id"], *check_package(r["revision"], r["minimum"], r["maximum"], r["document"]))
    active, blocked, times = measure_queue(read_csv("queue.csv"), date(2030, 10, 7))
    print("WIP", len(active), "блокировки", blocked, "завершено", len(times),
          "медиана цикла", median(times) if times else "н/д")


if __name__ == "__main__":
    report()
    unittest.main(verbosity=2)
