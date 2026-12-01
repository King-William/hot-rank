"""一键接入抖音 / 小红书。

做四件事：
  1. 确认 Chrome 调试端口可用
  2. 逐个平台检查登录态
  3. 对已登录的平台：启用其采集任务
  4. 立即跑一次首采，验证链路真的通

由 scripts/开启抖音小红书采集.bat 调用，也可单独执行：
    python -m app.tools.bootstrap
"""
import logging
import os
import subprocess
import sys
import time

from app.core.browser import CdpError, browser_info, cdp_session, is_headless
from app.models import db as repo
from app.scheduler.jobs import cdp_alive, run_task

log = logging.getLogger(__name__)

# (显示名, 平台ID, 探测URL, 必需Cookie, 首采任务)
TARGETS = [
    ("抖音", 2, "https://www.douyin.com/", ("sessionid", "sessionid_ss"), "dy_hot"),
    ("小红书", 3, "https://www.xiaohongshu.com/explore", ("web_session",), "xhs_discover"),
]

LINE = "─" * 56

# 常见安装位置，用于自动定位浏览器
CHROME_CANDIDATES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]

PROFILE_DIR = os.path.expandvars(r"%LOCALAPPDATA%\HotRankChrome")


def find_chrome() -> str | None:
    for path in CHROME_CANDIDATES:
        if os.path.isfile(path):
            return path
    return None


def cmd_launch() -> int:
    """只做第 0 步：确保调试端口可用，并提示用户去登录。"""
    print("\n" + "=" * 56)
    print("  热榜雷达 · 抖音 / 小红书 一键接入")
    print("=" * 56)

    if cdp_alive():
        info = browser_info()
        if is_headless(info):
            print(f"\n  ✗ 调试端口被无界面浏览器（{info.get('Browser')}）占用。")
            print("    它没有登录态，复用只会得到空数据。请先结束该进程再重跑。")
            return 1
        print(f"\n  调试端口 9222 已在运行（{info.get('Browser') or '未知版本'}），直接复用现有浏览器。")
        _print_login_hint()
        return 0

    chrome = find_chrome()
    if not chrome:
        print("\n  ✗ 没有找到 Chrome / Edge。")
        print("    请手动修改 crawler/app/tools/bootstrap.py 里的 CHROME_CANDIDATES。")
        return 1

    print(f"\n  浏览器: {chrome}")
    print(f"  调试端口: 9222")
    print(f"  独立配置目录: {PROFILE_DIR}")
    print("  正在启动 ...")

    # 以「脱离父进程」的方式启动：脚本退出 / 终端关闭后 Chrome 仍继续运行
    DETACHED_PROCESS = 0x00000008
    CREATE_NEW_PROCESS_GROUP = 0x00000200
    CREATE_BREAKAWAY_FROM_JOB = 0x01000000
    is_win = os.name == "nt"
    base_flags = (DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP) if is_win else 0

    args = [
        chrome,
        "--remote-debugging-port=9222",
        f"--user-data-dir={PROFILE_DIR}",
        "--no-first-run",
        "--no-default-browser-check",
        "https://www.douyin.com/",
        "https://www.xiaohongshu.com/explore",
    ]

    def _spawn(flags: int) -> None:
        subprocess.Popen(
            args,
            creationflags=flags,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
        )

    try:
        _spawn(base_flags | CREATE_BREAKAWAY_FROM_JOB if is_win else base_flags)
    except OSError:
        # 某些受限环境不允许 breakaway，退回普通脱离方式
        _spawn(base_flags)

    for _ in range(25):
        time.sleep(1)
        if cdp_alive():
            print("  ✓ 调试端口已就绪")
            _print_login_hint()
            return 0

    print("\n  ✗ 调试端口 25 秒内未就绪。")
    print("    最常见原因：该配置目录已被另一个 Chrome 实例占用。")
    print("    请把已打开的 HotRankChrome 窗口全部关闭后重试。")
    return 1


def _print_login_hint() -> None:
    print("\n" + "=" * 56)
    print("  请在那个 Chrome 窗口里完成登录：")
    print("    1. 抖音     →  右上角「登录」扫码")
    print("    2. 小红书   →  右上角「登录」扫码")
    print("")
    print("  登录完成后回到本窗口按任意键继续。")
    print("  （登录态保存在独立配置目录，只需登录一次）")
    print("=" * 56)


def _banner(text: str) -> None:
    print(f"\n{LINE}\n  {text}\n{LINE}")


def main() -> int:
    print("\n" + "=" * 56)
    print("  热榜雷达 · 抖音 / 小红书 一键接入")
    print("=" * 56)

    # ---------- 1. 调试端口 ----------
    _banner("① 检查 Chrome 调试端口 (9222)")
    if not cdp_alive():
        print("  ✗ 端口未开启")
        print("\n  请先双击 scripts\\start-chrome-debug.bat 启动 Chrome，")
        print("  在那个窗口里登录抖音和小红书，然后重新运行本脚本。")
        return 1

    info = browser_info()
    if is_headless(info):
        print(f"  ✗ 端口被一个无界面浏览器占用: {info.get('Browser')}")
        print("\n  这是之前自动化工具残留的 headless Chrome —— 它没有任何登录态，")
        print("  小红书必然抓不到数据，抖音也只会拿到零散推荐。请先结束它再重跑：")
        print(r'    taskkill /F /IM chrome.exe   （会关闭你所有 Chrome，请自行保存页面）')
        print("  或只结束占端口的那个进程后，重新运行本脚本。")
        return 1
    print(f"  ✓ 端口可用（{info.get('Browser') or '未知版本'}）")

    # ---------- 2. 登录态 ----------
    _banner("② 检查各平台登录态")
    logged: dict[int, bool] = {}
    try:
        with cdp_session() as s:
            for name, pid, url, cookie_keys, _ in TARGETS:
                ck = s.cookies(url)
                ok = any(ck.get(k) for k in cookie_keys)
                logged[pid] = ok
                print(f"  {'✓' if ok else '✗'} {name:<4} {'已登录' if ok else '未登录（请在该 Chrome 窗口里扫码登录）'}")
    except CdpError as e:
        print(f"  ✗ 连接失败: {e}")
        return 1

    if not any(logged.values()):
        # 未登录的平台一律停用，避免用未登录的浏览器抓到空数据/垃圾数据
        print()
        for name, pid, _, _, _ in TARGETS:
            if not logged[pid]:
                repo.execute("UPDATE crawl_task SET enabled=0 WHERE platform_id=%s", (pid,))
                print(f"  - {name:<4} 未登录，已停用其采集任务")
        print("\n  两个平台都未登录，无法继续。")
        print("  请在带调试端口的 Chrome 窗口里扫码登录后重试。")
        return 1

    # ---------- 3. 启用任务 ----------
    _banner("③ 启用采集任务")
    for name, pid, _, _, _ in TARGETS:
        if not logged[pid]:
            repo.execute("UPDATE crawl_task SET enabled=0 WHERE platform_id=%s", (pid,))
            print(f"  - {name:<4} 未登录，任务保持停用")
            continue
        n = repo.execute("UPDATE crawl_task SET enabled=1 WHERE platform_id=%s", (pid,))
        print(f"  ✓ {name:<4} 已启用 {n} 个任务")

    # ---------- 4. 首采验证 ----------
    _banner("④ 立即执行一次首采（验证链路真的通）")
    ok_count = 0
    for name, pid, _, _, task_code in TARGETS:
        if not logged[pid]:
            continue
        print(f"\n  ▶ {name} 开始采集（可能需要 10~60 秒）...")
        try:
            r = run_task(task_code, force=True)
        except Exception as e:  # noqa: BLE001
            print(f"  ✗ {name} 采集异常: {e}")
            continue
        status = r.get("status")
        fetched = r.get("fetched", 0)
        if status == "SUCCESS" and fetched > 0:
            ok_count += 1
            print(f"  ✓ {name} 抓到 {fetched} 条，新增 {r.get('new', 0)} 条")
        else:
            print(f"  ⚠ {name} 状态={status} 抓取={fetched} 条，错误={r.get('error') or '无数据'}")
            print(f"    可能原因：登录态失效 / 被风控 / 页面改版。可先到「采集监控」看日志。")

    # ---------- 汇总 ----------
    _banner("完成")
    if ok_count:
        print(f"  {ok_count} 个平台已开始采集。")
        print("  采集调度会自动按 cron 继续跑，无需人工干预。")
        print("  打开 http://localhost:5173/rank ，把「平台」切到 抖音 / 小红书 即可看到数据。")
        print("\n  提示：采集期间请勿关闭那个带调试端口的 Chrome 窗口。")
        return 0

    print("  没有平台采集成功。请检查：")
    print("   1) Chrome 窗口是否仍开着且已登录")
    print("   2) 是否触发了滑块/验证码（手动在该窗口过一下验证）")
    print("   3) 到「采集监控」页面查看具体错误")
    return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    # 屏蔽底层库噪音，让输出聚焦在步骤上
    logging.getLogger("apscheduler").setLevel(logging.ERROR)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    sys.exit(cmd_launch() if "--launch" in sys.argv else main())
