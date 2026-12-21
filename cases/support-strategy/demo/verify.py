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


def transfer_decision(agent, *, consent, trial_accepted, handover_complete,
                      receiving_team_ready, protected_time=False, trained=()):
    """Учебная модель. Совмещение оставляет прежнюю смену за сотрудником.

    protected_time означает согласованное время вне смены, правило
    приоритетов и срок пересмотра. Готовность кандидата и подтверждение
    передачи обязанностей устанавливают участники, а не скрипт.
    """
    team = load("skills.csv")
    active = {r["agent"] for r in team if r["independent"] == "1"}
    trainees = {r["agent"] for r in team if r["independent"] != "1"}
    trained = set(trained)
    if agent not in active or not trained <= trainees:
        raise ValueError("Проверьте код инженера и допуски сменщиков")
    if not consent:
        return "Не начинать переход"
    if not trial_accepted:
        return "Обучение"
    _, _, covered = coverage([agent], trained)
    if covered and handover_complete and receiving_team_ready:
        return "Согласовать перевод"
    if protected_time:
        return "Совмещение"
    return "Отложить"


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
    def decision(self, **changes):
        options = dict(consent=True, trial_accepted=True, handover_complete=True,
                       receiving_team_ready=True)
        return transfer_decision("E1", **{**options, **changes})

    def test_no_consent(self):
        self.assertEqual(self.decision(consent=False, trained=["N1"]),
                         "Не начинать переход")

    def test_trial_before_transfer(self):
        self.assertEqual(self.decision(trial_accepted=False, trained=["N1"]),
                         "Обучение")

    def test_protected_time_only(self):
        self.assertEqual(self.decision(trained=["N2"], handover_complete=False,
                                       protected_time=True), "Совмещение")
        self.assertEqual(self.decision(trained=["N2"], handover_complete=False),
                         "Отложить")

    def test_coverage_is_not_handover(self):
        self.assertEqual(self.decision(trained=["N1"], handover_complete=False),
                         "Отложить")
        self.assertEqual(self.decision(trained=["N1"], receiving_team_ready=False),
                         "Отложить")

    def test_ready_for_transfer(self):
        self.assertEqual(self.decision(trained=["N1"]), "Согласовать перевод")

    def test_unknown_trainee(self):
        with self.assertRaises(ValueError):
            self.decision(trained=["N9"])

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
    for trained, handover, protected in [(["N2"], False, True), (["N1"], True, False)]:
        decision = transfer_decision(
            "E1", consent=True, trial_accepted=True, trained=trained,
            handover_complete=handover, receiving_team_ready=True, protected_time=protected)
        print("E1, сменщик", trained[0], "решение:", decision)
    print("Контакт:", contacts(load("calls.csv")))
    print("Доля отличных оценок:", f"{rating(load('ratings.csv')):.1%}")
    unittest.main(verbosity=2)
