"""Учебный пример контроля качества. Только синтетические данные, Python 3.10+."""
import csv
import sqlite3
import unittest
from collections import Counter
from contextlib import closing
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

HERE = Path(__file__).resolve().parent
SQL = (HERE / "audit.sql").read_text(encoding="utf-8-sig")


def read(name):
    with (HERE / name).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def percent(score, count):
    if not count:
        return None
    return (Decimal(score) * 100 / (6 * count)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


def audit(mode="short", last=3):
    """Сверяем состав строк и баллы. Порог по разности процентов не нужен."""
    rows = read("cards.csv")
    if type(last) is not int or last not in (3, 5, 6):
        raise ValueError("Недопустимый учебный балл")
    entries = [(r["id"], last if r["id"] == "E08" else int(r["points"])) for r in rows]
    if mode not in ("short", "full", "copy"):
        raise ValueError("Неизвестный вариант сводной")
    sent = entries[:] if mode == "full" else entries[:-1]
    if mode == "copy":
        sent.append(entries[0])
    with closing(sqlite3.connect(":memory:")) as db:
        db.row_factory = sqlite3.Row
        db.executescript("""
        CREATE TABLE approved(id TEXT PRIMARY KEY, score INTEGER NOT NULL CHECK(score BETWEEN 0 AND 6));
        CREATE TABLE summary(id TEXT NOT NULL, score INTEGER NOT NULL CHECK(score BETWEEN 0 AND 6));
        """)
        db.executemany("INSERT INTO approved VALUES (?,?)", entries)
        db.executemany("INSERT INTO summary VALUES (?,?)", sent)
        return dict(db.execute(SQL).fetchone())


def assign(has_reserve=True, extra=False):
    """Учебная квота. Кандидат в отдельном разборе не заполняет нехватку."""
    items = read("candidates.csv")
    if len(set(r["id"] for r in items)) != len(items):
        raise ValueError("Повтор ID")
    quota = Counter({("A", "text"): 1, ("A", "call"): 1, ("B", "text"): 1})
    valid, changes, outside = [], [], []
    for r in items:
        if r["route"] == "special":
            outside.append(r["id"])
            continue
        if r["route"] == "reserve" and not has_reserve:
            continue
        if r["route"] == "additional" and not extra:
            continue
        key = (r["agent"], r["channel"])
        if r["eligible"] != "1":
            continue
        if quota[key] > 0:
            quota[key] -= 1
            valid.append(r["id"])
            if r["route"] == "reserve":
                changes.append(("Q02", r["id"], "Непригодная запись"))
    return valid, +quota, changes, outside


def draft(kind="ok", confirmed=False):
    """Учебная проверка контракта для Q01. Подтверждение всегда отдельное."""
    item = {"id": "Q01", "version": "R1", "scores": [1, 2, 1],
            "reason": "Есть список, но нет срока и обещания вернуться."}
    patch = {"ok": {}, "other": {"id": "Q05"}, "revision": {"version": "R2"},
             "range": {"scores": [3, 2, 1]}, "empty": {"reason": ""},
             "incomplete": {"scores": [1, 2]}}
    item.update(patch[kind])
    scores = item["scores"]
    if (item["id"] != "Q01" or item["version"] != "R1" or len(scores) != 3
            or any(type(x) is not int or not 0 <= x <= 2 for x in scores)):
        return "Отклонён", None
    if min(scores) < 2 and not item["reason"].strip():
        return "Нужно основание", None
    return ("Подтверждён", sum(scores)) if confirmed else ("Черновик", None)


class Checks(unittest.TestCase):
    def test_short(self):
        r = audit()
        self.assertEqual((r["a_sum"], r["s_sum"], r["missing"]), (38, 35, 1))

    def test_correct(self):
        self.assertEqual(audit("full")["can_send"], 1)

    def test_equal_average(self):
        r = audit("short", 5)
        self.assertEqual(percent(r["a_sum"], r["a_n"]), percent(r["s_sum"], r["s_n"]))
        self.assertFalse(r["can_send"])

    def test_equal_count(self):
        r = audit("copy", 5)
        self.assertEqual((r["a_n"], r["s_n"], r["duplicates"], r["can_send"]), (8, 8, 1, 0))

    def test_direction(self):
        r = audit("short", 6)
        self.assertLess(percent(r["s_sum"], r["s_n"]), percent(r["a_sum"], r["a_n"]))

    def test_no_result(self):
        self.assertIsNone(percent(0, 0))

    def test_replacement(self):
        ids, _, log, _ = assign()
        self.assertEqual(ids, ["Q01", "Q04"])
        self.assertEqual(log[0][:2], ("Q02", "Q04"))

    def test_shortage(self):
        ids, needs, _, _ = assign(False)
        self.assertEqual((ids, sum(needs.values())), (["Q01"], 2))

    def test_same_agent_and_channel(self):
        self.assertEqual(assign()[1], Counter({("B", "text"): 1}))
        self.assertEqual(assign(True, True)[0], ["Q01", "Q04", "Q06"])

    def test_special(self):
        self.assertEqual(assign()[3], ["Q03"])

    def test_bad_draft(self):
        for k in ("other", "revision", "range", "incomplete"):
            with self.subTest(k=k):
                self.assertEqual(draft(k, True), ("Отклонён", None))

    def test_evidence(self):
        self.assertEqual(draft("empty", True), ("Нужно основание", None))

    def test_confirmation(self):
        self.assertEqual(draft(), ("Черновик", None))
        self.assertEqual(draft(confirmed=True), ("Подтверждён", 4))

    def test_report_for_a(self):
        self.assertEqual(percent(draft(confirmed=True)[1] + 5, 2), Decimal("75.0"))


if __name__ == "__main__":
    for variant in ("short", "copy", "full"):
        print(variant, audit(variant))
    print("Набор:", assign())
    unittest.main(verbosity=2)
