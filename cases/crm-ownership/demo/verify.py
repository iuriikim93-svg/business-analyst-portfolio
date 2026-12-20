"""Воспроизводимый аудит синтетических снимков. Python 3.10+, стандартная библиотека."""
import csv
import sqlite3
import unittest
from collections import Counter
from contextlib import closing
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCHEMA = """
CREATE TABLE baseline (
    kind TEXT NOT NULL, id TEXT NOT NULL, channel TEXT NOT NULL, owner TEXT NOT NULL,
    ready INTEGER CHECK (ready IN (0,1)), PRIMARY KEY(kind,id)
);
CREATE TABLE followup (
    kind TEXT NOT NULL, id TEXT NOT NULL, owner TEXT, record_state TEXT NOT NULL,
    accepted INTEGER CHECK (accepted IN (0,1)), PRIMARY KEY(kind,id)
);
CREATE TABLE users (
    owner TEXT PRIMARY KEY, role TEXT NOT NULL, active INTEGER CHECK (active IN (0,1))
);
"""
QUERY = (HERE / 'audit.sql').read_text(encoding='utf-8-sig')
NEW = """
SELECT f.kind, f.id, u.active, u.role
FROM followup AS f
LEFT JOIN users AS u ON f.owner = u.owner
WHERE NOT EXISTS (
    SELECT 1 FROM baseline AS b WHERE b.kind = f.kind AND b.id = f.id
)
"""


def load():
    db = sqlite3.connect(':memory:')
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    for table in ('users', 'baseline', 'followup'):
        with (HERE / (table + '.csv')).open(encoding='utf-8-sig', newline='') as src:
            reader = csv.reader(src)
            header = next(reader)
            expected = [r['name'] for r in db.execute(f'PRAGMA table_info({table})')]
            if header != expected:
                raise ValueError(f'Некорректная структура {table}')
            slots = ','.join('?' for _ in header)
            db.executemany(f'INSERT INTO {table} VALUES ({slots})', reader)
    return db


def summary(db):
    rows = db.execute(QUERY).fetchall()
    result = Counter(r['outcome'] for r in rows)
    result['base'] = len(rows)
    for flag in ('moved', 'strict_manager', 'confirmed', 'inactive'):
        result[flag] = sum(r[flag] for r in rows)
    new = db.execute(NEW).fetchall()
    result['new'] = len(new)
    result['new_inactive'] = sum(r['active'] == 0 for r in new)
    result['new_sales'] = sum(r['active'] == 1 and r['role'] in ('manager', 'sales_head') for r in new)
    return result


def share(n, total):
    return f'{n}/{total} = {100*n/total:.1f}%'.replace('.', ',') if total else 'н/д'


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.db = load()
        self.addCleanup(self.db.close)

    def test_partition(self):
        s = summary(self.db)
        names = ('sales', 'service', 'other', 'same', 'deleted', 'unverified')
        self.assertEqual([s[k] for k in names], [3, 3, 1, 4, 1, 0])
        self.assertEqual(sum(s[k] for k in names), s['base'])
        self.assertEqual(s['moved'], 7)

    def test_key_includes_type(self):
        rows = [r for r in self.db.execute(QUERY) if r['id'] == '01']
        self.assertEqual({r['kind']: r['outcome'] for r in rows},
                         {'contact': 'sales', 'company': 'other'})

    def test_service_move_is_not_sales(self):
        self.db.execute("UPDATE followup SET owner='neutral' WHERE kind='contact' AND id='06'")
        s = summary(self.db)
        self.assertEqual((s['moved'], s['sales'], s['base']), (8, 3, 12))

    def test_active_role(self):
        self.db.execute("UPDATE users SET active=0 WHERE owner='head'")
        s = summary(self.db)
        self.assertEqual((s['sales'], s['inactive'], s['strict_manager']), (2, 1, 2))

    def test_missing_is_not_deleted(self):
        self.db.execute("DELETE FROM followup WHERE kind='contact' AND id='03'")
        s = summary(self.db)
        self.assertEqual((s['unverified'], s['deleted'], s['base']), (1, 1, 12))

    def test_unknown_owner(self):
        self.db.execute("UPDATE followup SET owner='unknown' WHERE kind='contact' AND id='03'")
        self.assertEqual(summary(self.db)['unverified'], 1)

    def test_new_records(self):
        s = summary(self.db)
        self.assertEqual((s['new'], s['new_inactive'], s['new_sales']), (5, 1, 3))

    def test_owner_is_not_acceptance(self):
        s = summary(self.db)
        self.assertEqual((s['sales'], s['confirmed'], s['strict_manager']), (3, 2, 2))
        self.db.execute("UPDATE followup SET accepted=1 WHERE kind='contact' AND id='02'")
        self.assertEqual(summary(self.db)['confirmed'], 2)

    def test_duplicate_key(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute('INSERT INTO followup SELECT * FROM followup LIMIT 1')

    def test_zero_base(self):
        self.assertEqual(share(0, 0), 'н/д')


if __name__ == '__main__':
    with closing(load()) as connection:
        data = summary(connection)
        for key in ('moved', 'sales', 'strict_manager', 'confirmed'):
            print(key, share(data[key], data['base']))
        print('new_inactive', share(data['new_inactive'], data['new']))
    unittest.main(verbosity=2)
