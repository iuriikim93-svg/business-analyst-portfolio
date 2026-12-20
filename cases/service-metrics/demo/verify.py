"""Синтетический выпуск показателей. Запуск на Python 3.10+ без сети и внешних пакетов."""
import csv
import sqlite3
import unittest
from contextlib import closing
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

HERE = Path(__file__).resolve().parent
QUERY = (HERE / "metrics.sql").read_text(encoding="utf-8-sig")
SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE tickets(
    ticket_id TEXT PRIMARY KEY, created_at TEXT NOT NULL,
    current_team TEXT NOT NULL CHECK(current_team IN ('first','expert')),
    archive_team TEXT NOT NULL CHECK(archive_team IN ('first','expert')),
    rating INTEGER CHECK(rating BETWEEN 1 AND 5),
    rated_at TEXT, in_manual INTEGER NOT NULL CHECK(in_manual IN (0,1)),
    audit_complete INTEGER NOT NULL CHECK(audit_complete IN (0,1)),
    CHECK((rating IS NULL) = (rated_at IS NULL)),
    CHECK(rated_at IS NULL OR rated_at>=created_at)
);
CREATE TABLE events(
    event_id TEXT PRIMARY KEY, ticket_id TEXT NOT NULL REFERENCES tickets(ticket_id),
    kind TEXT NOT NULL CHECK(kind IN ('first','follow')), happened_at TEXT NOT NULL
);
"""


def load():
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    for table in ("tickets", "events"):
        with (HERE / (table + ".csv")).open(encoding="utf-8-sig", newline="") as src:
            rows = csv.reader(src)
            header = next(rows)
            if header != [r["name"] for r in db.execute(f"PRAGMA table_info({table})")]:
                raise ValueError(f"Проверьте поля {table}")
            slots = ",".join("?" for _ in header)
            db.executemany(f"INSERT INTO {table} VALUES ({slots})",
                           ([v or None for v in row] for row in rows))
    return db


def scenario(series, team="first", mode="standard", late=False, exclude=False):
    """Фиксированные интервалы для трёх разборов в книге."""
    limits = {
        "P": ("06-12", "06-14", "06-14"),
        "S": ("04-08", "04-15", "04-16"),
        "H": ("07-01", "07-05", "07-07" if mode == "current" else "07-05"),
    }
    start, end, day = limits[series]
    midnight = "T00:00:00"
    return dict(start="2030-" + start + midnight, team=team,
                sla_end="2030-" + ("06-13" if series == "P" and mode == "old" else end) + midnight,
                csat_end="2030-" + end + midnight,
                snapshot="2030-" + day + ("T15:00:00" if series == "P" and late else "T12:00:00"),
                exclude_day="2030-04-11" if exclude and series == "S" else "",
                historic=int(series == "H" and mode != "current"),
                manual=int(series == "H" and mode == "manual"))


def fraction(ok, total):
    if not total:
        return "н/д"
    pct = (Decimal(ok) * 100 / Decimal(total)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    return f"{ok}/{total} ({pct}%)".replace(".", ",")


def measure(db, **params):
    r = dict(db.execute(QUERY, params).fetchone())
    r["sla"] = None if r["missing"] else (r["first_ok"] + r["follow_ok"], 2 * r["n"])
    r["csat"] = (r["positive"], r["ratings"])
    return r


class Checks(unittest.TestCase):
    def setUp(self):
        self.db = load()
        self.addCleanup(self.db.close)

    def cut(self, *args, **kwargs):
        return measure(self.db, **scenario(*args, **kwargs))

    def test_calendar_boundaries(self):
        r = self.cut("S", exclude=True)
        self.assertEqual((r["n"], r["first_ok"], r["follow_ok"], r["clean"]), (4, 3, 3, 2))
        self.assertEqual((r["sla"], r["csat"]), ((6, 8), (2, 3)))

    def test_repeated_breach(self):
        r = self.cut("S", exclude=True)
        self.assertEqual((r["follow_events"], r["n"] - r["follow_ok"]), (3, 1))

    def test_incident_by_creation_not_event(self):
        a, b = self.cut("S", exclude=True), self.cut("S")
        self.assertEqual((a["excluded_tickets"], a["excluded_ratings"]), (1, 1))
        self.assertEqual((b["sla"], b["csat"]), ((6, 10), (3, 4)))

    def test_no_ratings(self):
        r = self.cut("S", team="expert")
        self.assertEqual((r["sla"], r["csat"]), ((3, 4), (0, 0)))
        self.assertEqual(fraction(*r["csat"]), "н/д")

    def test_real_zero(self):
        self.db.execute("UPDATE tickets SET rating=1, rated_at='2030-04-14T00:00:00' WHERE ticket_id='S09'")
        self.assertEqual(self.cut("S", team="expert")["csat"], (0, 1))

    def test_old_period(self):
        a, b = self.cut("P", mode="old"), self.cut("P")
        self.assertEqual((a["sla"], a["csat"]), ((2, 2), (1, 2)))
        self.assertEqual((b["sla"], b["csat"]), ((5, 6), (1, 2)))

    def test_late_events(self):
        a, b = self.cut("P"), self.cut("P", late=True)
        self.assertEqual((a["n"], b["n"], b["sla"], b["csat"]), (3, 3, (4, 6), (2, 3)))

    def test_exact_snapshot(self):
        args = scenario("P")
        args["snapshot"] = "2030-06-14T13:00:00"
        r = measure(self.db, **args)
        self.assertEqual((r["sla"], r["csat"]), ((4, 6), (1, 2)))

    def test_history(self):
        for mode, sla, csat in (("current",(3,4),(1,2)), ("manual",(5,6),(1,1)),
                                ("standard",(5,6),(1,2))):
            with self.subTest(mode=mode):
                r = self.cut("H", mode=mode)
                self.assertEqual((r["sla"], r["csat"]), (sla, csat))

    def test_missing_audit(self):
        self.db.execute("UPDATE tickets SET audit_complete=0 WHERE ticket_id='S01'")
        self.assertIsNone(self.cut("S")["sla"])

    def test_invalid_key(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO events SELECT * FROM events LIMIT 1")

    def test_unknown_team(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("UPDATE tickets SET current_team='new' WHERE ticket_id='P01'")

    def test_weighted_total(self):
        self.assertEqual(self.cut("S", team="all")["sla"], (9, 14))
        self.assertEqual(fraction(9,14), "9/14 (64,3%)")

    def test_highest_rating_is_not_csat(self):
        r = self.cut("S", exclude=True)
        self.assertEqual((r["fives"], r["positive"], r["ratings"]), (1, 2, 3))


if __name__ == "__main__":
    with closing(load()) as connection:
        for series, options in [("P", {"mode": "old"}), ("P", {}), ("P", {"late": True}),
                                ("S", {"exclude": True}), ("S", {}), ("S", {"team": "expert"}),
                                ("H", {"mode": "current"}), ("H", {"mode": "manual"}), ("H", {})]:
            row = measure(connection, **scenario(series, **options))
            print(series, options, "SLA", fraction(*row["sla"]) if row["sla"] else "неполный журнал",
                  "CSAT", fraction(*row["csat"]) if row["ratings"] else "Оценок нет")
    unittest.main(verbosity=2)
