"""작업 관리: 작업 목록을 SQLite(파일 하나)에 저장한다. 서버와 일꾼이 함께 쓴다."""
import os
import sqlite3
import time
import uuid

DATA = os.environ.get("SLIDECUT_DATA", os.path.join(os.path.dirname(os.path.abspath(__file__)), "data"))
DB = os.path.join(DATA, "jobs.db")


def connect():
    os.makedirs(DATA, exist_ok=True)
    con = sqlite3.connect(DB, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")      # 서버가 읽는 동안 일꾼이 써도 막히지 않게
    con.execute("""CREATE TABLE IF NOT EXISTS jobs (
        id TEXT PRIMARY KEY, title TEXT, course TEXT, week TEXT,
        video TEXT, pdf TEXT, stt TEXT,
        status TEXT, stage TEXT, progress INTEGER, error TEXT,
        created REAL, started REAL, finished REAL)""")
    return con


def job_dir(job_id):
    return os.path.join(DATA, "jobs", job_id)


def new_id():
    return time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]


def create(job_id, title, course, week, video, pdf, stt):
    with connect() as con:
        con.execute("INSERT INTO jobs VALUES (?,?,?,?,?,?,?,'queued','대기 중',0,NULL,?,NULL,NULL)",
                    (job_id, title, course, week, video, pdf, stt, time.time()))


def get(job_id):
    with connect() as con:
        r = con.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        return dict(r) if r else None


def all_jobs():
    with connect() as con:
        return [dict(r) for r in con.execute("SELECT * FROM jobs ORDER BY created DESC")]


def claim_next():
    """대기 중인 작업 하나를 '진행 중'으로 바꾸고 돌려준다 (한 번에 하나씩 순서대로)."""
    with connect() as con:
        con.execute("BEGIN IMMEDIATE")
        r = con.execute("SELECT id FROM jobs WHERE status='queued' ORDER BY created LIMIT 1").fetchone()
        if not r:
            return None
        con.execute("UPDATE jobs SET status='running', stage='시작', progress=1, started=? WHERE id=?",
                    (time.time(), r["id"]))
    return get(r["id"])


def update(job_id, **kw):
    cols = ", ".join(f"{k}=?" for k in kw)
    with connect() as con:
        con.execute(f"UPDATE jobs SET {cols} WHERE id=?", (*kw.values(), job_id))


def requeue_stuck():
    """일꾼이 갑자기 꺼져 '진행 중'으로 남은 작업은 다시 대기열로."""
    with connect() as con:
        con.execute("UPDATE jobs SET status='queued', stage='대기 중 (다시 시작)', progress=0 "
                    "WHERE status='running'")
