"""Повторяемые учебные проверки. Python 3.10+, только стандартная библиотека."""
from collections import defaultdict
import csv
from datetime import datetime, timedelta
from pathlib import Path
import unittest

BASE = Path(__file__).resolve().parent
SLOTS = {(w, p) for w in ("early", "late") for p in ("optics", "software")}
CUTOFF = datetime(2030, 8, 1, 12)
WINDOW = timedelta(minutes=30)


def load(filename):
    with (BASE / filename).open(encoding="utf-8-sig", newline="") as src:
        return list(csv.DictReader(src))


def coverage(leave=(), trained=()):
    team = load("skills.csv")
    active = [r for r in team if r["agent"] not in leave and
              (r["independent"] == "1" or r["agent"] in trained)]
    slots = {(r["window"], r["profile"]) for r in active}
    count = len({r["agent"] for r in active})
    return count, SLOTS - slots, count >= 7 and SLOTS <= slots


def contacts(rows, cutoff=CUTOFF):
    """В выборке уже задан ключ эпизода. Строгий срез без будущих событий."""
    groups = defaultdict(list)
    for row in rows:
        at = datetime.fromisoformat(row["at"])
        if at <= cutoff:
            groups[row["episode"]].append((at, row["event"]))
    result = {}
    for key, events in groups.items():
        events.sort()
        start, first = events[0]
        if first != "missed":
            raise ValueError(f"{key}: нет исходного пропуска")
        end = start + WINDOW
        if end > cutoff:
            result[key] = "pending"
            continue
        found = [(at, event) for at, event in events if start < at <= end
                 and event in {"inbound_connected", "outbound_connected"}]
        if not found:
            result[key] = "no_contact"
        elif len({event for at, event in found if at == found[0][0]}) > 1:
            raise ValueError(f"{key}: неоднозначное направление первого разговора")
        else:
            result[key] = found[0][1]
    return result


def rating(rows):
    counts = [(int(r["excellent"]), int(r["other"])) for r in rows]
    if any(min(a, b) < 0 for a, b in counts):
        raise ValueError("Отрицательное количество оценок")
    total = sum(a + b for a, b in counts)
    return sum(a for a, _ in counts) / total if total else None


class Tests(unittest.TestCase):
    def test_staff_count_does_not_cover_skill(self):
        self.assertEqual(coverage(["E1"]), (7, {("early", "optics")}, False))

    def test_other_transfer(self):
        self.assertEqual(coverage(["E5"]), (7, set(), True))

    def test_trainee_not_ready(self):
        self.assertEqual(coverage(["E1", "E5"])[0], 6)
        self.assertFalse(coverage(["E1", "E5"], ["N2"])[2])

    def test_correct_successor(self):
        self.assertEqual(coverage(["E1", "E5"], ["N1"]), (7, set(), True))

    def test_first_success_and_pending(self):
        self.assertEqual(contacts(reversed(load("calls.csv"))), {
            "A": "inbound_connected", "B": "outbound_connected",
            "C": "no_contact", "D": "inbound_connected", "E": "pending"})

    def test_end_of_window_included(self):
        rows = [r for r in load("calls.csv") if r["episode"] == "E"]
        rows[-1]["at"] = "2030-08-01T12:20"
        self.assertEqual(contacts(rows, CUTOFF + WINDOW)["E"], "outbound_connected")
        rows[-1]["at"] = "2030-08-01T12:21"
        self.assertEqual(contacts(rows, CUTOFF + WINDOW)["E"], "no_contact")

    def test_ambiguous(self):
        rows = load("calls.csv")
        with self.assertRaises(ValueError):
            contacts(rows + [dict(rows[1], event="outbound_connected")])

    def test_weighted_rating(self):
        self.assertAlmostEqual(rating(load("ratings.csv")), 45 / 55)
        self.assertIsNone(rating([]))


if __name__ == "__main__":
    for leave, trained in [(["E1"], []), (["E5"], []), (["E1", "E5"], ["N1"])]:
        print("Перевод", leave, "допуск", trained, "результат", coverage(leave, trained))
    print("Контакт:", contacts(load("calls.csv")))
    print("Доля отличных оценок:", f"{rating(load('ratings.csv')):.1%}")
    unittest.main(verbosity=2)
