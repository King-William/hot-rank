"""修复数据库表/字段注释乱码。

背景：`mysql < V1__schema.sql` 时若客户端没带 `--default-character-set=utf8mb4`，
Windows 默认按 GBK 解码 UTF-8 文件，再以 utf8mb4 写入，中文注释就变成
「骞冲彴瀛楀吀」这类乱码。GBK 解码会丢弃无法映射的字节，所以乱码**不可逆**，
不能靠反向解码还原，只能以 schema 文件为唯一真源重新 ALTER。

用法:
    python -m app.tools.fix_comments            # 修复
    python -m app.tools.fix_comments --dry-run  # 只看将执行的 SQL
"""
import logging
import re
import sys
from pathlib import Path

from app.models.db import get_conn

log = logging.getLogger(__name__)

SCHEMA_FILE = Path(__file__).resolve().parents[3] / "deploy" / "sql" / "V1__schema.sql"

_TABLE_RE = re.compile(
    r"CREATE TABLE IF NOT EXISTS (\w+) \((.*?)\n\) ENGINE=InnoDB "
    r"DEFAULT CHARSET=utf8mb4 COMMENT='(.*?)';",
    re.S,
)
_COL_RE = re.compile(r"^\s*(\w+)\s+(.+?)\s+COMMENT\s+'(.*)'$")


def parse_schema(path: Path = SCHEMA_FILE) -> list[tuple[str, str, list[tuple[str, str, str]]]]:
    sql = path.read_text(encoding="utf-8")
    plan = []
    for m in _TABLE_RE.finditer(sql):
        table, body, table_comment = m.group(1), m.group(2), m.group(3)
        cols = []
        for line in body.split("\n"):
            cm = _COL_RE.match(line.strip().rstrip(","))
            if cm:
                cols.append((cm.group(1), cm.group(2).strip(), cm.group(3)))
        plan.append((table, table_comment, cols))
    return plan


def build_statements(plan) -> list[str]:
    stmts = []
    for table, table_comment, cols in plan:
        stmts.append(f"ALTER TABLE `{table}` COMMENT='{table_comment}'")
        for col, definition, comment in cols:
            stmts.append(
                f"ALTER TABLE `{table}` MODIFY COLUMN `{col}` {definition} COMMENT '{comment}'"
            )
    return stmts


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    plan = parse_schema()
    stmts = build_statements(plan)
    log.info("解析到 %d 张表 / %d 条字段注释，共 %d 条 ALTER",
             len(plan), sum(len(p[2]) for p in plan), len(stmts))

    if "--dry-run" in sys.argv:
        print("\n".join(stmts))
        return 0

    failed = 0
    with get_conn() as conn, conn.cursor() as cur:
        for s in stmts:
            try:
                cur.execute(s)
            except Exception as e:  # noqa: BLE001
                failed += 1
                log.warning("失败: %s | %s", s[:120], e)
        cur.execute(
            """SELECT TABLE_NAME, TABLE_COMMENT FROM information_schema.TABLES
                WHERE TABLE_SCHEMA=DATABASE() ORDER BY TABLE_NAME"""
        )
        for t, c in cur.fetchall():
            print(f"  {t:<20} {c}")
    log.info("完成，失败 %d 条", failed)
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
