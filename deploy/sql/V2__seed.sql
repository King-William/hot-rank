-- ============================================================
-- 种子数据 V2
-- ============================================================
-- 与 V1 相同：务必以 utf8mb4 导入，否则中文（平台名/分区名）会变乱码
--   mysql --default-character-set=utf8mb4 -u root -p < V2__seed.sql
SET NAMES utf8mb4;

INSERT INTO platform (id, code, name, has_view, content_type, theme_color, sort_no, enabled) VALUES
  (1, 'bilibili',    'B站',    1, 1, '#FB7299', 10, 1),
  (2, 'douyin',      '抖音',    1, 1, '#00F2EA', 20, 1),
  (3, 'xiaohongshu', '小红书',  1, 2, '#FF2442', 30, 1)
ON DUPLICATE KEY UPDATE name = VALUES(name);

-- B站主分区（ranking/v2 支持的主分区 rid）
INSERT INTO category (platform_id, code, name, sort_no, enabled) VALUES
  (1, '0',   '全站',   0,  1),
  (1, '1',   '动画',   10, 1),
  (1, '3',   '音乐',   20, 1),
  (1, '4',   '游戏',   30, 1),
  (1, '5',   '军事',   40, 1),
  (1, '11',  '电视剧', 50, 1),
  (1, '13',  '番剧',   60, 1),
  (1, '23',  '电影',   70, 1),
  (1, '36',  '知识',   80, 1),
  (1, '119', '鬼畜',   90, 1),
  (1, '129', '舞蹈',   100,1),
  (1, '155', '时尚',   110,1),
  (1, '160', '生活',   120,1),
  (1, '167', '国创',   130,1),
  (1, '177', '纪录片', 140,1),
  (1, '181', '影视',   150,1),
  (1, '188', '科技',   160,1),
  (1, '211', '美食',   170,1),
  (1, '217', '动物圈', 180,1),
  (1, '234', '运动',   190,1)
ON DUPLICATE KEY UPDATE name = VALUES(name), sort_no = VALUES(sort_no);

-- B站采集任务
INSERT INTO crawl_task (task_code, platform_id, task_type, name, cron_expr, params_json, qps_limit, page_interval_ms, max_pages, enabled) VALUES
  ('bili_rank_all', 1, 'RANK',   'B站全站排行榜',  '0 */2 * * *',  '{"rid":"0"}',                        3.00, 500, 1, 1),
  ('bili_rank_cat', 1, 'RANK',   'B站分区排行榜',  '10 */2 * * *', '{"mode":"all_categories"}',                                 2.00, 600, 1, 1),
  ('bili_popular',  1, 'HOT',    'B站热门流',      '0 */3 * * *',  '{"ps":20}',                          2.00, 600, 5, 1),
  ('bili_detail',   1, 'DETAIL', 'B站作品详情补全', '30 */6 * * *', '{"limit":300}',  1.50, 700, 1, 1),
  ('bili_search',   1, 'SEARCH', 'B站关键词搜索',   '20 */4 * * *', '{"pages":2,"page_size":30,"windows":["D1","D3","D5","D7","D30","Q_CUR","Q_PRE","Y_CUR","Y_PRE"]}', 1.50, 700, 2, 1)
ON DUPLICATE KEY UPDATE name = VALUES(name), cron_expr = VALUES(cron_expr), params_json = VALUES(params_json);

-- 抖音 / 小红书（CDP 采集，需要登录态；阈值见 V3 注释）
INSERT INTO crawl_task (task_code, platform_id, task_type, name, cron_expr, params_json, qps_limit, page_interval_ms, max_pages, enabled) VALUES
  ('dy_hot',        2, 'HOT',    '抖音热点视频流',  '*/30 * * * *', '{"scroll":12,"max_age_days":7,"min_like":50000}', 1.00, 3000, 1, 1),
  ('dy_feed',       2, 'RANK',   '抖音热榜备用采集', '0 */2 * * *',  '{"scroll":8,"max_age_days":7,"min_like":50000}', 0.50, 3000, 8, 0),
  ('dy_search',     2, 'SEARCH', '抖音热词搜索',    '20 */4 * * *', '{"scroll":4,"keyword_limit":8,"max_age_days":7,"min_like":50000}', 0.50, 3000, 4, 0),
  ('xhs_discover',  3, 'RANK',   '小红书发现页',    '0 */4 * * *',  '{"scroll":6,"max_age_days":7,"min_like":10000,"detail_limit":20}', 0.50, 5000, 6, 0),
  ('xhs_search',    3, 'SEARCH', '小红书搜索',      '0 */8 * * *',  '{"scroll":4,"keyword_limit":6,"max_age_days":7,"min_like":10000,"detail_limit":20}', 0.50, 5000, 4, 0)
ON DUPLICATE KEY UPDATE name = VALUES(name), cron_expr = VALUES(cron_expr), params_json = VALUES(params_json);

-- B站搜索关键词池（决定"近 N 天新爆款"的覆盖范围，按需增删）
INSERT INTO keyword_pool (platform_id, keyword, weight, sort_type, enabled) VALUES
  (1, '游戏',   100, 'HOT', 1),
  (1, '搞笑',   95,  'HOT', 1),
  (1, '动画',   90,  'HOT', 1),
  (1, '美食',   90,  'HOT', 1),
  (1, '数码',   85,  'HOT', 1),
  (1, '科技',   85,  'HOT', 1),
  (1, '音乐',   85,  'HOT', 1),
  (1, '知识',   80,  'HOT', 1),
  (1, '影视',   80,  'HOT', 1),
  (1, '舞蹈',   75,  'HOT', 1),
  (1, '健身',   70,  'HOT', 1),
  (1, '汽车',   70,  'HOT', 1),
  (1, '生活',   70,  'HOT', 1),
  (1, '综艺',   65,  'HOT', 1),
  (1, 'AI',     65,  'HOT', 1)
ON DUPLICATE KEY UPDATE weight = VALUES(weight), enabled = VALUES(enabled);

-- 抖音 / 小红书关键词池（决定这两个平台的候选覆盖，按需增删）
INSERT INTO keyword_pool (platform_id, keyword, weight, sort_type, enabled) VALUES
  (2, '游戏',   100, 'HOT', 1),
  (2, '搞笑',   95,  'HOT', 1),
  (2, '美食',   90,  'HOT', 1),
  (2, '穿搭',   85,  'HOT', 1),
  (2, '数码',   85,  'HOT', 1),
  (2, '影视',   80,  'HOT', 1),
  (2, '知识',   75,  'HOT', 1),
  (2, '健身',   70,  'HOT', 1),
  (3, '护肤',   100, 'HOT', 1),
  (3, '穿搭',   95,  'HOT', 1),
  (3, '美食',   90,  'HOT', 1),
  (3, '家居',   85,  'HOT', 1),
  (3, '旅行',   85,  'HOT', 1),
  (3, '母婴',   80,  'HOT', 1),
  (3, '数码',   75,  'HOT', 1),
  (3, '健身',   70,  'HOT', 1)
ON DUPLICATE KEY UPDATE weight = VALUES(weight), enabled = VALUES(enabled);

-- 数据源开关
INSERT INTO data_source (platform_id, source_type, provider, priority, enabled) VALUES
  (1, 'SELF_CRAWL',  'self', 1, 1),
  (2, 'SELF_CRAWL',  'self', 1, 1),
  (3, 'SELF_CRAWL',  'self', 1, 1);

-- 账号登录态占位（B站榜单/热门无需登录）
INSERT INTO account (platform_id, account_name, status, remark) VALUES
  (1, 'bilibili-public', 'NA',    'B站公开接口，无需登录'),
  (2, 'douyin-main',     'UNKNOWN', 'M2 接入时填写'),
  (3, 'xhs-main',        'UNKNOWN', 'M3 接入时填写')
ON DUPLICATE KEY UPDATE remark = VALUES(remark);
