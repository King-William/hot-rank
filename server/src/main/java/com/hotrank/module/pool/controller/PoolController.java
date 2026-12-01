package com.hotrank.module.pool.controller;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import com.hotrank.common.BizException;
import com.hotrank.common.R;

import lombok.Data;

/**
 * 候选池配置。它直接决定榜单的覆盖率 —— 池子越大，越接近"全网爆款"。
 */
@RestController
@RequestMapping("/api/v1/pool")
public class PoolController {

    private final JdbcTemplate jdbc;

    public PoolController(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    private Integer platformId(String code) {
        List<Integer> ids = jdbc.queryForList(
                "SELECT id FROM platform WHERE code = ?", Integer.class, code);
        if (ids.isEmpty()) {
            throw new BizException("平台不存在: " + code);
        }
        return ids.get(0);
    }

    // ---------- 关键词池 ----------

    @GetMapping("/keywords")
    public R<List<Map<String, Object>>> keywords(@RequestParam(defaultValue = "bilibili") String platform) {
        return R.ok(jdbc.queryForList(
                """
                SELECT k.id, k.keyword, k.weight, k.sort_type AS sortType,
                       k.enabled, k.last_crawled_at AS lastCrawledAt, k.created_at AS createdAt
                  FROM keyword_pool k
                 WHERE k.platform_id = ?
                 ORDER BY k.weight DESC, k.id
                """,
                platformId(platform)));
    }

    @Data
    public static class KeywordReq {
        private String platform = "bilibili";
        private String keyword;
        private Integer weight = 100;
        private String sortType = "HOT";
    }

    @PostMapping("/keywords")
    public R<Void> addKeyword(@RequestBody KeywordReq req) {
        if (req.getKeyword() == null || req.getKeyword().isBlank()) {
            throw new BizException("关键词不能为空");
        }
        Integer pid = platformId(req.getPlatform());
        try {
            jdbc.update(
                    "INSERT INTO keyword_pool(platform_id, keyword, weight, sort_type) VALUES (?,?,?,?)",
                    pid, req.getKeyword().trim(), req.getWeight(), req.getSortType());
        } catch (org.springframework.dao.DuplicateKeyException e) {
            throw new BizException("关键词已存在");
        }
        return R.ok();
    }

    @PutMapping("/keywords/{id}")
    public R<Void> updateKeyword(@PathVariable Integer id, @RequestBody KeywordReq req) {
        int n = jdbc.update(
                """
                UPDATE keyword_pool
                   SET keyword = COALESCE(?, keyword),
                       weight = COALESCE(?, weight),
                       sort_type = COALESCE(?, sort_type)
                 WHERE id = ?
                """,
                req.getKeyword(), req.getWeight(), req.getSortType(), id);
        if (n == 0) {
            throw new BizException("关键词不存在: " + id);
        }
        return R.ok();
    }

    @DeleteMapping("/keywords/{id}")
    public R<Void> deleteKeyword(@PathVariable Integer id) {
        jdbc.update("DELETE FROM keyword_pool WHERE id = ?", id);
        return R.ok();
    }

    @Data
    public static class BatchKeywordReq {
        private String platform = "bilibili";
        private List<String> keywords = new ArrayList<>();
        private Integer weight = 80;
    }

    /** 批量导入：一行一个关键词 */
    @PostMapping("/keywords/batch")
    public R<Map<String, Integer>> batchKeywords(@RequestBody BatchKeywordReq req) {
        Integer pid = platformId(req.getPlatform());
        int inserted = 0;
        int skipped = 0;
        for (String raw : req.getKeywords()) {
            String kw = raw == null ? "" : raw.trim();
            if (kw.isEmpty()) {
                continue;
            }
            try {
                inserted += jdbc.update(
                        "INSERT INTO keyword_pool(platform_id, keyword, weight) VALUES (?,?,?)",
                        pid, kw, req.getWeight());
            } catch (org.springframework.dao.DuplicateKeyException e) {
                skipped++;
            }
        }
        java.util.Map<String, Integer> res = new java.util.HashMap<>();
        res.put("inserted", inserted);
        res.put("skipped", skipped);
        return R.ok(res);
    }

    // ---------- 达人监控池 ----------

    @GetMapping("/watchlist")
    public R<List<Map<String, Object>>> watchlist(@RequestParam(defaultValue = "bilibili") String platform) {
        return R.ok(jdbc.queryForList(
                """
                SELECT w.id, w.platform_uid AS platformUid, w.nickname, w.remark,
                       w.enabled, w.last_crawled_at AS lastCrawledAt
                  FROM watchlist w
                 WHERE w.platform_id = ?
                 ORDER BY w.id DESC
                """,
                platformId(platform)));
    }

    @Data
    public static class WatchReq {
        private String platform = "bilibili";
        private String platformUid;
        private String nickname;
        private String remark;
    }

    @PostMapping("/watchlist")
    public R<Void> addWatch(@RequestBody WatchReq req) {
        if (req.getPlatformUid() == null || req.getPlatformUid().isBlank()) {
            throw new BizException("达人 ID 不能为空");
        }
        Integer pid = platformId(req.getPlatform());
        try {
            jdbc.update(
                    "INSERT INTO watchlist(platform_id, platform_uid, nickname, remark) VALUES (?,?,?,?)",
                    pid, req.getPlatformUid().trim(), req.getNickname(), req.getRemark());
        } catch (org.springframework.dao.DuplicateKeyException e) {
            throw new BizException("该达人已在监控池中");
        }
        return R.ok();
    }

    @DeleteMapping("/watchlist/{id}")
    public R<Void> deleteWatch(@PathVariable Integer id) {
        jdbc.update("DELETE FROM watchlist WHERE id = ?", id);
        return R.ok();
    }
}
