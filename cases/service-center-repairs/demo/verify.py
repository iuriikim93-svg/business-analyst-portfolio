"""Синтетическая проверка. Только локальные CSV, Python 3.9+."""
import csv
from datetime import date
from pathlib import Path
import unittest

BASE = Path(__file__).resolve().parent
START, END = date(2030, 8, 1), date(2030, 9, 1)


def load(name):
    with (BASE / name).open(encoding="utf-8-sig", newline="") as src:
        return list(csv.DictReader(src))


def distinct(rows, key):
    index = {}
    for row in rows:
        identity = row[key]
        if not identity or (identity in index and row != index[identity]):
            raise ValueError(f"Проверьте ключ и версии записи {identity!r}")
        index[identity] = row
    return index.values()


def repairs(rows):
    incoming, closed, errors = set(), set(), set()
    for r in distinct(rows, "repair_id"):
        rid = r["repair_id"]
        accepted, issued, docs, stop = (
            date.fromisoformat(r[k]) if r[k] else None
            for k in ("accepted_at", "issued_at", "documents_at", "closed_at")
        )
        if not accepted:
            errors.add(rid)
            continue
        if START <= accepted < END:
            incoming.add(rid)
        if stop and START <= stop < END:
            if issued and docs and accepted <= issued <= stop and accepted <= docs <= stop:
                closed.add(rid)
            else:
                errors.add(rid)
    return incoming, closed, errors


def triage(rows):
    groups = {k: set() for k in ("remote", "local", "refer", "unknown")}
    for row in distinct(rows, "ticket_id"):
        for key in ("confirmed", "window_elapsed", "referred_again", "is_test"):
            if row[key] not in ("0", "1"):
                raise ValueError(key)
        if row["is_test"] == "1":
            continue
        outcome = row["decision"]
        if outcome not in groups:
            raise ValueError(outcome)
        if row["referred_again"] == "1":
            outcome = "refer"
        elif outcome in ("remote", "local") and (
            row["confirmed"] != "1" or row["window_elapsed"] != "1"
        ):
            outcome = "unknown"
        groups[outcome].add(row["ticket_id"])
    return groups


def share(n, total):
    if not total:
        return "н/д"
    return f"{n}/{total} = {100 * n / total:.1f}%".replace(".", ",")


def knowledge(rows):
    all_count = included = 0
    omitted = []
    for row in distinct(rows, "batch"):
        count = int(row["articles"])
        if count < 0 or row["in_formula"] not in ("0", "1"):
            raise ValueError(row["batch"])
        all_count += count
        if row["in_formula"] == "1":
            included += count
        else:
            omitted.append(row["batch"])
    return all_count, included, omitted


def warranty_points(days):
    if days < 0:
        raise ValueError(days)
    return 100 if days <= 4 else 80 if days <= 8 else 50


class Checks(unittest.TestCase):
    def test_calendar_window(self):
        incoming, closed, errors = repairs(load("repairs.csv"))
        self.assertEqual(incoming, {f"R0{i}" for i in range(2, 10)})
        self.assertEqual(closed, {"R01", "R02", "R07", "R08"})
        self.assertEqual(errors, {"R09"})
        self.assertEqual(closed & incoming, {"R02", "R07", "R08"})

    def test_repeated_row_and_conflict(self):
        rows = load("repairs.csv")
        self.assertEqual(repairs(rows), repairs(rows + [rows[1]]))
        with self.assertRaises(ValueError):
            repairs(rows + [dict(rows[1], closed_at="2030-08-05")])

    def test_release_after_closure(self):
        row = dict(load("repairs.csv")[1], issued_at="2030-08-06")
        self.assertEqual(repairs([row])[2], {"R02"})

    def test_diagnosis(self):
        g = triage(load("triage.csv"))
        self.assertEqual(g["remote"], {"T-101"})
        self.assertEqual(g["local"], {"T-104"})
        self.assertEqual(g["refer"], {"T-102", "T-103", "T-106"})
        self.assertEqual(g["unknown"], {"T-105", "T-107"})
        self.assertEqual(share(0, 0), "н/д")

    def test_unconfirmed(self):
        r = dict(load("triage.csv")[0], confirmed="0")
        self.assertEqual(triage([r])["unknown"], {"T-101"})

    def test_tariff_boundaries(self):
        self.assertEqual([warranty_points(d) for d in (4, 5, 8, 9)], [100, 80, 80, 50])

    def test_formula_range(self):
        self.assertEqual(knowledge(load("knowledge.csv")), (9, 6, ["K04", "K05"]))


def report():
    incoming, closed, errors = repairs(load("repairs.csv"))
    g = triage(load("triage.csv"))
    solved = g["remote"] | g["local"]
    decided = solved | g["refer"]
    total, included, omitted = knowledge(load("knowledge.csv"))
    print(f"Август 2030. Принято {len(incoming)}. Закрыто {len(closed)}:", *sorted(closed))
    print("Закрытия входящего потока:", share(len(incoming & closed), len(incoming)))
    print("Проверить документы и выдачу:", *sorted(errors))
    print("Решено без направления:", share(len(solved), len(decided)))
    print("Охват решениями:", share(len(decided), len(decided | g["unknown"])))
    print(f"Статьи. Всего {total}, в формуле {included}. Вне диапазона:", *omitted)


if __name__ == "__main__":
    report()
    unittest.main(verbosity=2)
