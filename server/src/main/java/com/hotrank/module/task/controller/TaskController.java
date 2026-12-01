package com.hotrank.module.task.controller;

import java.time.LocalDateTime;
import java.util.List;
import java.util.Map;

import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PatchMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import com.hotrank.common.BizException;
import com.hotrank.common.PageResult;
import com.hotrank.common.R;

import lombok.Data;

@RestController
@RequestMapping("/api/v1/task")
public class TaskController {

    private final JdbcTemplate jdbc;

    public TaskController(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    @Data
    public static class TaskVO {
        private Integer id;
        private String taskCode;
        private String platform;
        private String platformName;
        private String taskType;
        private String name;
        private String cronExpr;
        private Boolean enabled;
        private Double qpsLimit;
        private Integer pageIntervalMs;
        private Integer maxPages;
        private LocalDateTime lastRunAt;
        private String lastStatus;
        private Integer runs24h;
        private Integer success24h;
        private Long items24h;
    }

    @Data
    public static class CrawlLogVO {
        private Long id;
        private String taskCode;
        private String platform;
        private String status;
        private LocalDateTime startedAt;
        private Integer durationMs;
        private Integer httpCount;
        private Integer itemsFetched;
        private Integer itemsNew;
        private Integer itemsUpdated;
        private String errorCode;
        private String errorMsg;
    }

    @GetMapping("/list")
    public R<List<TaskVO>> list(@RequestParam(required = false) String platform) {
        String sql = """
                SELECT t.id, t.task_code, p.code AS platform, p.name AS platform_name,
                       t.task_type, t.name, t.cron_expr, t.enabled, t.qps_limit,
                       t.page_interval_ms, t.max_pages, t.last_run_at, t.last_status,
                       (SELECT COUNT(*) FROM crawl_log l
                         WHERE l.task_id = t.id AND l.started_at >= NOW() - INTERVAL 24 HOUR) AS runs24h,
                       (SELECT COALESCE(SUM(l.status = 'SUCCESS'), 0) FROM crawl_log l
                         WHERE l.task_id = t.id AND l.started_at >= NOW() - INTERVAL 24 HOUR) AS success24h,
                       (SELECT COALESCE(SUM(l.items_fetched), 0) FROM crawl_log l
                         WHERE l.task_id = t.id AND l.started_at >= NOW() - INTERVAL 24 HOUR) AS items24h
                  FROM crawl_task t JOIN platform p ON p.id = t.platform_id
                """;
        Object[] args;
        if (platform != null && !platform.isBlank()) {
            sql += " WHERE p.code = ?";
            args = new Object[] {platform};
        } else {
            args = new Object[] {};
        }
        sql += " ORDER BY t.platform_id, t.id";

        List<TaskVO> rows = jdbc.query(sql, (rs, i) -> {
            TaskVO v = new TaskVO();
            v.setId(rs.getInt("id"));
            v.setTaskCode(rs.getString("task_code"));
            v.setPlatform(rs.getString("platform"));
            v.setPlatformName(rs.getString("platform_name"));
            v.setTaskType(rs.getString("task_type"));
            v.setName(rs.getString("name"));
            v.setCronExpr(rs.getString("cron_expr"));
            v.setEnabled(rs.getBoolean("enabled"));
            v.setQpsLimit(rs.getDouble("qps_limit"));
            v.setPageIntervalMs(rs.getInt("page_interval_ms"));
            v.setMaxPages(rs.getInt("max_pages"));
            v.setLastRunAt(rs.getObject("last_run_at", LocalDateTime.class));
            v.setLastStatus(rs.getString("last_status"));
            v.setRuns24h(rs.getInt("runs24h"));
            v.setSuccess24h(rs.getInt("success24h"));
            v.setItems24h(rs.getLong("items24h"));
            return v;
        }, args);
        return R.ok(rows);
    }

    @PatchMapping("/{id}/enabled")
    public R<Void> setEnabled(@PathVariable Integer id,
                              @RequestParam boolean enabled) {
        int n = jdbc.update("UPDATE crawl_task SET enabled = ? WHERE id = ?", enabled, id);
        if (n == 0) {
            throw new BizException("任务不存在: " + id);
        }
        return R.ok();
    }

    /** 手动触发：写 trigger_at，采集端 60 秒内轮询消费 */
    @PostMapping("/{id}/trigger")
    public R<String> trigger(@PathVariable Integer id) {
        Integer enabled = jdbc.queryForObject(
                "SELECT enabled FROM crawl_task WHERE id = ?", Integer.class, id);
        if (enabled == null) {
            throw new BizException("任务不存在: " + id);
        }
        if (enabled == 0) {
            throw new BizException("任务已停用，请先启用");
        }
        jdbc.update("UPDATE crawl_task SET trigger_at = NOW() WHERE id = ?", id);
        return R.ok("已排队，采集端将在 60 秒内执行");
    }

    @Data
    public static class TaskConfigReq {
        private String cronExpr;
        private Double qpsLimit;
        private Integer pageIntervalMs;
    }

    @PatchMapping("/{id}/config")
    public R<Void> updateConfig(@PathVariable Integer id, @RequestBody TaskConfigReq req) {
        int n = jdbc.update(
                """
                UPDATE crawl_task
                   SET cron_expr = COALESCE(?, cron_expr),
                       qps_limit = COALESCE(?, qps_limit),
                       page_interval_ms = COALESCE(?, page_interval_ms)
                 WHERE id = ?
                """,
                req.getCronExpr(), req.getQpsLimit(), req.getPageIntervalMs(), id);
        if (n == 0) {
            throw new BizException("任务不存在: " + id);
        }
        return R.ok();
    }

    @GetMapping("/logs")
    public R<PageResult<CrawlLogVO>> logs(
            @RequestParam(required = false) Integer taskId,
            @RequestParam(required = false) String status,
            @RequestParam(defaultValue = "1") int page,
            @RequestParam(defaultValue = "20") int size) {

        StringBuilder where = new StringBuilder(" WHERE 1=1");
        java.util.List<Object> args = new java.util.ArrayList<>();
        if (taskId != null) {
            where.append(" AND l.task_id = ?");
            args.add(taskId);
        }
        if (status != null && !status.isBlank()) {
            where.append(" AND l.status = ?");
            args.add(status);
        }

        Long total = jdbc.queryForObject(
                "SELECT COUNT(*) FROM crawl_log l" + where, Long.class, args.toArray());
        int p = Math.max(page, 1);
        int s = Math.min(Math.max(size, 1), 200);

        List<Object> pageArgs = new java.util.ArrayList<>(args);
        pageArgs.add((p - 1) * s);
        pageArgs.add(s);

        List<CrawlLogVO> rows = jdbc.query(
                """
                SELECT l.id, l.task_code, p.code AS platform, l.status, l.started_at, l.duration_ms,
                       l.http_count, l.items_fetched, l.items_new, l.items_updated, l.error_code, l.error_msg
                  FROM crawl_log l JOIN platform p ON p.id = l.platform_id
                """ + where + " ORDER BY l.id DESC LIMIT ?, ?",
                (rs, i) -> {
                    CrawlLogVO v = new CrawlLogVO();
                    v.setId(rs.getLong("id"));
                    v.setTaskCode(rs.getString("task_code"));
                    v.setPlatform(rs.getString("platform"));
                    v.setStatus(rs.getString("status"));
                    v.setStartedAt(rs.getObject("started_at", LocalDateTime.class));
                    v.setDurationMs((Integer) rs.getObject("duration_ms", Integer.class));
                    v.setHttpCount(rs.getInt("http_count"));
                    v.setItemsFetched(rs.getInt("items_fetched"));
                    v.setItemsNew(rs.getInt("items_new"));
                    v.setItemsUpdated(rs.getInt("items_updated"));
                    v.setErrorCode(rs.getString("error_code"));
                    v.setErrorMsg(rs.getString("error_msg"));
                    return v;
                },
                pageArgs.toArray());

        return R.ok(PageResult.of(rows, total == null ? 0 : total, p, s));
    }

    /** 采集总览：今日统计 + 分平台 + 近 24 小时请求量 */
    @GetMapping("/overview")
    public R<Map<String, Object>> overview() {
        Map<String, Object> today = jdbc.queryForMap(
                """
                SELECT COUNT(*) AS runs,
                       COALESCE(SUM(status = 'SUCCESS'), 0) AS success,
                       COALESCE(SUM(status = 'FAILED'), 0) AS failed,
                       COALESCE(SUM(status = 'PARTIAL'), 0) AS partial,
                       COALESCE(SUM(items_fetched), 0) AS items,
                       COALESCE(SUM(items_new), 0) AS itemsNew,
                       COALESCE(SUM(http_count), 0) AS http
                  FROM crawl_log WHERE started_at >= CURDATE()
                """);

        List<Map<String, Object>> byPlatform = jdbc.queryForList(
                """
                SELECT p.code AS platform, p.name AS platformName,
                       COUNT(*) AS runs,
                       COALESCE(SUM(l.status = 'SUCCESS'), 0) AS success,
                       COALESCE(SUM(l.items_fetched), 0) AS items
                  FROM crawl_log l JOIN platform p ON p.id = l.platform_id
                 WHERE l.started_at >= CURDATE()
                 GROUP BY p.code, p.name
                """);

        List<Map<String, Object>> hourly = jdbc.queryForList(
                """
                SELECT DATE_FORMAT(started_at, '%m-%d %H:00') AS hour,
                       COUNT(*) AS runs,
                       COALESCE(SUM(http_count), 0) AS http
                  FROM crawl_log
                 WHERE started_at >= NOW() - INTERVAL 24 HOUR
                 GROUP BY hour
                 ORDER BY hour
                """);

        Integer running = jdbc.queryForObject(
                "SELECT COUNT(*) FROM crawl_log WHERE status = 'RUNNING'", Integer.class);
        LocalDateTime lastRun = jdbc.queryForObject(
                "SELECT MAX(started_at) FROM crawl_log", LocalDateTime.class);

        java.util.Map<String, Object> result = new java.util.HashMap<>();
        result.put("today", today);
        result.put("byPlatform", byPlatform);
        result.put("hourly", hourly);
        result.put("running", running == null ? 0 : running);
        result.put("lastRunAt", lastRun);
        return R.ok(result);
    }

    /** 账号登录态。B站走公开接口，标记为 NA */
    @GetMapping("/accounts")
    public R<List<Map<String, Object>>> accounts() {
        List<Map<String, Object>> rows = jdbc.queryForList(
                """
                SELECT a.id, p.code AS platform, p.name AS platformName, a.account_name AS accountName,
                       a.status, a.fail_count AS failCount, a.last_check_at AS lastCheckAt, a.remark
                  FROM account a JOIN platform p ON p.id = a.platform_id
                 ORDER BY p.sort_no
                """);
        return R.ok(rows);
    }
}
