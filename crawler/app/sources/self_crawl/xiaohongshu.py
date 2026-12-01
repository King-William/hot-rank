"""小红书数据源：CDP 连通用户已登录的 Chrome。

小红书的 x-s / x-t 签名由页面自身 JS 生成，我们不计算、不逆向，
只让浏览器正常发请求，再从响应里取 note_card。

两个关键限制（也是"拉不到数据"的两个真实原因）：
  1) 未登录时 /explore 会 302 到 /login，接口一条都不返回 —— 必须报错而不是静默返回空；
  2) 发现页/搜索的 note_card **不含发布时间**，而时间窗口排名必须要 publish_time。
     所以这里加了「详情页补时间」：对点赞达标的前 N 条候选逐条打开
     /explore/{id}?xsec_token=...，从 /api/sns/web/v1/feed 响应里取 note_card.time。

补时间的数量由 params_json.detail_limit 控制（默认 20 条，大约 1~1.5 分钟），
只补点赞量最高的那批，避免为了低质笔记浪费请求、触发风控。
"""
import logging
import time

from app.core.browser import (
    CdpError,
    LoginWallError,
    assert_logged_in,
    capture_first_json,
    capture_responses,
    cdp_session,
    is_login_wall,
)
from app.models import db as repo
from app.pipeline.normalizer import ContentDTO, _int, normalize_xiaohongshu
from app.sources.base import SourceAdapter

log = logging.getLogger(__name__)

EXPLORE = "https://www.xiaohongshu.com/explore"
SEARCH = "https://www.xiaohongshu.com/search_result?keyword={kw}&type=51"
DETAIL = "https://www.xiaohongshu.com/explore/{note_id}?xsec_token={token}&xsec_source=pc_search"
FEED_KEY = "/api/sns/web/v1/feed"
NOTE_URL_KEYS = ("/api/sns/web/v1/feed", "/api/sns/web/v1/search/notes", "/api/sns/web/")


class XiaohongshuSource(SourceAdapter):
    platform_code = "xiaohongshu"

    def __init__(self, qps: float = 0.5):
        self.qps = qps

    def handle(self, task: dict) -> list[ContentDTO]:
        task_type = task["task_type"]
        params = task.get("params_json") or {}

        if task_type in ("RANK", "HOT"):
            return self._crawl(
                [EXPLORE], source_pool="RANK", params=params,
                scrolls=int(params.get("scroll", 6)),
            )
        if task_type == "SEARCH":
            return self._search(params)
        log.warning("小红书暂不支持任务类型 %s", task_type)
        return []

    # ---------- 采集 ----------

    def _ensure_online_login(self, page) -> None:
        """确认服务端真的认这个登录态。

        cookie 里有 web_session 不代表有效：过期后页面会弹扫码框，
        feed 接口一条都不返回。这里用页面自己发的 user/me 判断，
        `data.guest == true` 就是游客，必须让用户重新登录。
        """
        data = capture_first_json(
            page, ("/api/sns/web/v2/user/me", "/api/sns/web/v1/user/me"), timeout_ms=9000
        )
        if not data:
            return  # 没抓到就不下结论，交给后面的"抓到 0 条"分支
        payload = data.get("data") or {}
        if payload.get("guest") is True or data.get("success") is False:
            raise LoginWallError(
                "小红书登录态已失效：cookie 还在，但服务端把你当游客（页面已弹扫码框）。"
                "请在那个 Chrome 窗口里重新扫码登录小红书，然后重跑。"
            )

    def _search(self, params: dict) -> list[ContentDTO]:
        keywords = [
            r["keyword"]
            for r in repo.query_all(
                "SELECT keyword FROM keyword_pool WHERE platform_id=3 AND enabled=1 "
                "ORDER BY weight DESC"
            )
        ]
        if not keywords:
            log.warning("小红书关键词池为空，跳过搜索任务（可在「候选池」页添加）")
            return []
        limit = int(params.get("keyword_limit", 6))
        urls = [SEARCH.format(kw=kw) for kw in keywords[:limit]]
        return self._crawl(urls, source_pool="SEARCH", params=params,
                           scrolls=int(params.get("scroll", 4)))

    def _crawl(self, urls: list[str], source_pool: str, params: dict, scrolls: int) -> list[ContentDTO]:
        # note_id -> 原始 item（带 xsec_token，后面补时间要用）
        raw_by_id: dict[str, dict] = {}
        with cdp_session() as s:
            cookies = s.cookies()
            logged_in = bool(cookies.get("web_session"))
            if not logged_in:
                log.warning("小红书未登录（缺少 web_session），发现页会跳登录页")

            last_page = None
            first = True
            for url in urls:
                page = s.open(url)
                last_page = page
                # 关键：跳登录页时立刻报错，别让上层把"没登录"记成"没数据"
                assert_logged_in(page, "小红书")
                if first:
                    self._ensure_online_login(page)
                    first = False
                raw_items = capture_responses(
                    page,
                    url_keywords=NOTE_URL_KEYS,
                    item_key="note_card",
                    scrolls=scrolls,
                    # 小红书风控严，翻页间隔放大到 2.5s 以上
                    scroll_pause_ms=max(int(2500 / max(self.qps, 0.1)), 2500),
                    settle_ms=5000,
                    max_items=1500,
                )
                log.info("小红书 %s 抓到 %d 条原始 note", url[:70], len(raw_items))
                for item in raw_items:
                    note_id = str(item.get("id") or (item.get("note_card") or {}).get("note_id") or "")
                    if not note_id:
                        continue
                    # 同一条笔记可能出现在 feed 与 recommendations 里，保留带 token 的那份
                    prev = raw_by_id.get(note_id)
                    if prev is None or (not prev.get("xsec_token") and item.get("xsec_token")):
                        raw_by_id[note_id] = item
                time.sleep(2.0)

            if not raw_by_id:
                # 302 到登录页可能发生在 domcontentloaded 之后，这里再用最终 URL 判一次
                if is_login_wall(last_page.url if last_page else None) or not logged_in:
                    raise LoginWallError(
                        "小红书采集到 0 条，且浏览器未登录或登录态已失效。请在带调试端口的 "
                        "Chrome 里用手机号/扫码登录小红书后再跑（登录态会保存在该 profile）。"
                    )
                log.warning("小红书未返回任何 note_card，可能触发了风控或页面结构变更")

            # 先按点赞量排序，只给最有希望入库的补时间
            detail_limit = int(params.get("detail_limit", 20))
            fixed, filled = self._fill_publish_time(s, raw_by_id, source_pool, detail_limit)

        if fixed:
            log.info("小红书累计归一化 %d 条（其中 %d 条靠详情页补全发布时间）", len(fixed), filled)
        return fixed

    def _fill_publish_time(self, session, raw_by_id: dict[str, dict],
                           source_pool: str, detail_limit: int) -> tuple[list[ContentDTO], int]:
        """给候选笔记补 publish_time。

        发现页/搜索的 note_card 没有 time 字段，只能逐条打开详情页，
        从 /api/sns/web/v1/feed 的响应里拿 note_card.time。
        """
        # 先挑出"有互动量、值得补"的候选，按点赞降序
        def likes(item: dict) -> int:
            info = (item.get("note_card") or {}).get("interact_info") or {}
            return _int(info.get("liked_count")) or 0

        candidates = sorted(raw_by_id.values(), key=likes, reverse=True)
        # 详情页补全名额
        probe = candidates[: max(detail_limit, 0)]

        out: list[ContentDTO] = []
        no_time = 0
        filled = 0
        for idx, item in enumerate(candidates):
            dto = normalize_xiaohongshu(item, source_pool)
            if dto is not None:
                out.append(dto)
                continue

            # 没有发布时间 —— 在补全名额内就去详情页捞
            if idx >= len(probe) or not item.get("xsec_token"):
                no_time += 1
                continue

            note_id = str(item.get("id"))
            url = DETAIL.format(note_id=note_id, token=item["xsec_token"])
            try:
                page = session.open(url)
                assert_logged_in(page, "小红书")
                detail_items = capture_responses(
                    page,
                    url_keywords=(FEED_KEY,),
                    item_key="note_card",
                    scrolls=0,
                    settle_ms=3500,
                )
            except CdpError as e:
                log.warning("详情页补时间失败 %s: %s", note_id, e)
                no_time += 1
                continue
            finally:
                time.sleep(max(1.5, 2.0 / max(self.qps, 0.1)))

            for d in detail_items:
                dto2 = normalize_xiaohongshu({**d, "id": d.get("id") or note_id}, source_pool)
                if dto2:
                    dto2.source_pool = source_pool
                    out.append(dto2)
                    filled += 1
                    break
            else:
                no_time += 1

        if no_time:
            log.warning(
                "小红书 %d 条笔记缺发布时间且未补全（超出 detail_limit 或详情页取不到），已丢弃",
                no_time,
            )
        return out, filled
