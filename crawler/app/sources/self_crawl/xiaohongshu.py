"""小红书数据源：CDP 连通用户已登录的 Chrome。

小红书的 x-s / x-t 签名由页面自身 JS 生成，我们不计算、不逆向，
只让浏览器正常发请求，再从响应里取 note_card。

已知限制：
  发现页/搜索的 note_card 通常**不带发布时间**，而时间窗口排名必须依赖 publish_time。
  因此这类条目会被丢弃（日志里有丢弃计数）。要补齐需要逐条取笔记详情，属 M3.5。
"""
import logging
import time

from app.core.browser import CdpError, capture_responses, cdp_session
from app.models import db as repo
from app.pipeline.normalizer import ContentDTO, normalize_xiaohongshu
from app.sources.base import SourceAdapter

log = logging.getLogger(__name__)

EXPLORE = "https://www.xiaohongshu.com/explore"
SEARCH = "https://www.xiaohongshu.com/search_result?keyword={kw}&type=51"
URL_KEYS = ("/api/sns/web/", "/api/sns/")


class XiaohongshuSource(SourceAdapter):
    platform_code = "xiaohongshu"

    def __init__(self, qps: float = 0.5):
        self.qps = qps

    def handle(self, task: dict) -> list[ContentDTO]:
        task_type = task["task_type"]
        params = task.get("params_json") or {}

        if task_type in ("RANK", "HOT"):
            return self._crawl(
                [EXPLORE], source_pool="RANK",
                scrolls=int(params.get("scroll", 6)),
            )
        if task_type == "SEARCH":
            return self._search(params)
        log.warning("小红书暂不支持任务类型 %s", task_type)
        return []

    def _search(self, params: dict) -> list[ContentDTO]:
        keywords = repo.query_all(
            "SELECT keyword FROM keyword_pool WHERE platform_id=3 AND enabled=1 ORDER BY weight DESC"
        )
        if not keywords:
            log.warning("小红书关键词池为空，跳过搜索任务（可在「候选池」页添加）")
            return []
        urls = [SEARCH.format(kw=row["keyword"]) for row in keywords]
        return self._crawl(urls, source_pool="SEARCH", scrolls=int(params.get("scroll", 4)))

    def _crawl(self, urls: list[str], source_pool: str, scrolls: int) -> list[ContentDTO]:
        out: list[ContentDTO] = []
        no_time = 0
        try:
            with cdp_session() as s:
                cookies = s.cookies()
                if not cookies.get("web_session"):
                    log.warning("小红书未登录（缺少 web_session），请求大概率返回空")

                for url in urls:
                    page = s.open(url)
                    # 小红书风控严，翻页间隔放大到 2.5s 以上
                    raw_items = capture_responses(
                        page,
                        url_keywords=URL_KEYS,
                        item_key="note_card",
                        scrolls=scrolls,
                        scroll_pause_ms=max(int(2500 / max(self.qps, 0.1)), 2500),
                        settle_ms=5000,
                        max_items=1500,
                    )
                    for item in raw_items:
                        dto = normalize_xiaohongshu(item, source_pool)
                        if dto:
                            out.append(dto)
                        else:
                            no_time += 1
                    log.info("小红书 %s 抓到 %d 条原始对象", url[:70], len(raw_items))
                    time.sleep(2.0)
        except CdpError:
            raise

        if no_time:
            log.warning(
                "小红书丢弃 %d 条无发布时间的条目（发现页/搜索不返回时间，需详情补全）", no_time
            )
        log.info("小红书累计归一化 %d 条", len(out))
        return out
