"""B站数据源：公开接口，无需登录。

- 排行榜: /x/web-interface/ranking/v2?rid=&type=all   约 100 条（历史综合榜，含老视频）
- 热门流: /x/web-interface/popular?ps=&pn=            近期热门，可翻页
- 搜索:   /x/web-interface/wbi/search/type            支持发布时间区间 + 按播放/点赞排序
- 详情:   /x/web-interface/view?bvid=                 单条补全

覆盖策略：排行榜/热门流负责"历史爆款 + 近期热门"，搜索负责"近 N 天新爆款"。
三者叠加才构成候选池，因此榜单口径始终是"候选池内 TOP100"。
"""
import logging
import time

from app.core.http import FetchError, HttpClient
from app.core.windows import WINDOW_CODES, resolve_window
from app.models import db as repo
from app.pipeline.normalizer import (
    ContentDTO,
    normalize_bilibili,
    normalize_bilibili_search,
)
from app.sources.base import SourceAdapter
from app.sources.self_crawl.bili_wbi import WbiSigner

log = logging.getLogger(__name__)

API = "https://api.bilibili.com"


class BilibiliSource(SourceAdapter):
    platform_code = "bilibili"

    def __init__(self, qps: float = 2.0):
        self.http = HttpClient(
            bucket_name="bilibili", qps=qps, referer="https://www.bilibili.com/"
        )
        self._wbi: WbiSigner | None = None

    @property
    def wbi(self) -> WbiSigner:
        if self._wbi is None:
            self._ensure_buvid()
            self._wbi = WbiSigner(self.http._client)  # noqa: SLF001
        return self._wbi

    def _ensure_buvid(self) -> None:
        """搜索接口需要 buvid3/buvid4 这两个设备指纹 Cookie，未登录也能拿到。"""
        try:
            data = self.http.get_json("https://api.bilibili.com/x/frontend/finger/spi")
            d = data.get("data") or {}
            for name, key in (("buvid3", "b_3"), ("buvid4", "b_4")):
                if d.get(key):
                    self.http._client.cookies.set(  # noqa: SLF001
                        name, d[key], domain=".bilibili.com"
                    )
            log.info("已获取 buvid 设备指纹")
        except Exception as e:  # noqa: BLE001
            log.warning("获取 buvid 失败(搜索可能受限): %s", e)

    # ---------- 任务分发 ----------

    def handle(self, task: dict) -> list[ContentDTO]:
        task_type = task["task_type"]
        if task_type == "RANK":
            return self._handle_rank(task)
        if task_type == "HOT":
            return self._handle_popular(task)
        if task_type == "DETAIL":
            return self._handle_detail(task)
        if task_type == "SEARCH":
            return self._handle_search(task)
        log.warning("B站暂不支持任务类型 %s", task_type)
        return []

    def _handle_rank(self, task: dict) -> list[ContentDTO]:
        params = task.get("params_json") or {}

        # mode=all_categories 时遍历所有分区（排除"全站"），否则只取指定 rid
        if params.get("mode") == "all_categories":
            cats = [c for c in repo.load_categories(1) if c["code"] != "0"]
            out: list[ContentDTO] = []
            for c in cats:
                try:
                    items = self.fetch_ranking(c["code"])
                    log.info("B站分区榜 rid=%s(%s) 抓到 %d 条", c["code"], c["name"], len(items))
                    out.extend(items)
                except FetchError as e:
                    log.error("B站分区榜 rid=%s 失败: %s", c["code"], e)
            return out

        rid = str(params.get("rid", "0"))
        return self.fetch_ranking(rid)

    def _handle_popular(self, task: dict) -> list[ContentDTO]:
        params = task.get("params_json") or {}
        ps = int(params.get("ps", 20))
        max_pages = int(task.get("max_pages") or 5)
        out: list[ContentDTO] = []
        for pn in range(1, max_pages + 1):
            try:
                items = self.fetch_popular(pn, ps)
            except FetchError as e:
                log.error("B站热门流第 %d 页失败: %s", pn, e)
                break
            if not items:
                break
            out.extend(items)
        return out

    def _handle_detail(self, task: dict) -> list[ContentDTO]:
        params = task.get("params_json") or {}
        limit = int(params.get("limit", 300))
        rows = repo.query_all(
            """SELECT c.platform_content_id
                 FROM content c
                WHERE c.platform_id = 1
                  AND c.is_deleted = 0
                  AND c.publish_time >= DATE_SUB(NOW(), INTERVAL 30 DAY)
                  AND (c.stat_updated_at IS NULL OR c.stat_updated_at < DATE_SUB(NOW(), INTERVAL 1 HOUR))
                ORDER BY c.heat_score DESC, c.id DESC
                LIMIT %s""",
            (limit,),
        )
        out: list[ContentDTO] = []
        for r in rows:
            try:
                dto = self.fetch_view(r["platform_content_id"])
                if dto:
                    out.append(dto)
            except FetchError as e:
                log.warning("B站详情 %s 失败: %s", r["platform_content_id"], e)
        return out

    def _handle_search(self, task: dict) -> list[ContentDTO]:
        """按关键词 + 时间窗口搜索，覆盖各窗口的"爆款候选"。

        为什么必须按窗口分别查：
          若只查"近30天按播放排序"，前 60 名会被积累了数周的老视频占满，
          近 1 天发布的视频根本挤不进结果集，导致 D1 榜几乎为空。
          因此每个窗口单独查询，得到该窗口下的高热候选。

        存储上不区分窗口：同一作品在任何窗口下的当前累计指标都相同，
        "窗口"只是 publish_time 的过滤条件，由排名 SQL 负责。
        """
        params = task.get("params_json") or {}
        pages = int(params.get("pages", task.get("max_pages") or 2))
        page_size = int(params.get("page_size", 30))
        windows = params.get("windows") or WINDOW_CODES
        keywords = repo.query_all(
            "SELECT keyword FROM keyword_pool WHERE platform_id=1 AND enabled=1 ORDER BY weight DESC"
        )
        if not keywords:
            log.warning("关键词池为空，跳过 B站搜索任务")
            return []

        out: list[ContentDTO] = []
        for token in windows:
            rng = resolve_window(str(token))
            if rng is None:
                log.warning("无法解析窗口 %s，跳过", token)
                continue
            begin_s, end_s = rng
            before = len(out)
            for kw_row in keywords:
                kw = kw_row["keyword"]
                for page in range(1, pages + 1):
                    try:
                        items = self.fetch_search(
                            kw, page, page_size, begin_s=begin_s, end_s=end_s
                        )
                    except FetchError as e:
                        log.warning("B站搜索「%s」%s 第%d页失败: %s", kw, token, page, e)
                        break
                    if not items:
                        break
                    out.extend(items)
            log.info("B站搜索窗口 %-6s 新增候选 %d 条", token, len(out) - before)
        return out

    # ---------- 具体接口 ----------

    def fetch_ranking(self, rid: str = "0", order_type: str = "all") -> list[ContentDTO]:
        data = self.http.get_json(
            f"{API}/x/web-interface/ranking/v2",
            params={"rid": rid, "type": order_type},
            archive_tag=f"bili_rank_{rid}",
        )
        if data.get("code") != 0:
            raise FetchError(f"ranking/v2 返回 code={data.get('code')} msg={data.get('message')}", "API")
        items = (data.get("data") or {}).get("list") or []
        return [d for d in (normalize_bilibili(i, "RANK") for i in items) if d]

    def fetch_popular(self, pn: int = 1, ps: int = 20) -> list[ContentDTO]:
        data = self.http.get_json(
            f"{API}/x/web-interface/popular",
            params={"ps": ps, "pn": pn},
            archive_tag=f"bili_popular_{pn}",
        )
        if data.get("code") != 0:
            raise FetchError(f"popular 返回 code={data.get('code')}", "API")
        items = (data.get("data") or {}).get("list") or []
        return [d for d in (normalize_bilibili(i, "HOT") for i in items) if d]

    def fetch_search(
        self,
        keyword: str,
        page: int = 1,
        page_size: int = 30,
        begin_s: int | None = None,
        end_s: int | None = None,
        order: str = "click",
    ) -> list[ContentDTO]:
        """order: click=播放多 / pubdate=最新 / dm=弹幕多 / stow=收藏多 / scores=综合"""
        raw_params = {
            "search_type": "video",
            "keyword": keyword,
            "order": order,
            "page": page,
            "page_size": page_size,
            "platform": "pc",
            "pubtime_begin_s": begin_s,
            "pubtime_end_s": end_s,
        }
        signed = self.wbi.sign(raw_params)
        data = self.http.get_json(
            f"{API}/x/web-interface/wbi/search/type",
            params=signed,
            archive_tag=f"bili_search_{keyword}_{page}",
        )
        if data.get("code") != 0:
            raise FetchError(
                f"search/type 返回 code={data.get('code')} msg={data.get('message')}", "API"
            )
        items = (data.get("data") or {}).get("result") or []
        return [d for d in (normalize_bilibili_search(i) for i in items) if d]

    def fetch_view(self, bvid: str) -> ContentDTO | None:
        data = self.http.get_json(
            f"{API}/x/web-interface/view", params={"bvid": bvid}
        )
        if data.get("code") != 0:
            return None
        d = data.get("data") or {}
        # view 接口的 stat 结构与 ranking 一致，但缺少 tid 名称
        d.setdefault("tid", None)
        return normalize_bilibili(d, "DETAIL")
