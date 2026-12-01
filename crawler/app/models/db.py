"""数据库连接与通用查询辅助。"""
import json
import logging
from contextlib import contextmanager
from typing import Any, Iterable

import pymysql
from pymysql.cursors import DictCursor

from app.config import settings

log = logging.getLogger(__name__)


@contextmanager
def get_conn():
    conn = pymysql.connect(
        **settings.db_kwargs,
        charset="utf8mb4",
        autocommit=False,
        cursorclass=DictCursor,
        connect_timeout=10,
    )
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def query_all(sql: str, args: Iterable[Any] | None = None) -> list[dict]:
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(sql, args or ())
        return list(cur.fetchall())


def query_one(sql: str, args: Iterable[Any] | None = None) -> dict | None:
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(sql, args or ())
        return cur.fetchone()


def execute(sql: str, args: Iterable[Any] | None = None) -> int:
    with get_conn() as conn, conn.cursor() as cur:
        return cur.execute(sql, args or ())


# ---------- 平台/分区/任务 ----------

def load_platform_map() -> dict[str, int]:
    rows = query_all("SELECT id, code FROM platform")
    return {r["code"]: r["id"] for r in rows}


def load_categories(platform_id: int) -> list[dict]:
    return query_all(
        "SELECT code, name FROM category WHERE platform_id=%s AND enabled=1 ORDER BY sort_no",
        (platform_id,),
    )


def _parse_task(row: dict | None) -> dict | None:
    """pymysql 不自动反序列化 JSON 列，这里统一处理。"""
    if not row:
        return row
    pj = row.get("params_json")
    if isinstance(pj, (str, bytes)):
        try:
            row["params_json"] = json.loads(pj)
        except (ValueError, TypeError):
            row["params_json"] = {}
    elif pj is None:
        row["params_json"] = {}
    return row


def load_task(task_code: str) -> dict | None:
    row = query_one("SELECT * FROM crawl_task WHERE task_code=%s", (task_code,))
    return _parse_task(row)


def load_all_tasks() -> list[dict]:
    """调度器注册用：包含已停用任务。

    注册全部任务、由 run_task 在运行时判断 enabled，
    这样在后台开关任务能立刻生效，不需要重启采集进程。
    """
    rows = query_all("SELECT * FROM crawl_task ORDER BY id")
    return [_parse_task(r) for r in rows]


def load_enabled_tasks(platform_id: int | None = None) -> list[dict]:
    if platform_id is None:
        rows = query_all("SELECT * FROM crawl_task WHERE enabled=1 ORDER BY id")
    else:
        rows = query_all(
            "SELECT * FROM crawl_task WHERE enabled=1 AND platform_id=%s ORDER BY id",
            (platform_id,),
        )
    return [_parse_task(r) for r in rows]


# ---------- 采集日志 ----------

def create_crawl_log(task: dict, trace_id: str) -> int:
    # 必须在同一连接内取 LAST_INSERT_ID()
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """INSERT INTO crawl_log(task_id, task_code, platform_id, trace_id, started_at, status)
               VALUES (%s, %s, %s, %s, NOW(3), 'RUNNING')""",
            (task["id"], task["task_code"], task["platform_id"], trace_id),
        )
        cur.execute("SELECT LAST_INSERT_ID() AS id")
        row = cur.fetchone()
        return int(row["id"])


def finish_crawl_log(
    log_id: int,
    status: str,
    http_count: int,
    fetched: int,
    new_cnt: int,
    updated: int,
    error_code: str | None = None,
    error_msg: str | None = None,
) -> None:
    execute(
        """UPDATE crawl_log
              SET finished_at=NOW(3),
                  duration_ms=TIMESTAMPDIFF(MICROSECOND, started_at, NOW(3))/1000,
                  status=%s, http_count=%s, items_fetched=%s,
                  items_new=%s, items_updated=%s, error_code=%s, error_msg=%s
            WHERE id=%s""",
        (status, http_count, fetched, new_cnt, updated, error_code,
         (error_msg or "")[:1000] or None, log_id),
    )


def touch_task(task_id: int, status: str) -> None:
    execute(
        "UPDATE crawl_task SET last_run_at=NOW(), last_status=%s WHERE id=%s",
        (status, task_id),
    )


# ---------- 断点续采 ----------

def get_cursor(task_id: int, cursor_key: str) -> str | None:
    row = query_one(
        "SELECT cursor_val FROM crawl_cursor WHERE task_id=%s AND cursor_key=%s",
        (task_id, cursor_key),
    )
    return row["cursor_val"] if row else None


def set_cursor(task_id: int, cursor_key: str, cursor_val: str) -> None:
    execute(
        """INSERT INTO crawl_cursor(task_id, cursor_key, cursor_val) VALUES (%s,%s,%s)
           ON DUPLICATE KEY UPDATE cursor_val=VALUES(cursor_val)""",
        (task_id, cursor_key, cursor_val),
    )


# ---------- 手动触发 ----------

def load_triggered_tasks() -> list[dict]:
    """后台点「立即执行」时会写 trigger_at，这里轮询消费。"""
    rows = query_all(
        "SELECT * FROM crawl_task WHERE trigger_at IS NOT NULL AND enabled=1 ORDER BY trigger_at"
    )
    return [_parse_task(r) for r in rows]


def clear_trigger(task_id: int) -> None:
    execute("UPDATE crawl_task SET trigger_at=NULL WHERE id=%s", (task_id,))
