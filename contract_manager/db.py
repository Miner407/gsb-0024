import sqlite3
import os
from datetime import datetime

DB_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
DB_PATH = os.path.join(DB_DIR, "contracts.db")

VALID_RENEWAL_STATUSES = ("active", "pending", "renewed", "terminated")

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS contracts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    counterparty TEXT NOT NULL,
    manager TEXT NOT NULL,
    start_date TEXT NOT NULL,
    end_date TEXT NOT NULL,
    amount REAL NOT NULL,
    renewal_status TEXT NOT NULL DEFAULT 'active',
    attachment_path TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""


def _get_connection(db_path=None):
    if db_path is None:
        os.makedirs(DB_DIR, exist_ok=True)
        db_path = DB_PATH
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path=None):
    conn = _get_connection(db_path)
    conn.execute(CREATE_TABLE_SQL)
    conn.commit()
    conn.close()


def add_contract(name, counterparty, manager, start_date, end_date, amount,
                 renewal_status="active", attachment_path="", db_path=None):
    conn = _get_connection(db_path)
    now = datetime.now().isoformat()
    cursor = conn.execute(
        "INSERT INTO contracts (name, counterparty, manager, start_date, end_date, "
        "amount, renewal_status, attachment_path, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (name, counterparty, manager, start_date, end_date, amount,
         renewal_status, attachment_path, now, now)
    )
    contract_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return contract_id


def get_contract(contract_id, db_path=None):
    conn = _get_connection(db_path)
    row = conn.execute("SELECT * FROM contracts WHERE id = ?", (contract_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


def list_contracts(db_path=None):
    conn = _get_connection(db_path)
    rows = conn.execute("SELECT * FROM contracts ORDER BY end_date ASC").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def update_contract(contract_id, **kwargs,):
    if not kwargs:
        return False
    conn = _get_connection(kwargs.pop("db_path", None))
    sets = []
    vals = []
    for k, v in kwargs.items():
        if k in ("name", "counterparty", "manager", "start_date", "end_date",
                  "amount", "renewal_status", "attachment_path"):
            sets.append(f"{k} = ?")
            vals.append(v)
    if not sets:
        conn.close()
        return False
    now = datetime.now().isoformat()
    sets.append("updated_at = ?")
    vals.append(now)
    vals.append(contract_id)
    conn.execute(f"UPDATE contracts SET {', '.join(sets)} WHERE id = ?", vals)
    conn.commit()
    conn.close()
    return True


def delete_contract(contract_id, db_path=None):
    conn = _get_connection(db_path)
    conn.execute("DELETE FROM contracts WHERE id = ?", (contract_id,))
    conn.commit()
    conn.close()


def filter_contracts(days_until_expiry=None, manager=None, renewal_status=None,
                     db_path=None):
    conn = _get_connection(db_path)
    conditions = []
    params = []
    if days_until_expiry is not None:
        conditions.append(
            "julianday(end_date) - julianday('now') <= ?"
        )
        params.append(days_until_expiry)
        conditions.append("julianday(end_date) - julianday('now') >= 0")
    if manager:
        conditions.append("manager = ?")
        params.append(manager)
    if renewal_status:
        conditions.append("renewal_status = ?")
        params.append(renewal_status)
    where = " AND ".join(conditions) if conditions else "1=1"
    sql = f"SELECT * FROM contracts WHERE {where} ORDER BY end_date ASC"
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_expiring_contracts(days=30, db_path=None):
    return filter_contracts(days_until_expiry=days, db_path=db_path)


def transition_renewal_status(contract_id, new_status, db_path=None):
    if new_status not in VALID_RENEWAL_STATUSES:
        raise ValueError(f"无效续签状态: {new_status}，有效值为: {VALID_RENEWAL_STATUSES}")
    contract = get_contract(contract_id, db_path)
    if contract is None:
        raise ValueError(f"合同不存在: ID={contract_id}")
    old_status = contract["renewal_status"]
    valid_transitions = {
        "active": ("pending", "terminated"),
        "pending": ("renewed", "terminated"),
        "renewed": ("pending",),
        "terminated": (),
    }
    if new_status not in valid_transitions.get(old_status, ()):
        raise ValueError(
            f"不允许从 '{old_status}' 转换到 '{new_status}'，"
            f"允许的目标状态: {valid_transitions.get(old_status, ())}"
        )
    return update_contract(contract_id, renewal_status=new_status, db_path=db_path)
