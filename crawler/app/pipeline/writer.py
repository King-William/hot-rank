"""批量幂等写入：creator -> content -> content_snapshot。"""
import logging
from datetime import date

from app.models.db import get_conn
from app.pipeline.normalizer import ContentDTO

log = logging.getLogger(__name__)

BATCH = 300

_CONTENT_COLS = [
    "platform_id", "platform_content_id", "content_type", "title", "cover_url",
    "content_url", "creator_id", "creator_name", "category_code", "category_name", "publish_time",
    "duration_sec", "tags", "view_count", "like_count", "comment_count",
    "share_count", "collect_count", "danmaku_count", "coin_count", "heat_score",
    "source_pool",
]

_CONTENT_UPDATES = [
    "title=VALUES(title)",
    "cover_url=VALUES(cover_url)",
    "content_url=VALUES(content_url)",
    "creator_id=VALUES(creator_id)",
    "creator_name=VALUES(creator_name)",
    "category_code=COALESCE(VALUES(category_code), category_code)",
    "category_name=COALESCE(VALUES(category_name), category_name)",
    "duration_sec=COALESCE(VALUES(duration_sec), duration_sec)",
    "tags=COALESCE(VALUES(tags), tags)",
    # 指标只做“非空覆盖”，避免某次接口只返回部分字段把已有数据冲成 NULL
    "view_count=COALESCE(VALUES(view_count), view_count)",
    "like_count=COALESCE(VALUES(like_count), like_count)",
    "comment_count=COALESCE(VALUES(comment_count), comment_count)",
    "share_count=COALESCE(VALUES(share_count), share_count)",
    "collect_count=COALESCE(VALUES(collect_count), collect_count)",
    "danmaku_count=COALESCE(VALUES(danmaku_count), danmaku_count)",
    "coin_count=COALESCE(VALUES(coin_count), coin_count)",
    "heat_score=COALESCE(VALUES(heat_score), heat_score)",
    "stat_updated_at=NOW()",
]


def _chunks(seq: list, size: int):
    for i in range(0, len(seq), size):
        yield seq[i : i + size]


def _upsert_creators(cur, platform_id: int, items: list[ContentDTO]) -> dict[str, int]:
    """返回 creator_uid -> creator_id 映射。"""
    uniq: dict[str, ContentDTO] = {}
    for it in items:
        if it.creator_uid:
            uniq.setdefault(it.creator_uid, it)
    if not uniq:
        return {}

    rows = [
        (platform_id, uid, (dto.creator_name or "")[:120], dto.creator_avatar)
        for uid, dto in uniq.items()
    ]
    for chunk in _chunks(rows, BATCH):
        placeholders = ",".join(["(%s,%s,%s,%s)"] * len(chunk))
        cur.execute(
            f"""INSERT INTO creator(platform_id, platform_uid, nickname, avatar_url)
                VALUES {placeholders}
                ON DUPLICATE KEY UPDATE
                    nickname=VALUES(nickname),
                    avatar_url=COALESCE(VALUES(avatar_url), avatar_url)""",
            [v for r in chunk for v in r],
        )

    uids = list(uniq.keys())
    mapping: dict[str, int] = {}
    for chunk in _chunks(uids, BATCH):
        ph = ",".join(["%s"] * len(chunk))
        cur.execute(
            f"SELECT id, platform_uid FROM creator WHERE platform_id=%s AND platform_uid IN ({ph})",
            [platform_id, *chunk],
        )
        for r in cur.fetchall():
            mapping[r["platform_uid"]] = r["id"]
    return mapping


def save_contents(items: list[ContentDTO], platform_id: int) -> tuple[int, int]:
    """返回 (新增数, 更新数)。同批次内按 platform_content_id 去重，保留最后一条。"""
    if not items:
        return 0, 0

    dedup: dict[str, ContentDTO] = {}
    for it in items:
        dedup[it.platform_content_id] = it
    items = list(dedup.values())

    with get_conn() as conn, conn.cursor() as cur:
        creator_map = _upsert_creators(cur, platform_id, items)

        # 统计新增数量
        existing: set[str] = set()
        ids = [it.platform_content_id for it in items]
        for chunk in _chunks(ids, BATCH):
            ph = ",".join(["%s"] * len(chunk))
            cur.execute(
                f"SELECT platform_content_id FROM content WHERE platform_id=%s AND platform_content_id IN ({ph})",
                [platform_id, *chunk],
            )
            existing.update(r["platform_content_id"] for r in cur.fetchall())

        rows = []
        for it in items:
            rows.append(
                (
                    platform_id,
                    it.platform_content_id,
                    it.content_type,
                    it.title,
                    it.cover_url,
                    it.content_url,
                    creator_map.get(it.creator_uid) if it.creator_uid else None,
                    it.creator_name,
                    it.category_code,
                    it.category_name,
                    it.publish_time,
                    it.duration_sec,
                    it.tags,
                    it.view_count,
                    it.like_count,
                    it.comment_count,
                    it.share_count,
                    it.collect_count,
                    it.danmaku_count,
                    it.coin_count,
                    it.heat_score,
                    it.source_pool,
                )
            )

        for chunk in _chunks(rows, BATCH):
            ph = ",".join(["%s"] * len(_CONTENT_COLS))
            params: list = []
            for r in chunk:
                params.extend(r)
            cur.execute(
                f"""INSERT INTO content({",".join(_CONTENT_COLS)})
                    VALUES {",".join([f"({ph})"] * len(chunk))}
                    ON DUPLICATE KEY UPDATE {",".join(_CONTENT_UPDATES)}""",
                params,
            )

        # 取 id 建快照
        id_map: dict[str, int] = {}
        for chunk in _chunks(ids, BATCH):
            ph = ",".join(["%s"] * len(chunk))
            cur.execute(
                f"SELECT id, platform_content_id FROM content WHERE platform_id=%s AND platform_content_id IN ({ph})",
                [platform_id, *chunk],
            )
            id_map.update({r["platform_content_id"]: r["id"] for r in cur.fetchall()})

        today = date.today()
        snap_rows = []
        for it in items:
            cid = id_map.get(it.platform_content_id)
            if not cid:
                continue
            snap_rows.append(
                (cid, today, it.view_count, it.like_count, it.comment_count,
                 it.share_count, it.collect_count, it.heat_score)
            )
        for chunk in _chunks(snap_rows, BATCH):
            ph = ",".join(["%s"] * 8)
            cur.execute(
                f"""INSERT INTO content_snapshot
                        (content_id, snapshot_date, view_count, like_count, comment_count,
                         share_count, collect_count, heat_score)
                    VALUES {",".join([f"({ph})"] * len(chunk))}
                    ON DUPLICATE KEY UPDATE
                        view_count=COALESCE(VALUES(view_count), view_count),
                        like_count=COALESCE(VALUES(like_count), like_count),
                        comment_count=COALESCE(VALUES(comment_count), comment_count),
                        share_count=COALESCE(VALUES(share_count), share_count),
                        collect_count=COALESCE(VALUES(collect_count), collect_count),
                        heat_score=COALESCE(VALUES(heat_score), heat_score)""",
                [v for r in chunk for v in r],
            )

    new_cnt = len([i for i in items if i.platform_content_id not in existing])
    updated = len(items) - new_cnt
    log.info("写入完成: 新增 %d, 更新 %d", new_cnt, updated)
    return new_cnt, updated
