"""采集端入口。

用法:
    python -m app.main                 # 启动定时调度
    python -m app.main run bili_rank_all bili_popular   # 立即执行指定任务
    python -m app.main list            # 查看任务清单
    python -m app.main check           # 自检 Chrome 调试端口与登录态
"""
import argparse
import logging
import sys
import threading
from datetime import datetime

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

from app.core.log import setup_logging
from app.models import db as repo
from app.scheduler.jobs import ADAPTERS, CDP_PORT, cdp_alive, run_task

log = logging.getLogger(__name__)
TZ = "Asia/Shanghai"


def build_scheduler() -> BlockingScheduler:
    sched = BlockingScheduler(timezone=TZ)
    tasks = repo.load_all_tasks()
    for t in tasks:
        if t["platform_id"] not in ADAPTERS:
            log.warning("任务 %s 所属平台未接入采集实现，忽略", t["task_code"])
            continue
        try:
            trigger = CronTrigger.from_crontab(t["cron_expr"], timezone=TZ)
        except Exception as e:  # noqa: BLE001
            log.error("任务 %s 的 cron 表达式非法: %s (%s)", t["task_code"], t["cron_expr"], e)
            continue
        sched.add_job(
            run_task,
            trigger=trigger,
            args=[t["task_code"]],
            id=t["task_code"],
            name=t["name"],
            max_instances=1,
            coalesce=True,
            misfire_grace_time=300,
        )
        log.info("注册任务 %-16s cron=%-14s %-6s %s",
                 t["task_code"], t["cron_expr"],
                 "启用" if t["enabled"] else "停用(可随时开启)", t["name"])
    return sched


def cmd_list() -> None:
    rows = repo.query_all(
        """SELECT t.task_code, t.name, t.cron_expr, t.enabled, t.platform_id,
                  p.code AS platform, t.last_run_at, t.last_status
             FROM crawl_task t JOIN platform p ON p.id = t.platform_id
            ORDER BY t.platform_id, t.id"""
    )
    print(f"{'任务':<18}{'平台':<12}{'cron':<16}{'启用':<6}{'状态':<12}上次运行")
    for r in rows:
        supported = "✓" if r["platform_id"] in ADAPTERS else "×"
        print(
            f"{r['task_code']:<18}{r['platform']:<12}{r['cron_expr']:<16}"
            f"{(('是' if r['enabled'] else '否') + supported):<6}"
            f"{(r['last_status'] or '-'):<12}{r['last_run_at'] or '-'}"
        )


def cmd_run(codes: list[str]) -> None:
    for code in codes:
        try:
            result = run_task(code, force=True)
            print(f"  → {result}")
        except Exception as e:  # noqa: BLE001
            log.exception("任务 %s 执行失败", code)
            print(f"  → {code} 失败: {e}")


def _trigger_poller(stop_event) -> None:
    """轮询 crawl_task.trigger_at，消费后台「立即执行」请求。"""
    while not stop_event.is_set():
        try:
            tasks = repo.load_triggered_tasks()
            for t in tasks:
                if t["platform_id"] not in ADAPTERS:
                    repo.clear_trigger(t["id"])
                    continue
                log.info("收到手动触发: %s", t["task_code"])
                repo.clear_trigger(t["id"])
                try:
                    run_task(t["task_code"], force=True)
                except Exception as e:  # noqa: BLE001
                    log.exception("手动触发任务 %s 失败: %s", t["task_code"], e)
        except Exception as e:  # noqa: BLE001
            log.warning("轮询触发标记失败: %s", e)
        stop_event.wait(60)


def cmd_check() -> None:
    """自检：Chrome 调试端口是否可达、是否装了有头浏览器、各平台是否已登录、能否真抓到数据。"""
    from app.core.browser import (
        CdpError,
        LoginWallError,
        assert_logged_in,
        browser_info,
        capture_responses,
        cdp_session,
        is_headless,
    )

    targets = [
        ("抖音", "https://www.douyin.com/", ("sessionid", "sessionid_ss"), "aweme_id"),
        ("小红书", "https://www.xiaohongshu.com/explore", ("web_session",), "note_card"),
    ]

    print("① 检查 Chrome 调试端口 ...")
    if not cdp_alive():
        print(f"   ✗ 端口 {CDP_PORT} 未开启")
        print("\n   请先运行 scripts/start-chrome-debug.bat 启动带调试端口的 Chrome，")
        print("   并在该窗口里登录 抖音 / 小红书，然后重试。")
        return

    info = browser_info()
    print(f"   ✓ 连接成功：{info.get('Browser') or '未知版本'}")
    if is_headless(info):
        print("   ✗ 这是个无界面（headless）浏览器，没有任何登录态，小红书必定抓不到数据。")
        print("     请结束该进程后，用 scripts/start-chrome-debug.bat 重新启动有界面的 Chrome。")
        return

    try:
        with cdp_session() as s:
            for name, url, cookie_keys, item_key in targets:
                ck = s.cookies(url)
                logged = any(ck.get(k) for k in cookie_keys)
                print(f"\n② {name}")
                print(f"   登录态: {'✓ 已登录' if logged else '✗ 未登录（请在浏览器中扫码登录）'}")
                if not logged:
                    continue
                print("   正在试抓（约 10 秒）...")
                page = s.open(url)
                try:
                    assert_logged_in(page, name)
                except LoginWallError as e:
                    print(f"   ✗ {e}")
                    print("     → 登录态已失效（cookie 还在但服务端不认），需要重新扫码登录。")
                    continue
                items = capture_responses(
                    page,
                    url_keywords=("/aweme/", "/channel/hotspot") if name == "抖音" else ("/api/sns/",),
                    item_key=item_key,
                    scrolls=1,
                    settle_ms=4000,
                )
                if items:
                    print(f"   抓到对象: {len(items)} 个  ✓ 可用")
                else:
                    print("   抓到对象: 0 个  ⚠ 可能被风控 / 页面结构变更 / 需要过滑块验证")
    except CdpError as e:
        print(f"   ✗ {e}")


def cmd_serve() -> None:
    sched = build_scheduler()
    if not sched.get_jobs():
        log.warning("没有可调度的任务，进程退出")
        return

    stop_event = threading.Event()
    poller = threading.Thread(target=_trigger_poller, args=(stop_event,), daemon=True)
    poller.start()

    log.info("调度器已启动，当前时间 %s", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    log.info("已注册 %d 个定时任务，手动触发轮询间隔 60s", len(sched.get_jobs()))
    try:
        sched.start()
    except (KeyboardInterrupt, SystemExit):
        log.info("收到退出信号，停止调度")
    finally:
        stop_event.set()


def main() -> int:
    setup_logging()
    parser = argparse.ArgumentParser(description="热榜采集端")
    sub = parser.add_subparsers(dest="cmd")
    p_run = sub.add_parser("run", help="立即执行指定任务")
    p_run.add_argument("codes", nargs="+")
    sub.add_parser("list", help="列出任务")
    sub.add_parser("serve", help="启动定时调度")
    sub.add_parser("check", help="自检 Chrome 调试端口与各平台登录态")
    args = parser.parse_args()

    if args.cmd == "list":
        cmd_list()
    elif args.cmd == "check":
        cmd_check()
    elif args.cmd == "run":
        cmd_run(args.codes)
    else:
        cmd_serve()
    return 0


if __name__ == "__main__":
    sys.exit(main())
