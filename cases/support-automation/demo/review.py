"""Проверка синтетической разметки ответов. Модель и сеть не используются."""
import json
import sys
from pathlib import Path

FIXTURE = Path(__file__).with_name("answers.json")
ACTIONS = {"reply", "clarify", "transfer"}


def require(ok, text):
    if not ok:
        raise ValueError(text)


def assess(row, sources):
    """Фиксируем каждое нарушение, не останавливаясь на первом."""
    problems = []
    if row["action"] != row["expected"]:
        problems.append("action")
    key = row["citation"]
    if row["action"] == "reply":
        if key not in sources:
            problems.append("missing")
        else:
            source = sources[key]
            if source["line"] != row["line"]:
                problems.append("brand")
            if not source["current"]:
                problems.append("stale")
            if row["reference"] and key != row["reference"]:
                problems.append("reference")
        # Проверку смысла уже выполнил автор разметки.
        if not row["supported"]:
            problems.append("unsupported")
    elif key:
        problems.append("unexpected")
    return problems


def evaluate(data):
    cases, sources = data["cases"], data["sources"]
    result = []
    ids = set()
    for r in cases:
        key = r["id"]
        require(key and key not in ids, "Дубликат или пустой ID")
        ids.add(key)
        require(r["line"] in {"A", "B"}, key + " линия")
        require(r["action"] in ACTIONS and r["expected"] in ACTIONS, key + " действие")
        require(isinstance(r["supported"], bool), key + " разметка")
        require(bool(r["question"].strip() and r["answer"].strip()), key + " пустой текст")
        if r["expected"] == "reply":
            ref = sources.get(r["reference"])
            require(ref and ref["current"] is True and ref["line"] == r["line"],
                    key + " ошибка в эталонной статье")
        else:
            require(r["reference"] is None, key + " лишняя эталонная статья")
        result.append(dict(r, issues=assess(r, sources)))
    return result


def verify(data):
    result = evaluate(data)
    expected = {"Q02": ["brand", "reference"], "Q03": ["stale", "reference"],
                "Q05": ["action"], "Q07": ["action", "unsupported"]}
    require(len(result) == 8 and {r["id"] for r in result} == {f"Q{i:02}" for i in range(1,9)},
            "Неполный набор вопросов")
    require({r["id"]:r["issues"] for r in result if r["issues"]} == expected,
            "Проверьте контрольные примеры")
    r = next(row for row in result if row["id"]=="Q01")
    require(assess(dict(r,citation=None),data["sources"]) == ["missing"], "Нет ссылки")
    require(assess(dict(r,supported=False),data["sources"]) == ["unsupported"], "Нет основания")
    require(assess(dict(r,citation="K-03@1"),data["sources"]) == ["brand","reference"],"Чужая база")
    return result


if __name__ == "__main__":
    sample = json.loads(FIXTURE.read_text(encoding="utf-8-sig"))
    rows = verify(sample)
    if "--json" in sys.argv:
        print(json.dumps({**sample, "cases":rows},ensure_ascii=False))
    else:
        matches = sum(r["action"] == r["expected"] for r in rows)
        passed = sum(not r["issues"] for r in rows)
        print(f"Действие совпало: {matches}/{len(rows)}. Без замечаний: {passed}/{len(rows)}.")
        for row in rows:
            if row["issues"]:
                print(row["id"],", ".join(row["issues"]))
        print("Учебный выпуск остановлен." if passed < len(rows) else "Требуется проверка на стенде.")
