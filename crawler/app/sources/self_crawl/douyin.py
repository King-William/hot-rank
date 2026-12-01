"""抖音数据源：CDP 连通用户已登录的 Chrome，从网络响应里抄 aweme JSON。

不逆向 a_bogus / x-secsdk —— 浏览器自己会算签名。
"""
import logging

from app.core.browser import CdpError, capture_responses, cdp_session
from app.models import db as repo
from app.pipeline.normalizer import ContentDTO, normalize_douyin
from app.sources.base import SourceAdapter

log = logging.getLogger(__name__)

HOME = "https://www.douyin.com/"
HOT = "https://www.douyin.com/hot"
SEARCH = "https://www.douyin.com/search/{kw}?type=video"

# 只监听这些接口，减少无关 JSON 解析
URL_KEYS = ("/aweme/", "/search/", "/hot/")


class DouyinSource(SourceAdapter):
    platform_code = "douyin"

    def __init__(self, qps: float = 0.5):
        self.qps = qps

    def handle(self, task: dict) -> list[ContentDTO]:
        task_type = task["task_type"]
        params = task.get("params_json") or {}

        if task_type == "HOT":
            return self._crawl([HOT], source_pool="HOT", scrolls=int(params.get("scroll", 6)))
        if task_type == "RANK":
            return self._crawl(
                [HOME + "?recommend=1"], source_pool="RANK",
                scrolls=int(params.get("scroll", 8)),
            )
        if task_type == "SEARCH":
            return self._search(params)
        log.warning("抖音暂不支持任务类型 %s", task_type)
        return []

    # ---------- 具体采集 ----------

    def _search(self, params: dict) -> list[ContentDTO]:
        pages = int(params.get("pages", 2))
        keywords = repo.query_all(
            "SELECT keyword FROM keyword_pool WHERE platform_id=2 AND enabled=1 ORDER BY weight DESC"
        )
        if not keywords:
            log.warning("抖音关键词池为空，跳过搜索任务（可在「候选池」页添加）")
            return []

        urls = []
        for row in keywords:
            kw = row["keyword"]
            urls.append(SEARCH.format(kw=kw))
            if pages > 1:
                # 抖音搜索无稳定深链翻页，这里用不同排序入口扩充候选
                urls.append(SEARCH.format(kw=kw) + "&sort_type=1")
        return self._crawl(urls, source_pool="SEARCH", scrolls=4)

    def _crawl(self, urls: list[str], source_pool: str, scrolls: int) -> list[ContentDTO]:
        out: list[ContentDTO] = []
        dropped = 0
        try:
            with cdp_session() as s:
                cookies = s.cookies()
                if not cookies.get("sessionid") and not cookies.get("sessionid_ss"):
                    log.warning("抖音未登录（缺少 sessionid），结果可能为空或受限")

                for url in urls:
                    page = s.open(url)
                    raw_items = capture_responses(
                        page,
                        url_keywords=URL_KEYS,
                        item_key="aweme_id",
                        scrolls=scrolls,
                        scroll_pause_ms=max(int(1000 / max(self.qps, 0.1)), 1200),
                        settle_ms=3500,
                    )
                    for item in raw_items:
                        dto = normalize_douyin(item, source_pool)
                        if dto:
                            out.append(dto)
                        else:
                            dropped += 1
                    log.info("抖音 %s 抓到 %d 条原始对象", url[:70], len(raw_items))
        except CdpError:
            raise

        if dropped:
            log.info("抖音丢弃 %d 条无发布时间/无 ID 的条目", dropped)
        log.info("抖音累计归一化 %d 条", len(out))
        return out
