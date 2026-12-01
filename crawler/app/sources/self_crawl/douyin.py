"""抖音数据源：CDP 连通用户已登录的 Chrome，从网络响应里抄 aweme JSON。

不逆向 a_bogus / x-secsdk —— 浏览器自己会算签名。

数据源选择（重要，之前踩过的坑）：
  ✗ 旧实现抓 https://www.douyin.com/hot 页面上所有 aweme 对象，实际混进了
    推荐流、话题卡片、历史视频，1 万赞甚至 2021 年的内容都会入库；
  ✗ 抓 https://www.douyin.com/?recommend=1（首页推荐流）—— 那是千人千面的
    推荐，与"榜"没有任何关系；
  ✓ 现在只认官方「热点榜」接口 /aweme/v1/web/channel/hotspot，
    它是抖音自己排出来的热点视频流（约 30 条/次会话），
    再用 params 里的 max_age_days / min_like 做质量过滤。

想要"近 7 天点赞几十万"这种量级，必须走关键词搜索（需要登录）：
热词榜 → search?type=video → 按时间/点赞筛。SEARCH 任务就是这条路。
"""
import logging

from app.core.browser import (
    CdpError,
    LoginWallError,
    assert_logged_in,
    capture_responses,
    cdp_session,
)
from app.models import db as repo
from app.pipeline.normalizer import ContentDTO, normalize_douyin
from app.sources.base import SourceAdapter

log = logging.getLogger(__name__)

HOME = "https://www.douyin.com/"
HOT = "https://www.douyin.com/hot"
SEARCH = "https://www.douyin.com/search/{kw}?type=video"

# 官方热点榜视频流；这个接口之外的 aweme（推荐流/话题卡）一律不要
HOTSPOT_KEY = "channel/hotspot"
HOT_WORD_KEY = "hot/search/list"


class DouyinSource(SourceAdapter):
    platform_code = "douyin"

    def __init__(self, qps: float = 0.5):
        self.qps = qps

    def handle(self, task: dict) -> list[ContentDTO]:
        task_type = task["task_type"]
        params = task.get("params_json") or {}

        if task_type in ("HOT", "RANK"):
            # 抖音没有对外的"排行榜"接口，热榜视频流就是它官方口径的热点榜，
            # 因此 HOT 与 RANK 走同一条路，只用滚动深度区分。
            return self._crawl_hotspot(int(params.get("scroll", 6)))
        if task_type == "SEARCH":
            return self._search(params)
        log.warning("抖音暂不支持任务类型 %s", task_type)
        return []

    # ---------- 热榜视频流 ----------

    def _crawl_hotspot(self, scrolls: int) -> list[ContentDTO]:
        out: dict[str, ContentDTO] = {}
        dropped = 0
        with cdp_session() as s:
            page = s.open(HOT)
            assert_logged_in(page, "抖音")
            raw_items = capture_responses(
                page,
                url_keywords=(HOTSPOT_KEY,),
                item_key="aweme_id",
                scrolls=scrolls,
                scroll_pause_ms=max(int(1000 / max(self.qps, 0.1)), 1500),
                settle_ms=4000,
                max_items=500,
            )
            log.info("抖音热点榜接口抓到 %d 条原始对象（滚动 %d 次）", len(raw_items), scrolls)
            for item in raw_items:
                dto = normalize_douyin(item, "HOT")
                if not dto:
                    dropped += 1
                    continue
                # 同一条视频可能在多次响应里重复出现，按 ID 去重
                out.setdefault(dto.platform_content_id, dto)

        if dropped:
            log.info("抖音丢弃 %d 条无发布时间/无 ID 的条目", dropped)
        log.info("抖音热点榜归一化 %d 条", len(out))
        return list(out.values())

    # ---------- 关键词搜索 ----------

    def _search(self, params: dict) -> list[ContentDTO]:
        keywords = [
            r["keyword"]
            for r in repo.query_all(
                "SELECT keyword FROM keyword_pool WHERE platform_id=2 AND enabled=1 "
                "ORDER BY weight DESC"
            )
        ]
        if not keywords:
            keywords = self._fallback_keywords()
        if not keywords:
            log.warning("抖音关键词池为空且热词榜取词失败，搜索任务跳过")
            return []

        limit = int(params.get("keyword_limit", 8))
        keywords = keywords[:limit]
        log.info("抖音搜索关键词 %d 个: %s", len(keywords), "、".join(keywords[:8]))

        out: dict[str, ContentDTO] = {}
        logged_in = True
        with cdp_session() as s:
            cookies = s.cookies()
            logged_in = bool(cookies.get("sessionid") or cookies.get("sessionid_ss"))
            if not logged_in:
                log.warning("抖音未登录（缺少 sessionid），搜索接口不会返回结果")

            for kw in keywords:
                page = s.open(SEARCH.format(kw=kw))
                assert_logged_in(page, "抖音")
                raw_items = capture_responses(
                    page,
                    url_keywords=("/aweme/",),
                    item_key="aweme_id",
                    scrolls=int(params.get("scroll", 4)),
                    scroll_pause_ms=max(int(1000 / max(self.qps, 0.1)), 1500),
                    settle_ms=4500,
                    max_items=600,
                )
                log.info("抖音搜索「%s」抓到 %d 条原始对象", kw, len(raw_items))
                for item in raw_items:
                    dto = normalize_douyin(item, "SEARCH")
                    if dto:
                        out.setdefault(dto.platform_content_id, dto)

        if not out and not logged_in:
            raise LoginWallError(
                "抖音搜索返回 0 条且浏览器未登录。搜索接口只在登录态下返回结果，"
                "请用 scripts/start-chrome-debug.bat 启动的 Chrome 扫码登录后再跑。"
            )
        log.info("抖音搜索归一化 %d 条", len(out))
        return list(out.values())

    def _fallback_keywords(self) -> list[str]:
        """关键词池为空时，用抖音热词榜自动取词（免维护）。"""
        try:
            with cdp_session() as s:
                page = s.open(HOT)
                assert_logged_in(page, "抖音")
                words = capture_responses(
                    page,
                    url_keywords=(HOT_WORD_KEY,),
                    item_key="sentence_id",
                    scrolls=0,
                    settle_ms=4000,
                )
        except CdpError as e:
            log.warning("取抖音热词失败: %s", e)
            return []

        seen: list[str] = []
        for w in words:
            word = (w.get("word") or "").strip()
            # 太短/纯标点的词搜不出有效视频
            if word and len(word) >= 2 and word not in seen:
                seen.append(word)
        log.info("抖音热词榜取到 %d 个词，作为搜索候选", len(seen))
        return seen
