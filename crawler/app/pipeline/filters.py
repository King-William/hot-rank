"""入库前的质量过滤：按时间窗口与互动量阈值筛掉噪声。

为什么要有这一层：
  抖音/小红书的公开页面里混着大量推荐流、话题聚合、历史内容，
  与「近 7 天爆款」的榜单语义完全不匹配。若原样入库，
  1 万赞甚至 2021 年的视频都会出现在榜单上。

阈值全部来自 crawl_task.params_json，未配置即不过滤（B 站行为不变）：
  {"max_age_days": 7, "min_like": 50000}
"""
import logging
from datetime import datetime, timedelta

from app.pipeline.normalizer import ContentDTO

log = logging.getLogger(__name__)


def _int_param(params: dict, key: str) -> int | None:
    v = params.get(key)
    if v is None or v == "":
        return None
    try:
        return int(float(v))
    except (TypeError, ValueError):
        log.warning("参数 %s=%r 不是数字，忽略该阈值", key, v)
        return None


def apply_quality_filters(
    items: list[ContentDTO], params: dict, now: datetime | None = None
) -> tuple[list[ContentDTO], dict]:
    """返回 (保留的条目, 统计)。统计用于写进采集日志，方便排查"为什么只有几条"。"""
    max_age_days = _int_param(params, "max_age_days")
    min_like = _int_param(params, "min_like")
    min_view = _int_param(params, "min_view")
    min_comment = _int_param(params, "min_comment")

    stats = {"total": len(items), "dropped_age": 0, "dropped_like": 0,
             "dropped_view": 0, "dropped_comment": 0, "kept": 0}
    if max_age_days is None and min_like is None and min_view is None and min_comment is None:
        stats["kept"] = len(items)
        return items, stats

    now = now or datetime.now()
    earliest = now - timedelta(days=max_age_days) if max_age_days is not None else None

    kept: list[ContentDTO] = []
    for it in items:
        if earliest is not None and it.publish_time and it.publish_time < earliest:
            stats["dropped_age"] += 1
            continue
        if min_like is not None and (it.like_count or 0) < min_like:
            stats["dropped_like"] += 1
            continue
        if min_view is not None and (it.view_count or 0) < min_view:
            stats["dropped_view"] += 1
            continue
        if min_comment is not None and (it.comment_count or 0) < min_comment:
            stats["dropped_comment"] += 1
            continue
        kept.append(it)

    stats["kept"] = len(kept)
    return kept, stats


def describe_filters(params: dict) -> str:
    """把阈值渲染成人类可读的说明，写进日志/错误信息。"""
    parts = []
    labels = {
        "max_age_days": "近{}天",
        "min_like": "点赞≥{}",
        "min_view": "播放≥{}",
        "min_comment": "评论≥{}",
    }
    for k, tpl in labels.items():
        v = params.get(k)
        if v not in (None, ""):
            parts.append(tpl.format(v))
    return "，".join(parts)
