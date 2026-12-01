"""基于 CDP 连接用户真实 Chrome。

为什么这么做（而不是自造签名 / 启动无头浏览器）：
  抖音要 a_bogus + x-secsdk-web-signature，小红书要 x-s / x-t，
  算法都在混淆 JS 里，自造等于每周跟版本。
  而浏览器自己会算签名 —— 我们只要连上它、让它正常发请求，
  再从网络响应里把 JSON 抄下来即可。

前置条件：用户已用 --remote-debugging-port=9222 启动 Chrome，并登录过目标平台。
"""
import json
import logging
import os
import time
from contextlib import contextmanager
from typing import Any, Callable

from playwright.sync_api import sync_playwright

log = logging.getLogger(__name__)

# 可用环境变量覆盖，便于本机自测（不影响用户默认的 9222）
DEFAULT_ENDPOINT = os.environ.get("CDP_ENDPOINT", "http://127.0.0.1:9222")


def endpoint_port(endpoint: str = DEFAULT_ENDPOINT) -> int:
    try:
        return int(endpoint.rstrip("/").rsplit(":", 1)[-1])
    except ValueError:
        return 9222


class CdpError(Exception):
    pass


class LoginWallError(CdpError):
    """页面被重定向到登录页 / 风控验证页 —— 需要人工登录，重试无用。"""


# 被重定向到这些路径说明是登录墙或风控验证，而不是"没数据"
_LOGIN_HINTS = ("/login", "/passport/", "/website-login", "captcha", "/verify")


class CdpSession:
    """一次采集任务的浏览器会话。不关闭用户的浏览器，只关闭自己开的标签页。"""

    def __init__(self, endpoint: str = DEFAULT_ENDPOINT):
        self.endpoint = endpoint
        self._pw = None
        self._browser = None
        self._page = None

    def __enter__(self) -> "CdpSession":
        self._pw = sync_playwright().start()
        try:
            self._browser = self._pw.chromium.connect_over_cdp(self.endpoint)
        except Exception as e:  # noqa: BLE001
            self._pw.stop()
            self._pw = None
            raise CdpError(
                f"无法连接 Chrome 调试端口 {self.endpoint}。"
                f"请先用「带调试端口」方式启动 Chrome 并登录目标平台。原因: {e}"
            ) from e
        if not self._browser.contexts:
            raise CdpError("Chrome 没有可用上下文，请先在浏览器里打开任意页面")
        return self

    def __exit__(self, *exc) -> None:
        try:
            if self._page is not None and not self._page.is_closed():
                self._page.close()
        except Exception:  # noqa: BLE001
            pass
        # 只断开连接，不关闭用户的浏览器
        if self._pw is not None:
            self._pw.stop()

    @property
    def context(self):
        return self._browser.contexts[0]

    def open(self, url: str, timeout: int = 30000):
        # 复用同一个标签页：否则每次 open 都会在用户浏览器里堆一个新 tab
        if self._page is not None and not self._page.is_closed():
            try:
                self._page.goto(url, wait_until="domcontentloaded", timeout=timeout)
                return self._page
            except Exception as e:  # noqa: BLE001
                log.warning("打开页面超时/失败(继续尝试抓取): %s | %s", url, e)
                return self._page
        self._page = self.context.new_page()
        try:
            self._page.goto(url, wait_until="domcontentloaded", timeout=timeout)
        except Exception as e:  # noqa: BLE001
            log.warning("打开页面超时/失败(继续尝试抓取): %s | %s", url, e)
        return self._page

    def cookies(self, url: str | None = None) -> dict[str, str]:
        try:
            raw = self.context.cookies(url) if url else self.context.cookies()
            return {c["name"]: c["value"] for c in raw}
        except Exception:  # noqa: BLE001
            return {}


def _walk_items(obj: Any, key: str) -> list[dict]:
    """递归找出所有包含指定 key 的 dict —— 比硬编码路径更能扛平台改版。"""
    out: list[dict] = []
    stack = [obj]
    seen = 0
    while stack:
        cur = stack.pop()
        seen += 1
        if seen > 200_000:  # 安全阀，避免超大响应把内存吃满
            break
        if isinstance(cur, dict):
            if key in cur:
                out.append(cur)
            else:
                stack.extend(cur.values())
        elif isinstance(cur, list):
            stack.extend(cur)
    return out


def capture_responses(
    page,
    url_keywords: tuple[str, ...],
    item_key: str,
    scrolls: int = 0,
    scroll_pause_ms: int = 1200,
    settle_ms: int = 2500,
    max_items: int = 3000,
) -> list[dict]:
    """监听页面网络响应，收集所有包含 item_key 的 JSON 对象。

    url_keywords 为空时监听全部响应（仍会按 content-type 过滤 json）。
    """
    bucket: list[dict] = []
    stats = {"resp": 0, "matched": 0}

    def on_response(resp):
        try:
            url = resp.url
            if url_keywords and not any(k in url for k in url_keywords):
                return
            ct = (resp.headers or {}).get("content-type", "")
            if "json" not in ct:
                return
            stats["resp"] += 1
            data = resp.json()
            found = _walk_items(data, item_key)
            if found:
                stats["matched"] += 1
                bucket.extend(found)
        except Exception:  # noqa: BLE001
            # 响应体可能已被浏览器丢弃 / 非 JSON，忽略即可
            return

    page.on("response", on_response)
    try:
        time.sleep(settle_ms / 1000)
        for _ in range(scrolls):
            if len(bucket) >= max_items:
                break
            try:
                page.mouse.wheel(0, 2400)
            except Exception:  # noqa: BLE001
                break
            time.sleep(scroll_pause_ms / 1000)
    finally:
        try:
            page.remove_listener("response", on_response)
        except Exception:  # noqa: BLE001
            pass

    log.info("网络抓取完成: 匹配响应 %d 个, 提取对象 %d 个", stats["matched"], len(bucket))
    return bucket[:max_items]


@contextmanager
def cdp_session(endpoint: str = DEFAULT_ENDPOINT):
    s = CdpSession(endpoint)
    with s:
        yield s


def is_login_wall(url: str | None) -> bool:
    """当前 URL 是否已经是登录页/风控页。

    很重要：未登录时小红书会 302 到 /login，抖音搜索会出现验证码。
    这种情况抓到 0 条不是"没数据"，而是"没登录"，必须报错而不是静默成功。
    """
    if not url:
        return False
    low = url.lower()
    return any(h in low for h in _LOGIN_HINTS)


def assert_logged_in(page, platform: str) -> None:
    """打开页面后调用；命中登录墙直接抛错，避免上层把 0 条当成正常空结果。"""
    url = page.url
    if is_login_wall(url):
        raise LoginWallError(
            f"{platform} 未登录或登录态已失效（被重定向到 {url.split('?')[0]}）。"
            f"请在带调试端口的 Chrome 窗口里重新登录 {platform} 后再跑。"
        )


def browser_info(endpoint: str = DEFAULT_ENDPOINT, timeout: float = 2.0) -> dict:
    """读取调试端口上浏览器的版本信息，用于识别"占着端口但不是你那个 Chrome"。

    典型坑：之前跑过自动化工具，残留一个 headless Chrome 占着 9222，
    一键接入脚本看到"端口已开"就直接复用，结果没有任何登录态 ——
    小红书永远抓不到数据，且从日志上完全看不出原因。
    """
    import urllib.request

    url = endpoint.rstrip("/") + "/json/version"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:  # noqa: S310
            return json.loads(resp.read().decode("utf-8", "ignore"))
    except Exception as e:  # noqa: BLE001
        return {"error": str(e)}


def is_headless(info: dict) -> bool:
    """/json/version 里 Browser 字段不带 headless，真实标识在 User-Agent 里。"""
    info = info or {}
    text = f"{info.get('Browser', '')} {info.get('User-Agent', '')}".lower()
    return "headless" in text


def capture_first_json(page, url_keywords: tuple[str, ...], timeout_ms: int = 9000) -> dict | None:
    """等第一个命中 url_keywords 的 JSON 响应并返回其内容（没有则 None）。

    用途：光看 cookie 存在不代表登录有效（小红书 web_session 过期后 cookie 还在，
    页面却弹扫码框）。这里直接读页面自己发的 user/me 请求的返回，
    用 `data.guest` 判断服务端认不认这个登录态。
    """
    box: list[dict] = []

    def on_response(resp):
        try:
            if url_keywords and not any(k in resp.url for k in url_keywords):
                return
            if "json" not in (resp.headers or {}).get("content-type", ""):
                return
            box.append(resp.json())
        except Exception:  # noqa: BLE001
            pass

    page.on("response", on_response)
    try:
        waited = 0
        while waited < timeout_ms and not box:
            page.wait_for_timeout(500)
            waited += 500
    finally:
        try:
            page.remove_listener("response", on_response)
        except Exception:  # noqa: BLE001
            pass
    return box[0] if box else None


def dump(obj: Any) -> str:

    try:
        return json.dumps(obj, ensure_ascii=False)[:400]
    except Exception:  # noqa: BLE001
        return str(obj)[:400]
