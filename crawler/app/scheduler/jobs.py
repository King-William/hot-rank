"""任务编排：取任务 -> 选数据源 -> 采集 -> 归一化 -> 写库 -> 记日志 -> 通知后台重算。"""
import logging
import socket
import time
import uuid
from datetime import datetime, timedelta

import httpx

from app.config import settings
from app.core.browser import CdpError, LoginWallError, browser_info, endpoint_port, is_headless
from app.models import db as repo
from app.pipeline.filters import apply_quality_filters, describe_filters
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
# 依赖 Chrome 调试端口的平台
CDP_PLATFORMS = {2, 3}
CDP_PORT = endpoint_port()

# task_code -> 打开截止时间（熔断）
_breaker: dict[str, datetime] = {}
_BREAKER_SECONDS = 1800
_FAIL_THRESHOLD = 3
_fail_counts: dict[str, int] = {}
_headless_warned = False


def cdp_alive(port: int = CDP_PORT) -> bool:
    """探测 Chrome 调试端口是否可用（1 秒超时）。"""
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1.0):
            return True
    except OSError:
        return False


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
    global _headless_warned
    task = repo.load_task(task_code)
    if not task:
        raise ValueError(f"任务不存在: {task_code}")
    if not task["enabled"] and not force:
        return {"task": task_code, "skipped": "disabled"}
    platform_id = task["platform_id"]

    # Chrome 没开时直接跳过，不写失败日志（否则每 30 分钟刷一条噪音）
    if platform_id in CDP_PLATFORMS and not cdp_alive():
        log.warning(
            "任务 %s 跳过：Chrome 调试端口 %d 未开启。请运行 scripts/start-chrome-debug.bat "
            "并登录后再试（可用 python -m app.main check 自检）",
            task_code, CDP_PORT,
        )
        return {"task": task_code, "skipped": "chrome_offline"}

    # 端口通不代表能登录：headless 残留进程会占着 9222 但没有登录态
    if platform_id in CDP_PLATFORMS and not _headless_warned:
        info = browser_info()
        if is_headless(info):
            log.warning(
                "调试端口上运行的是无界面浏览器（%s），它没有任何登录态："
                "抖音搜索/小红书会拿不到数据。请改用 scripts/start-chrome-debug.bat "
                "启动有界面的 Chrome 并登录。",
                info.get("Browser") or info.get("User-Agent"),
            )
            _headless_warned = True

    until = _breaker.get(task_code)
    if until and datetime.now() < until:
        log.warning("任务 %s 处于熔断期，跳过（解除时间 %s）", task_code, until)
        return {"task": task_code, "skipped": "breaker_open"}

    trace_id = uuid.uuid4().hex[:16]
    log_id = repo.create_crawl_log(task, trace_id)
    started = time.monotonic()
    status, error_code, error_msg = "SUCCESS", None, None
    items = []

    log.info("▶ 开始任务 %s (%s)", task_code, task["name"])
    try:
        adapter = _adapter(platform_id, float(task["qps_limit"] or 2.0))
        items = adapter.handle(task)
        # 入库前按任务配置的阈值过滤：抖音/小红书原始数据里混着推荐流和历史内容，
        # 不过滤就会出现"1 万赞也上榜"甚至 2021 年的老视频。
        params = task.get("params_json") or {}
        items, fstats = apply_quality_filters(items, params)
        if fstats["total"] != fstats["kept"]:
            log.info(
                "质量过滤(%s): 原始 %d → 保留 %d（超期 %d / 点赞不足 %d / 播放不足 %d / 评论不足 %d）",
                describe_filters(params) or "未设阈值",
                fstats["total"], fstats["kept"], fstats["dropped_age"],
                fstats["dropped_like"], fstats["dropped_view"], fstats["dropped_comment"],
            )
        if not items:
            status = "PARTIAL"
            error_code = "EMPTY"
            error_msg = "过滤后无数据" if fstats["total"] else "未采集到任何数据"
            if fstats["total"]:
                error_msg += f"（原始 {fstats['total']} 条，阈值 {describe_filters(params)}）"
    except NotImplementedError as e:
        status, error_code, error_msg = "FAILED", "NOT_IMPLEMENTED", str(e)
        log.warning(str(e))
    except LoginWallError as e:
        status, error_code, error_msg = "FAILED", "LOGIN_REQUIRED", str(e)[:900]
        log.error("任务 %s 需要登录: %s", task_code, e)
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
