"""时间窗口解析：把 D1/D7/Q_PRE/Y_PRE 等 token 解析成时间区间。

Java 端有一份等价实现（RankWindowResolver），两边必须保持一致。
"""
from datetime import date, datetime, time, timedelta

WINDOW_CODES = ["D1", "D3", "D5", "D7", "D30", "Q_CUR", "Q_PRE", "Y_CUR", "Y_PRE"]

WINDOW_NAMES = {
    "D1": "近1天",
    "D3": "近3天",
    "D5": "近5天",
    "D7": "近7天",
    "D30": "近30天",
    "Q_CUR": "本季度",
    "Q_PRE": "上季度",
    "Y_CUR": "本年",
    "Y_PRE": "去年",
}


def quarter_start(d: date) -> date:
    month = ((d.month - 1) // 3) * 3 + 1
    return date(d.year, month, 1)


def _dt(d: date, end_of_day: bool = False) -> int:
    return int(datetime.combine(d, time.max if end_of_day else time.min).timestamp())


def resolve_window(token: str, now: datetime | None = None) -> tuple[int, int] | None:
    """返回 (begin_ts, end_ts) 左闭右开。解析失败返回 None。"""
    now = now or datetime.now()
    today = now.date()
    t = token.strip().upper()

    if t.startswith("D") and t[1:].isdigit():
        days = int(t[1:])
        return int((now - timedelta(days=days)).timestamp()), int(now.timestamp())

    if t == "Q_CUR":
        return _dt(quarter_start(today)), int(now.timestamp())
    if t == "Q_PRE":
        cur_qs = quarter_start(today)
        prev_qs = quarter_start(cur_qs - timedelta(days=1))
        return _dt(prev_qs), _dt(cur_qs)
    if t == "Y_CUR":
        return _dt(date(today.year, 1, 1)), int(now.timestamp())
    if t == "Y_PRE":
        return _dt(date(today.year - 1, 1, 1)), _dt(date(today.year, 1, 1))
    return None
