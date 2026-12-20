"""Проверка синтетического журнала. Запуск на Python 3.10+ без внешних пакетов."""
import csv
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path

HERE = Path(__file__).resolve().parent
QUERY = (HERE / 'audit.sql').read_text(encoding="utf-8-sig")


def read(name):
    with (HERE / (name + '.csv')).open(encoding="utf-8-sig", newline="") as src:
        return list(csv.DictReader(src))


def audit(scope="all", hours=24, cutoff=2040, add_out=()):
    if scope not in ("all", "external") or hours <= 0 or cutoff < 2040:
        raise ValueError("Неверные параметры учебного примера")
    with closing(sqlite3.connect(":memory:")) as db:
        db.row_factory = sqlite3.Row
        db.executescript("""
        CREATE TABLE legs(
          leg_id TEXT PRIMARY KEY, entry_id TEXT NOT NULL, contact TEXT NOT NULL,
          kind TEXT CHECK(kind IN ('external','internal')), stage TEXT NOT NULL,
          finish_min INTEGER NOT NULL, answered INTEGER CHECK(answered IN (0,1)));
        CREATE TABLE outgoing(
          out_id TEXT PRIMARY KEY, contact TEXT NOT NULL,
          start_min INTEGER NOT NULL, answered INTEGER CHECK(answered IN (0,1)));
        """)
        for table in ("legs", "outgoing"):
            rows = read(table)
            keys = [x["name"] for x in db.execute(f"PRAGMA table_info({table})")]
            if list(rows[0]) != keys:
                raise ValueError(f"Ошибка колонок файла {table}")
            slots = ",".join("?" for _ in keys)
            db.executemany(f"INSERT INTO {table} VALUES ({slots})",
                           ([row[k] for k in keys] for row in rows))
        db.executemany("INSERT INTO outgoing VALUES (?,?,?,?)", add_out)
        return dict(db.execute(QUERY, dict(scope=scope, window_min=hours*60, cutoff=cutoff)).fetchone())


def coverage(variant):
    windows = {"central": [(9, 18)], "east": [(2, 11)],
               "both": [(2, 11), (9, 18)], "middle": [(7, 16)]}[variant]
    buckets = {int(r["hour"]): int(r["calls"]) for r in read("shifts")}
    assert set(buckets) == set(range(24))
    seen = sum(n for h, n in buckets.items() if any(a <= h < b for a, b in windows))
    overlap = sum(n for h, n in buckets.items() if sum(a <= h < b for a, b in windows) > 1)
    return seen, sum(buckets.values()), overlap


def route(owner, region, product, accepted):
    receiver = "manager" if owner else "region" if region else "product" if product else "first"
    result = "clarify" if receiver == "first" else "handoff" if accepted else "task"
    return receiver, result


class Checks(unittest.TestCase):
    def test_group_before_filter(self):
        r = audit()
        self.assertEqual((r["incoming"], r["received"], r["missed"]), (7, 2, 5))

    def test_lost_transfer(self):
        r = audit("external")
        self.assertEqual((r["received"], r["missed"]), (1, 6))

    def test_stage(self):
        r = audit()
        self.assertEqual((r["menu"], r["queue"], r["ring"]), (1, 2, 2))
        self.assertEqual(r["menu"]+r["queue"]+r["ring"], r["missed"])

    def test_window(self):
        r = audit()
        self.assertEqual((r["eligible"], r["matched"], r["matched_answer"]), (4, 3, 2))

    def test_distinct(self):
        r = audit()
        self.assertEqual((r["out_calls"], r["out_answer"]), (2, 1))

    def test_complete_even_if_match_visible(self):
        r = audit(cutoff=3480)
        self.assertEqual((r["eligible"], r["matched"], r["out_calls"]), (5, 4, 3))

    def test_one_hour(self):
        r = audit(hours=1)
        self.assertEqual((r["eligible"], r["matched"], r["matched_answer"]), (5, 2, 1))

    def test_plus_five_minutes(self):
        self.assertEqual(audit(hours=25, cutoff=3480)["matched"], 5)

    def test_lower_edge(self):
        self.assertEqual(audit(add_out=[("X", "C03", 560, 1)])["matched"], 3)

    def test_upper_edge(self):
        self.assertEqual(audit(add_out=[("X", "C03", 560+1440, 1)])["matched"], 4)

    def test_no_double_count(self):
        r = audit(add_out=[("X", "C02", 800, 1)])
        self.assertEqual((r["matched"], r["out_calls"]), (3, 3))

    def test_unique_keys(self):
        with self.assertRaises(sqlite3.IntegrityError):
            audit(add_out=[("O01", "C02", 800, 1)])

    def test_shifts(self):
        self.assertEqual(coverage("central"), (60, 100, 0))
        self.assertEqual(coverage("both"), (96, 100, 18))

    def test_priority(self):
        self.assertEqual(route(True, True, True, True), ("manager", "handoff"))
        self.assertEqual(route(False, True, True, True), ("region", "handoff"))
        self.assertEqual(route(False, False, True, True), ("product", "handoff"))

    def test_fallback(self):
        self.assertEqual(route(False, False, False, True), ("first", "clarify"))
        self.assertEqual(route(True, True, False, False), ("manager", "task"))


if __name__ == "__main__":
    print("Контрольный срез:", audit())
    print("Две смены:", coverage("both"))
    unittest.main(verbosity=2)
