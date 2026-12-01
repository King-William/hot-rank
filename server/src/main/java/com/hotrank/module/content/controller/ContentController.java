package com.hotrank.module.content.controller;

import java.time.LocalDate;
import java.time.LocalDateTime;
import java.util.List;
import java.util.Map;

import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import com.hotrank.common.BizException;
import com.hotrank.common.R;

import lombok.Data;

@RestController
@RequestMapping("/api/v1/content")
public class ContentController {

    private final JdbcTemplate jdbc;

    public ContentController(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    @Data
    public static class ContentDetailVO {
        private Long id;
        private String platform;
        private String platformName;
        private String platformContentId;
        private String title;
        private String coverUrl;
        private String contentUrl;
        private String creatorName;
        private Long creatorId;
        private String categoryCode;
        private String categoryName;
        private LocalDateTime publishTime;
        private Integer durationSec;
        private Long viewCount;
        private Long likeCount;
        private Long commentCount;
        private Long shareCount;
        private Long collectCount;
        private Long danmakuCount;
        private Long coinCount;
        private Double heatScore;
        private Integer suspectFlag;
        private String sourcePool;
        private LocalDateTime firstSeenAt;
        private LocalDateTime statUpdatedAt;
    }

    @GetMapping("/{id}")
    public R<ContentDetailVO> detail(@PathVariable Long id) {
        List<ContentDetailVO> rows = jdbc.query(
                """
                SELECT c.id, p.code AS platform, p.name AS platform_name,
                       c.platform_content_id, c.title, c.cover_url, c.content_url,
                       c.creator_name, c.creator_id, c.category_code, cat.name AS category_name,
                       c.publish_time, c.duration_sec, c.view_count, c.like_count, c.comment_count,
                       c.share_count, c.collect_count, c.danmaku_count, c.coin_count, c.heat_score,
                       c.suspect_flag, c.source_pool, c.first_seen_at, c.stat_updated_at
                  FROM content c
                  JOIN platform p ON p.id = c.platform_id
                  LEFT JOIN category cat ON cat.platform_id = c.platform_id AND cat.code = c.category_code
                 WHERE c.id = ?
                """,
                (rs, i) -> {
                    ContentDetailVO v = new ContentDetailVO();
                    v.setId(rs.getLong("id"));
                    v.setPlatform(rs.getString("platform"));
                    v.setPlatformName(rs.getString("platform_name"));
                    v.setPlatformContentId(rs.getString("platform_content_id"));
                    v.setTitle(rs.getString("title"));
                    v.setCoverUrl(rs.getString("cover_url"));
                    v.setContentUrl(rs.getString("content_url"));
                    v.setCreatorName(rs.getString("creator_name"));
                    v.setCreatorId((Long) rs.getObject("creator_id", Long.class));
                    v.setCategoryCode(rs.getString("category_code"));
                    v.setCategoryName(rs.getString("category_name"));
                    v.setPublishTime(rs.getObject("publish_time", LocalDateTime.class));
                    v.setDurationSec((Integer) rs.getObject("duration_sec", Integer.class));
                    v.setViewCount((Long) rs.getObject("view_count", Long.class));
                    v.setLikeCount((Long) rs.getObject("like_count", Long.class));
                    v.setCommentCount((Long) rs.getObject("comment_count", Long.class));
                    v.setShareCount((Long) rs.getObject("share_count", Long.class));
                    v.setCollectCount((Long) rs.getObject("collect_count", Long.class));
                    v.setDanmakuCount((Long) rs.getObject("danmaku_count", Long.class));
                    v.setCoinCount((Long) rs.getObject("coin_count", Long.class));
                    v.setHeatScore((Double) rs.getObject("heat_score", Double.class));
                    v.setSuspectFlag((Integer) rs.getObject("suspect_flag", Integer.class));
                    v.setSourcePool(rs.getString("source_pool"));
                    v.setFirstSeenAt(rs.getObject("first_seen_at", LocalDateTime.class));
                    v.setStatUpdatedAt(rs.getObject("stat_updated_at", LocalDateTime.class));
                    return v;
                },
                id);
        if (rows.isEmpty()) {
            throw new BizException("作品不存在: " + id);
        }
        return R.ok(rows.get(0));
    }

    /** 指标趋势：来自每日快照，用于判断"是真爆还是老本" */
    @GetMapping("/{id}/trend")
    public R<List<Map<String, Object>>> trend(@PathVariable Long id,
                                              @RequestParam(defaultValue = "30") int days) {
        int d = Math.min(Math.max(days, 1), 365);
        List<Map<String, Object>> rows = jdbc.queryForList(
                """
                SELECT snapshot_date AS date, view_count AS viewCount, like_count AS likeCount,
                       comment_count AS commentCount, heat_score AS heatScore
                  FROM content_snapshot
                 WHERE content_id = ? AND snapshot_date >= DATE_SUB(CURDATE(), INTERVAL ? DAY)
                 ORDER BY snapshot_date
                """,
                id, d);
        return R.ok(rows);
    }

    /** 该作品在哪些榜上出现过、最好名次是多少 */
    @GetMapping("/{id}/ranks")
    public R<List<Map<String, Object>>> ranks(@PathVariable Long id) {
        List<Map<String, Object>> rows = jdbc.queryForList(
                """
                SELECT rr.window_code AS windowCode, rr.metric_code AS metricCode,
                       rr.platform_scope AS platformScope, rr.category_code AS categoryCode,
                       MIN(rr.rank_no) AS bestRank,
                       SUBSTRING_INDEX(GROUP_CONCAT(rr.rank_no ORDER BY rr.batch_id DESC), ',', 1) AS latestRank,
                       COUNT(DISTINCT rr.batch_id) AS appearBatches,
                       MIN(b.biz_date) AS firstSeenDate
                  FROM rank_result rr
                  JOIN rank_batch b ON b.id = rr.batch_id
                 WHERE rr.content_id = ?
                 GROUP BY rr.window_code, rr.metric_code, rr.platform_scope, rr.category_code
                 ORDER BY rr.window_code, rr.metric_code
                """,
                id);
        return R.ok(rows);
    }

    /** 顶部卡片：今日新增 / 总量等 */
    @GetMapping("/stats")
    public R<Map<String, Object>> stats() {
        Map<String, Object> m = jdbc.queryForMap(
                """
                SELECT COUNT(*) AS total,
                       SUM(publish_time >= CURDATE()) AS todayNew,
                       SUM(publish_time >= DATE_SUB(NOW(), INTERVAL 7 DAY)) AS weekNew,
                       MAX(stat_updated_at) AS lastUpdate
                  FROM content WHERE is_deleted = 0
                """);
        return R.ok(m);
    }

    /** 每日入库趋势（看板折线图） */
    @GetMapping("/daily-trend")
    public R<List<Map<String, Object>>> dailyTrend(@RequestParam(defaultValue = "7") int days) {
        int d = Math.min(Math.max(days, 1), 90);
        List<Map<String, Object>> rows = jdbc.queryForList(
                """
                SELECT DATE(first_seen_at) AS date, p.code AS platform, COUNT(*) AS cnt
                  FROM content c JOIN platform p ON p.id = c.platform_id
                 WHERE c.first_seen_at >= DATE_SUB(CURDATE(), INTERVAL ? DAY)
                 GROUP BY DATE(first_seen_at), p.code
                 ORDER BY date
                """,
                d);
        return R.ok(rows);
    }

    /** 平台内容占比（看板环形图） */
    @GetMapping("/platform-share")
    public R<List<Map<String, Object>>> platformShare() {
        return R.ok(jdbc.queryForList(
                """
                SELECT p.code AS platform, p.name AS platformName, COUNT(*) AS cnt
                  FROM content c JOIN platform p ON p.id = c.platform_id
                 WHERE c.is_deleted = 0 AND c.publish_time >= ?
                 GROUP BY p.code, p.name
                """,
                LocalDate.now().minusDays(30)));
    }
}
