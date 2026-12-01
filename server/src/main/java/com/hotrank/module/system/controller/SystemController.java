package com.hotrank.module.system.controller;

import java.time.Duration;
import java.time.LocalDateTime;
import java.util.HashMap;
import java.util.Map;

import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import com.hotrank.common.R;
import com.hotrank.module.rank.dto.BatchVO;
import com.hotrank.module.rank.service.RankRecalcService;

@RestController
@RequestMapping("/api/v1/system")
public class SystemController {

    private final JdbcTemplate jdbc;
    private final RankRecalcService recalcService;

    public SystemController(JdbcTemplate jdbc, RankRecalcService recalcService) {
        this.jdbc = jdbc;
        this.recalcService = recalcService;
    }

    @GetMapping("/health")
    public R<Map<String, Object>> health() {
        Map<String, Object> m = new HashMap<>();
        m.put("db", "up");

        LocalDateTime lastCrawl = jdbc.queryForObject(
                "SELECT MAX(started_at) FROM crawl_log", LocalDateTime.class);
        Long minutesAgo = lastCrawl == null ? null
                : Duration.between(lastCrawl, LocalDateTime.now()).toMinutes();
        // 采集端 2 小时一轮，超过 180 分钟视为心跳异常
        String crawlerStatus = (minutesAgo == null) ? "UNKNOWN"
                : (minutesAgo <= 180 ? "UP" : "STALE");
        m.put("crawler", crawlerStatus);
        m.put("lastCrawlAt", lastCrawl);
        m.put("minutesSinceCrawl", minutesAgo);

        Long batchId = recalcService.latestSuccessBatchId();
        m.put("currentBatchId", batchId);
        m.put("recalcRunning", recalcService.isRunning());
        if (batchId != null) {
            BatchVO b = recalcService.getBatch(batchId);
            m.put("batchFinishedAt", b.getFinishedAt());
            m.put("batchRowCount", b.getRowCount());
        }
        return R.ok(m);
    }

    @GetMapping("/stats")
    public R<Map<String, Object>> stats() {
        Map<String, Object> m = new HashMap<>();
        m.put("contentTotal", jdbc.queryForObject(
                "SELECT COUNT(*) FROM content WHERE is_deleted = 0", Long.class));
        m.put("contentToday", jdbc.queryForObject(
                "SELECT COUNT(*) FROM content WHERE publish_time >= CURDATE()", Long.class));
        m.put("snapshotTotal", jdbc.queryForObject(
                "SELECT COUNT(*) FROM content_snapshot", Long.class));
        m.put("rankResultTotal", jdbc.queryForObject(
                "SELECT COUNT(*) FROM rank_result", Long.class));
        m.put("crawlLogTotal", jdbc.queryForObject(
                "SELECT COUNT(*) FROM crawl_log", Long.class));
        m.put("dbSizeMb", jdbc.queryForObject(
                """
                SELECT ROUND(SUM(data_length + index_length) / 1024 / 1024, 1)
                  FROM information_schema.tables WHERE table_schema = DATABASE()
                """, Double.class));
        m.put("keywordTotal", jdbc.queryForObject(
                "SELECT COUNT(*) FROM keyword_pool WHERE enabled = 1", Long.class));
        m.put("watchTotal", jdbc.queryForObject(
                "SELECT COUNT(*) FROM watchlist WHERE enabled = 1", Long.class));
        return R.ok(m);
    }
}
