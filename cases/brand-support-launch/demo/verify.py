"""Учебная приёмка поддержки. Python 3.10+, стандартная библиотека."""
import csv
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path

HERE = Path(__file__).resolve().parent
QUERY = (HERE / 'review.sql').read_text(encoding="utf-8-sig")


def read(name):
    with (HERE / (name + '.csv')).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def evaluate(points):
    with closing(sqlite3.connect(":memory:")) as db:
        db.row_factory = sqlite3.Row
        db.execute("CREATE TABLE checks(item TEXT PRIMARY KEY, desired TEXT, observed TEXT)")
        db.executemany("INSERT INTO checks VALUES (?,?,?)", points)
        return dict(db.execute(QUERY).fetchone())


def message(rule="B", recipient="A", document=None):
    return evaluate([("entry","yes","yes"), ("line","N","N"),
                     ("owner",rule,recipient), ("article","yes",document)])


def shift(mode, fact, result):
    required = {"main":"B", "cover":"A", "closed":"form"}[mode]
    return evaluate([("route", required, fact), ("outcome","yes",result)])


def materials(guest, brand, next_step):
    return evaluate([("access","yes",guest), ("model","N",brand), ("help","yes",next_step)])


def repeat(version, cutoff):
    """Только события выбранной версии. Два входа, по четыре критерия."""
    plan = [r for r in read("rules") if r["version"] == version]
    if not plan:
        raise ValueError("Нет ожидаемой версии")
    events = [r for r in read("observations") if r["version"] == version
              and int(r["step"]) <= cutoff]
    points = []
    for expected in plan:
        channel = expected["channel"]
        rows = [r for r in events if r["channel"] == channel]
        row = max(rows, key=lambda x:int(x["step"]), default={})
        for k in ("delivery","line_name","recipient","reply"):
            points.append((channel+"."+k, expected[k] or None, row.get(k) or None))
    return evaluate(points)


class Checks(unittest.TestCase):
    def test_baseline(self):
        r = message()
        self.assertEqual((r["passed"], r["tested"], r["unverified"], r["status"]),
                         (2, 3, 1, "fail"))

    def test_observation_without_rule(self):
        r = message(None,"A","yes")
        self.assertEqual((r["passed"], r["unverified"], r["status"]), (3,1,"open"))

    def test_unknown_both(self):
        self.assertEqual(message(None,None,None)["unverified"], 2)

    def test_reply_does_not_test_article(self):
        self.assertEqual(message("B","B")["status"], "open")

    def test_valid(self):
        self.assertEqual(message("B","B","yes")["status"], "pass")

    def test_mismatch_beats_unknown(self):
        self.assertEqual(message(None,"B","no")["status"], "fail")

    def test_substitute(self):
        self.assertEqual(shift("cover","A","yes")["status"], "pass")
        self.assertEqual(shift("main","A","yes")["status"], "fail")

    def test_no_operator(self):
        self.assertEqual(shift("closed","form","no")["status"], "fail")
        self.assertEqual(shift("closed","form","yes")["status"], "pass")

    def test_unverified_return(self):
        self.assertEqual(shift("closed","form",None)["status"], "open")

    def test_materials(self):
        self.assertEqual(materials("yes","N","yes")["status"], "pass")
        self.assertEqual(materials("no","N","yes")["status"], "fail")
        self.assertEqual(materials("yes","other","yes")["status"], "fail")
        self.assertEqual(materials("yes","N",None)["status"], "open")

    def test_previous_version(self):
        self.assertEqual(repeat("v1", 3)["status"], "fail")

    def test_changed_only(self):
        r = repeat("v2", 1)
        self.assertEqual((r["tested"], r["unverified"], r["status"]), (0, 8, "open"))

    def test_only_one_route(self):
        r = repeat("v2",2)
        self.assertEqual((r["tested"],r["passed"],r["status"]), (4,4,"open"))

    def test_retested(self):
        r = repeat("v2",3)
        self.assertEqual((r["passed"],r["status"]), (8,"pass"))

    def test_empty(self):
        self.assertEqual(evaluate([])["status"], "open")

    def test_wrong_version(self):
        with self.assertRaises(ValueError):
            repeat("v3",1)

    def test_duplicate(self):
        with self.assertRaises(sqlite3.IntegrityError):
            evaluate([("entry","yes","yes"),("entry","yes","no")])


if __name__ == "__main__":
    print("Первый пример", message())
    for step in (1,2,3):
        print("Новая версия, шаг", step, repeat("v2", step))
    unittest.main(verbosity=2)
