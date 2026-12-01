"""任务编排：取任务 -> 选数据源 -> 采集 -> 归一化 -> 写库 -> 记日志 -> 通知后台重算。"""
import logging
import time
import uuid
from datetime import datetime, timedelta

import httpx

from app.config import settings
from app.core.browser import CdpError
from app.models import db as repo
from app.pipeline.writer import save_contents
from app.sources.base import SourceAdapter
from app.sources.self_crawl.bilibili import BilibiliSource
from app.sources.self_crawl.douyin import DouyinSource
from app.sources.self_crawl.xiaohongshu import XiaohongshuSource

log = logging.getLogger(__name__)

# 平台 -> 数据源工厂
ADAPTERS: dict[int, type[SourceAdapter]] = {
    1: BilibiliSource,
    2: DouyinSource,        # 依赖 Chrome 调试端口 + 抖音登录态
    3: XiaohongshuSource,   # 依赖 Chrome 调试端口 + 小红书登录态
}

_instances: dict[int, SourceAdapter] = {}

# 简易熔断：task_code -> 打开截止时间
_breaker: dict[str, datetime] = {}
_BREAKER_SECONDS = 1800
_FAIL_THRESHOLD = 3
_fail_counts: dict[str, int] = {}


def _adapter(platform_id: int, qps: float) -> SourceAdapter:
    inst = _instances.get(platform_id)
    if inst is None:
        cls = ADAPTERS.get(platform_id)
        if cls is None:
            raise NotImplementedError(f"平台 {platform_id} 尚未接入采集实现")
        inst = cls(qps)
        _instances[platform_id] = inst
    return inst


def _notify_server(task_code: str, items_new: int, items_updated: int) -> None:
    """通知 Java 后台触发榜单重算（失败不影响采集）。"""
    try:
        httpx.post(
            f"{settings.server_base_url}/internal/crawl/finished",
            json={
                "taskCode": task_code,
                "itemsNew": items_new,
                "itemsUpdated": items_updated,
            },
            headers={"X-Internal-Token": settings.internal_token},
            timeout=5.0,
        )
    except Exception as e:  # noqa: BLE001
        log.debug("回调后台失败(忽略): %s", e)


def run_task(task_code: str, force: bool = False) -> dict:
    """执行一个采集任务，返回统计信息。"""
    task = repo.load_task(task_code)
    if not task:
        raise ValueError(f"任务不存在: {task_code}")
    if not task["enabled"] and not force:
        return {"task": task_code, "skipped": "disabled"}

    until = _breaker.get(task_code)
    if until and datetime.now() < until:
        log.warning("任务 %s 处于熔断期，跳过（解除时间 %s）", task_code, until)
        return {"task": task_code, "skipped": "breaker_open"}

    trace_id = uuid.uuid4().hex[:16]
    log_id = repo.create_crawl_log(task, trace_id)
    platform_id = task["platform_id"]
    started = time.monotonic()
    status, error_code, error_msg = "SUCCESS", None, None
    items = []

    log.info("▶ 开始任务 %s (%s)", task_code, task["name"])
    try:
        adapter = _adapter(platform_id, float(task["qps_limit"] or 2.0))
        items = adapter.handle(task)
        if not items:
            status = "PARTIAL"
            error_code = "EMPTY"
            error_msg = "未采集到任何数据"
    except NotImplementedError as e:
        status, error_code, error_msg = "FAILED", "NOT_IMPLEMENTED", str(e)
        log.warning(str(e))
    except Exception as e:  # noqa: BLE001
        status = "FAILED"
        if isinstance(e, CdpError):
            error_code = "CHROME_OFFLINE"
        else:
            error_code = getattr(e, "code", "UNKNOWN")
        error_msg = str(e)[:900]
        log.exception("任务 %s 失败: %s", task_code, e)

    new_cnt = updated = 0
    if items:
        try:
            new_cnt, updated = save_contents(items, platform_id)
        except Exception as e:  # noqa: BLE001
            status, error_code, error_msg = "FAILED", "DB_WRITE", str(e)[:900]
            log.exception("写库失败: %s", e)

    elapsed = int(time.monotonic() - started)
    repo.finish_crawl_log(
        log_id, status, len(items), len(items), new_cnt, updated, error_code, error_msg
    )
    repo.touch_task(task["id"], status)

    if status in ("FAILED", "PARTIAL"):
        _fail_counts[task_code] = _fail_counts.get(task_code, 0) + 1
        if _fail_counts[task_code] >= _FAIL_THRESHOLD:
            _breaker[task_code] = datetime.now() + timedelta(seconds=_BREAKER_SECONDS)
            _fail_counts[task_code] = 0
            log.error("任务 %s 连续失败 %d 次，熔断 %d 秒",
                      task_code, _FAIL_THRESHOLD, _BREAKER_SECONDS)
    else:
        _fail_counts.pop(task_code, None)

    log.info("■ 任务 %s 结束 status=%s 抓取=%d 新增=%d 更新=%d 耗时=%ds",
             task_code, status, len(items), new_cnt, updated, elapsed)

    if status == "SUCCESS" and (new_cnt or updated):
        _notify_server(task_code, new_cnt, updated)

    return {
        "task": task_code,
        "status": status,
        "fetched": len(items),
        "new": new_cnt,
        "updated": updated,
        "elapsed": elapsed,
        "error": error_msg,
    }
