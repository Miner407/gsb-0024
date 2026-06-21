import sqlite3
import os
from datetime import datetime

DB_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
DB_PATH = os.path.join(DB_DIR, "contracts.db")

VALID_RENEWAL_STATUSES = ("active", "pending", "renewed", "terminated")
VALID_RISK_LEVELS = ("high", "medium", "low")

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
    risk_level TEXT NOT NULL DEFAULT 'low',
    attachment_path TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""

CREATE_FOLLOW_UPS_SQL = """
CREATE TABLE IF NOT EXISTS follow_ups (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    contract_id INTEGER NOT NULL,
    communication TEXT DEFAULT '',
    renewal_note TEXT DEFAULT '',
    risk_note TEXT DEFAULT '',
    next_follow_up_date TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    FOREIGN KEY (contract_id) REFERENCES contracts(id)
);
"""

MIGRATION_ADD_RISK_LEVEL_SQL = """
ALTER TABLE contracts ADD COLUMN risk_level TEXT NOT NULL DEFAULT 'low';
"""


def _get_connection(db_path=None):
    if db_path is None:
        os.makedirs(DB_DIR, exist_ok=True)
        db_path = DB_PATH
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def _ensure_risk_level_column(conn):
    cursor = conn.execute("PRAGMA table_info(contracts)")
    columns = [row[1] for row in cursor.fetchall()]
    if "risk_level" not in columns:
        conn.execute(MIGRATION_ADD_RISK_LEVEL_SQL)
        conn.commit()


def init_db(db_path=None):
    conn = _get_connection(db_path)
    conn.execute(CREATE_TABLE_SQL)
    conn.execute(CREATE_FOLLOW_UPS_SQL)
    _ensure_risk_level_column(conn)
    conn.commit()
    conn.close()


def add_contract(name, counterparty, manager, start_date, end_date, amount,
                 renewal_status="active", risk_level="low", attachment_path="",
                 db_path=None):
    conn = _get_connection(db_path)
    now = datetime.now().isoformat()
    cursor = conn.execute(
        "INSERT INTO contracts (name, counterparty, manager, start_date, end_date, "
        "amount, renewal_status, risk_level, attachment_path, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (name, counterparty, manager, start_date, end_date, amount,
         renewal_status, risk_level, attachment_path, now, now)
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


def update_contract(contract_id, **kwargs):
    if not kwargs:
        return False
    conn = _get_connection(kwargs.pop("db_path", None))
    sets = []
    vals = []
    for k, v in kwargs.items():
        if k in ("name", "counterparty", "manager", "start_date", "end_date",
                  "amount", "renewal_status", "risk_level", "attachment_path"):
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
    conn.execute("DELETE FROM follow_ups WHERE contract_id = ?", (contract_id,))
    conn.execute("DELETE FROM contracts WHERE id = ?", (contract_id,))
    conn.commit()
    conn.close()


def filter_contracts(days_until_expiry=None, manager=None, renewal_status=None,
                     risk_level=None, follow_up_date_start=None,
                     follow_up_date_end=None, db_path=None):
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
    if risk_level:
        conditions.append("risk_level = ?")
        params.append(risk_level)
    if follow_up_date_start or follow_up_date_end:
        conditions.append(
            "id IN (SELECT contract_id FROM follow_ups WHERE 1=1"
        )
        if follow_up_date_start:
            conditions[-1] += " AND next_follow_up_date >= ?"
            params.append(follow_up_date_start)
        if follow_up_date_end:
            conditions[-1] += " AND next_follow_up_date <= ?"
            params.append(follow_up_date_end)
        conditions[-1] += ")"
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


def add_follow_up(contract_id, communication="", renewal_note="",
                  risk_note="", next_follow_up_date="", db_path=None):
    contract = get_contract(contract_id, db_path)
    if contract is None:
        raise ValueError(f"合同不存在: ID={contract_id}")
    if contract["renewal_status"] == "terminated":
        raise ValueError(f"已终止合同不能新增跟进记录: ID={contract_id}")
    conn = _get_connection(db_path)
    now = datetime.now().isoformat()
    cursor = conn.execute(
        "INSERT INTO follow_ups (contract_id, communication, renewal_note, "
        "risk_note, next_follow_up_date, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (contract_id, communication, renewal_note,
         risk_note, next_follow_up_date, now)
    )
    follow_up_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return follow_up_id


def list_follow_ups(contract_id, db_path=None):
    conn = _get_connection(db_path)
    rows = conn.execute(
        "SELECT * FROM follow_ups WHERE contract_id = ? ORDER BY created_at DESC",
        (contract_id,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_latest_follow_up(contract_id, db_path=None):
    conn = _get_connection(db_path)
    row = conn.execute(
        "SELECT * FROM follow_ups WHERE contract_id = ? ORDER BY created_at DESC LIMIT 1",
        (contract_id,)
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def get_follow_up(follow_up_id, db_path=None):
    conn = _get_connection(db_path)
    row = conn.execute(
        "SELECT * FROM follow_ups WHERE id = ?", (follow_up_id,)
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def update_follow_up(follow_up_id, **kwargs):
    if not kwargs:
        return False
    conn = _get_connection(kwargs.pop("db_path", None))
    sets = []
    vals = []
    for k, v in kwargs.items():
        if k in ("communication", "renewal_note", "risk_note", "next_follow_up_date"):
            sets.append(f"{k} = ?")
            vals.append(v)
    if not sets:
        conn.close()
        return False
    vals.append(follow_up_id)
    conn.execute(
        f"UPDATE follow_ups SET {', '.join(sets)} WHERE id = ?", vals
    )
    conn.commit()
    conn.close()
    return True
