"""统一内容模型 + 各平台字段归一化。"""
import html
import math
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass
class ContentDTO:
    """跨平台统一的作品结构。缺失指标一律 None，绝不写 0。"""

    platform_code: str
    platform_content_id: str
    title: str
    publish_time: datetime
    content_type: int = 1
    cover_url: str | None = None
    content_url: str | None = None
    creator_uid: str | None = None
    creator_name: str | None = None
    creator_avatar: str | None = None
    category_code: str | None = None
    category_name: str | None = None
    duration_sec: int | None = None
    tags: str | None = None

    view_count: int | None = None
    like_count: int | None = None
    comment_count: int | None = None
    share_count: int | None = None
    collect_count: int | None = None
    danmaku_count: int | None = None
    coin_count: int | None = None

    source_pool: str = "RANK"
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @property
    def heat_score(self) -> float | None:
        """跨平台可比热度：对数压缩 + 按“可用指标”重新归一分母。

        为什么要归一分母：抖音/小红书不提供播放量，若仍按固定权重计算，
        它们的得分会系统性低于 B站（播放占 0.5 权重），跨平台榜就失真了。
        三个指标齐全时分母=1.0，与旧算法完全一致。
        """
        parts: list[float] = []
        weight_sum = 0.0
        if self.view_count:
            parts.append(0.50 * math.log10(self.view_count))
            weight_sum += 0.50
        if self.like_count:
            parts.append(0.35 * math.log10(self.like_count))
            weight_sum += 0.35
        if self.comment_count:
            parts.append(0.15 * math.log10(self.comment_count))
            weight_sum += 0.15
        if weight_sum == 0:
            return None
        return round(sum(parts) / weight_sum, 4)


def _int(v: Any) -> int | None:
    """平台常用 "1.2万" / "12.3w" / 数字字符串，统一转 int。"""
    if v is None or v == "":
        return None
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return int(v)
    s = str(v).strip().replace(",", "")
    if not s:
        return None
    mult = 1
    for unit, m in (("亿", 100_000_000), ("万", 10_000), ("w", 10_000), ("W", 10_000), ("k", 1_000), ("K", 1_000)):
        if s.endswith(unit):
            mult = m
            s = s[: -len(unit)]
            break
    try:
        return int(float(s) * mult)
    except ValueError:
        return None


def _ts_to_dt(ts: Any) -> datetime | None:
    if ts is None:
        return None
    try:
        ts = int(ts)
    except (TypeError, ValueError):
        return None
    if ts > 10_000_000_000:  # 毫秒
        ts //= 1000
    if ts <= 0:
        return None
    return datetime.fromtimestamp(ts)


def normalize_bilibili(item: dict, source_pool: str = "RANK") -> ContentDTO | None:
    """B站 ranking/v2 与 popular 的 item 结构基本一致。"""
    bvid = item.get("bvid")
    if not bvid:
        return None
    stat = item.get("stat") or {}
    owner = item.get("owner") or {}
    pub = _ts_to_dt(item.get("pubdate"))
    if pub is None:
        return None

    tid = item.get("tid")
    duration = item.get("duration")
    # B站 duration 为秒，但部分接口返回 "mm:ss"
    if isinstance(duration, str) and ":" in duration:
        parts = duration.split(":")
        try:
            duration = sum(int(p) * 60**i for i, p in enumerate(reversed(parts)))
        except ValueError:
            duration = None

    return ContentDTO(
        platform_code="bilibili",
        platform_content_id=bvid,
        title=(item.get("title") or "").strip()[:500],
        publish_time=pub,
        content_type=1,
        cover_url=item.get("pic"),
        content_url=f"https://www.bilibili.com/video/{bvid}",
        creator_uid=str(owner.get("mid")) if owner.get("mid") else None,
        creator_name=owner.get("name"),
        creator_avatar=owner.get("face"),
        category_code=str(tid) if tid is not None else None,
        category_name=item.get("tname"),
        duration_sec=duration if isinstance(duration, int) else None,
        tags=item.get("tname"),
        view_count=_int(stat.get("view")),
        like_count=_int(stat.get("like")),
        comment_count=_int(stat.get("reply")),
        share_count=_int(stat.get("share")),
        collect_count=_int(stat.get("favorite")),
        danmaku_count=_int(stat.get("danmaku")),
        coin_count=_int(stat.get("coin")),
        source_pool=source_pool,
        raw=item,
    )


_EM_TAG = re.compile(r"</?em[^>]*>")


def normalize_bilibili_search(item: dict, source_pool: str = "SEARCH") -> ContentDTO | None:
    """B站 wbi/search/type 的 video 结果，字段结构与 ranking 不同。"""
    bvid = item.get("bvid")
    if not bvid:
        return None
    pub = _ts_to_dt(item.get("pubdate"))
    if pub is None:
        return None

    title = _EM_TAG.sub("", html.unescape(item.get("title") or "")).strip()
    pic = item.get("pic") or ""
    if pic.startswith("//"):
        pic = "https:" + pic

    duration = item.get("duration")
    if isinstance(duration, str) and ":" in duration:
        try:
            duration = sum(int(p) * 60**i for i, p in enumerate(reversed(duration.split(":"))))
        except ValueError:
            duration = None

    return ContentDTO(
        platform_code="bilibili",
        platform_content_id=bvid,
        title=title[:500],
        publish_time=pub,
        content_type=1,
        cover_url=pic or None,
        content_url=f"https://www.bilibili.com/video/{bvid}",
        creator_uid=str(item.get("mid")) if item.get("mid") else None,
        creator_name=item.get("author"),
        category_code=str(item.get("typeid")) if item.get("typeid") else None,
        category_name=item.get("typename"),
        duration_sec=duration if isinstance(duration, int) else None,
        tags=item.get("tag") or item.get("typename"),
        view_count=_int(item.get("play")),
        like_count=_int(item.get("like")),
        comment_count=_int(item.get("review")),
        collect_count=_int(item.get("favorites")),
        danmaku_count=_int(item.get("video_review") or item.get("danmaku")),
        source_pool=source_pool,
        raw=item,
    )


def normalize_douyin(item: dict, source_pool: str = "RANK") -> ContentDTO | None:
    """抖音 aweme 结构，供 M2 使用。"""
    aweme_id = item.get("aweme_id")
    if not aweme_id:
        return None
    stats = item.get("statistics") or {}
    author = item.get("author") or {}
    pub = _ts_to_dt(item.get("create_time"))
    if pub is None:
        return None
    video = item.get("video") or {}
    cover = None
    if isinstance(video.get("cover"), dict):
        urls = video["cover"].get("url_list") or []
        cover = urls[0] if urls else None
    return ContentDTO(
        platform_code="douyin",
        platform_content_id=str(aweme_id),
        title=(item.get("desc") or "").strip()[:500],
        publish_time=pub,
        content_type=1,
        cover_url=cover,
        content_url=f"https://www.douyin.com/video/{aweme_id}",
        creator_uid=author.get("sec_uid"),
        creator_name=author.get("nickname"),
        creator_avatar=(author.get("avatar_thumb") or {}).get("url_list", [None])[0],
        duration_sec=(video.get("duration") or None) and int(video["duration"]) // 1000,
        # 抖音 web 接口的 play_count 恒为 0（不对外提供），0 一律视为“缺失”而非“零播放”
        view_count=(lambda v: v if v and v > 0 else None)(_int(stats.get("play_count"))),
        like_count=_int(stats.get("digg_count")),
        comment_count=_int(stats.get("comment_count")),
        share_count=_int(stats.get("share_count")),
        collect_count=_int(stats.get("collect_count")),
        source_pool=source_pool,
        raw=item,
    )


def normalize_xiaohongshu(item: dict, source_pool: str = "RANK") -> ContentDTO | None:
    """小红书 note 结构，供 M3 使用。"""
    note_card = item.get("note_card") or item
    note_id = item.get("id") or note_card.get("note_id")
    if not note_id:
        return None
    interact = note_card.get("interact_info") or {}
    user = note_card.get("user") or {}
    pub = _ts_to_dt(note_card.get("time"))
    if pub is None:
        return None
    return ContentDTO(
        platform_code="xiaohongshu",
        platform_content_id=str(note_id),
        title=(note_card.get("display_title") or "").strip()[:500],
        publish_time=pub,
        content_type=1 if note_card.get("type") == "video" else 2,
        cover_url=note_card.get("cover", {}).get("url_default"),
        content_url=f"https://www.xiaohongshu.com/explore/{note_id}",
        creator_uid=user.get("user_id"),
        creator_name=user.get("nickname"),
        creator_avatar=user.get("avatar"),
        # 小红书发现页/搜索不返回浏览量（需详情接口），0 视为缺失
        view_count=(lambda v: v if v and v > 0 else None)(_int(interact.get("view_count"))),
        like_count=_int(interact.get("liked_count")),
        comment_count=_int(interact.get("comment_count")),
        share_count=_int(interact.get("share_count")),
        collect_count=_int(interact.get("collected_count")),
        source_pool=source_pool,
        raw=item,
    )


NORMALIZERS = {
    "bilibili": normalize_bilibili,
    "bilibili_search": normalize_bilibili_search,
    "douyin": normalize_douyin,
    "xiaohongshu": normalize_xiaohongshu,
}
