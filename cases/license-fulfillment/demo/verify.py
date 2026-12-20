"""Учебная сверка состава. Python 3.10+, стандартная библиотека, без отправки писем."""
import csv
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path

HERE = Path(__file__).resolve().parent
QUERY = (HERE / 'check.sql').read_text(encoding="utf-8-sig")


def read(name):
    with (HERE / (name + '.csv')).open(encoding="utf-8-sig", newline="") as src:
        return list(csv.DictReader(src))


def fixture(scenario):
    cases = [row for row in read('scenarios') if row['scenario'] == scenario]
    if len(cases) != 1:
        raise ValueError("Нужен один учебный сценарий")
    case = cases[0]
    need = [row for row in read('orders') if row['sale'] == case['sale']]
    found = [row for row in read('links') if row['scenario'] == scenario]
    return case, need, found


def check(scenario, decision="pending"):
    if decision not in ("pending", "yes", "no"):
        raise ValueError("Проверьте решение")
    case, need, found = fixture(scenario)
    with closing(sqlite3.connect(":memory:")) as db:
        db.row_factory = sqlite3.Row
        db.executescript("""
        CREATE TABLE expected(target TEXT, edition TEXT, units INTEGER CHECK(units>0),
                              PRIMARY KEY(target,edition));
        CREATE TABLE linked(id TEXT NOT NULL, target TEXT NOT NULL, edition TEXT NOT NULL);
        """)
        db.executemany("INSERT INTO expected VALUES (:target,:edition,:units)", need)
        db.executemany("INSERT INTO linked VALUES (:id,:target,:edition)", found)
        args = {k:int(case[k]) for k in ('product_ok', 'code_ok', 'known', 'warn')}
        result = dict(db.execute(QUERY, {**args, "decision":decision}).fetchone())
    result["draft"] = sorted(row["id"] for row in found) if result["status"] == "ready" else []
    return result


def launch(period, busy, invoice):
    """Отдельная иллюстрация двух поздних правил. Здесь нет резервирования."""
    if period not in ("2025", "2026"):
        raise ValueError("Неизвестный период")
    if busy:
        return "busy"
    if period == "2026" and not invoice:
        return "review"
    return "check"


class Checks(unittest.TestCase):
    def test_missing(self):
        r = check("missing")
        self.assertEqual((r["expected"],r["found"],r["missing"],r["status"]), (2,1,1,"stop"))

    def test_approval_is_not_a_fix(self):
        self.assertEqual(check("missing", "yes")["draft"], [])

    def test_warning(self):
        self.assertEqual(check("linked")["status"], "wait")

    def test_no_consent(self):
        self.assertEqual(check("linked", "no")["status"], "cancel")

    def test_accept(self):
        self.assertEqual(check("linked", "yes")["draft"], ["L01","L02"])

    def test_duplicate(self):
        r = check("duplicate", "yes")
        self.assertEqual((r["duplicates"], r["status"]), (1, "stop"))

    def test_equal_counts_wrong_target(self):
        r = check("same")
        self.assertEqual((r["expected"],r["found"],r["missing"],r["extra"]), (2,2,1,1))

    def test_pair(self):
        self.assertEqual(len(check("pair")["draft"]), 2)

    def test_edition(self):
        self.assertEqual(check("wrong_type")["status"], "stop")

    def test_product(self):
        self.assertEqual(check("wrong_item")["status"], "stop")

    def test_direct_without_device(self):
        self.assertEqual(check("software")["draft"], ["L01","L02"])

    def test_receiver(self):
        self.assertEqual(check("receiver")["draft"], ["L01"])
        self.assertEqual(check("no_code")["status"], "stop")

    def test_bundle(self):
        self.assertEqual(check("kit")["status"], "ready")
        self.assertEqual(check("unknown")["status"], "stop")

    def test_repeat(self):
        self.assertEqual(check("linked","yes"),check("linked","yes"))

    def test_busy(self):
        for version in ("2025","2026"):
            self.assertEqual(launch(version,True,True), "busy")

    def test_invoice(self):
        self.assertEqual(launch("2026",False,False), "review")
        self.assertEqual(launch("2026",False,True), "check")

    def test_no_retroactive_requirement(self):
        self.assertEqual(launch("2025",False,False), "check")


if __name__ == "__main__":
    for key in ("missing","linked","same","software","kit"):
        print(key,check(key))
    unittest.main(verbosity=2)
