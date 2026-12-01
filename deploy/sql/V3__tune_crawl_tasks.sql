-- ============================================================
-- V3：抖音 / 小红书任务调优
-- ============================================================
-- 背景（修复两个线上问题）：
--   1) 抖音旧实现把 douyin.com/hot 页面上所有 aweme 对象都当成热榜数据，
--      混入了推荐流/话题卡/历史视频，1 万赞甚至 2021 年的内容都入库。
--      现在只认官方热点榜接口 channel/hotspot，并加时间+点赞阈值过滤。
--   2) 小红书 note_card 不含发布时间，旧实现全部丢弃 → 一条都没有。
--      现在对高赞候选逐条打开详情页补 time（detail_limit 控制条数）。
--
-- 阈值说明：max_age_days / min_like 都在采集端过滤（入库前），未配置即不过滤。
--   抖音热榜：近 7 天 + 5 万赞（抖音「热点榜」接口一次会话只有约 26 条，
--             门槛再高会空榜；要"几十万赞"的量级请启用 dy_search 走热词搜索）。
--   小红书：近 7 天 + 1 万赞（小红书 1 万赞已是头部爆款）。
--   想调就改 params_json，例如 {"max_age_days":7,"min_like":100000}
-- ============================================================
SET NAMES utf8mb4;

UPDATE crawl_task
   SET name = '抖音热点视频流',
       params_json = '{"scroll":12,"max_age_days":7,"min_like":50000}',
       enabled = 1,
       cron_expr = '*/30 * * * *'
 WHERE task_code = 'dy_hot';

UPDATE crawl_task
   SET name = '抖音热榜备用采集',
       params_json = '{"scroll":8,"max_age_days":7,"min_like":50000}',
       enabled = 0
 WHERE task_code = 'dy_feed';

-- 抖音搜索：真正能拿到"近 7 天几十万赞"的通道，但必须登录后才有效
INSERT INTO crawl_task (task_code, platform_id, task_type, name, cron_expr, params_json,
                        qps_limit, page_interval_ms, max_pages, enabled) VALUES
  ('dy_search', 2, 'SEARCH', '抖音热词搜索',
   '20 */4 * * *',
   '{"scroll":4,"keyword_limit":8,"max_age_days":7,"min_like":50000}',
   0.50, 3000, 4, 0)
ON DUPLICATE KEY UPDATE name = VALUES(name), cron_expr = VALUES(cron_expr),
                        params_json = VALUES(params_json);

UPDATE crawl_task
   SET name = '小红书发现页',
       params_json = '{"scroll":6,"max_age_days":7,"min_like":10000,"detail_limit":20}',
       enabled = 0
 WHERE task_code = 'xhs_discover';

UPDATE crawl_task
   SET name = '小红书搜索',
       params_json = '{"scroll":4,"keyword_limit":6,"max_age_days":7,"min_like":10000,"detail_limit":20}',
       enabled = 0
 WHERE task_code = 'xhs_search';

-- 历史脏数据清理：V3 之前抖音的数据全部来自旧实现（抓首页/热榜页上的所有 aweme），
-- 混着推荐流、话题卡和 2021 年的老视频，不满足新口径，直接软删，
-- 避免它们继续出现在榜单上（榜单 SQL 会过滤 is_deleted=1）。
-- 用 CASE 而不是单向 UPDATE，保证脚本可重复执行。
UPDATE content
   SET is_deleted = CASE WHEN like_count IS NULL OR like_count < 50000 THEN 1 ELSE 0 END
 WHERE platform_id = 2;
