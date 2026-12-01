-- ============================================================
-- 多平台爆款内容热榜 — 数据库结构 V1
-- MySQL 8.0+  (utf8mb4)
-- ============================================================
-- 重要：必须保证客户端以 utf8mb4 读取本文件，否则中文注释会以 GBK
-- 误读后写入，出现“骞冲彴瀛楀吀”这类乱码（且部分字节丢失不可逆）。
--   mysql --default-character-set=utf8mb4 -u root -p < V1__schema.sql
-- 下面的 SET NAMES 是第二道保险，避免忘记加参数。
SET NAMES utf8mb4;

-- ---------- 平台字典 ----------
CREATE TABLE IF NOT EXISTS platform (
  id           TINYINT UNSIGNED NOT NULL AUTO_INCREMENT,
  code         VARCHAR(32)  NOT NULL COMMENT 'bilibili/douyin/xiaohongshu',
  name         VARCHAR(64)  NOT NULL,
  has_view     TINYINT(1)   NOT NULL DEFAULT 1 COMMENT '是否提供播放/浏览量',
  content_type TINYINT      NOT NULL DEFAULT 1 COMMENT '1视频 2图文',
  theme_color  VARCHAR(16)  DEFAULT NULL COMMENT '前端徽标颜色',
  sort_no      INT          NOT NULL DEFAULT 0,
  enabled      TINYINT(1)   NOT NULL DEFAULT 1,
  PRIMARY KEY (id),
  UNIQUE KEY uk_code (code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='平台字典';

-- ---------- 分区/类目 ----------
CREATE TABLE IF NOT EXISTS category (
  id          INT UNSIGNED NOT NULL AUTO_INCREMENT,
  platform_id TINYINT UNSIGNED NOT NULL,
  code        VARCHAR(64)  NOT NULL COMMENT '分区标识，B站为 rid',
  name        VARCHAR(64)  NOT NULL,
  sort_no     INT          NOT NULL DEFAULT 0,
  enabled     TINYINT(1)   NOT NULL DEFAULT 1,
  PRIMARY KEY (id),
  UNIQUE KEY uk_plat_code (platform_id, code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='平台分区/类目';

-- ---------- 创作者 ----------
CREATE TABLE IF NOT EXISTS creator (
  id              BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  platform_id     TINYINT UNSIGNED NOT NULL,
  platform_uid    VARCHAR(96)  NOT NULL COMMENT 'B站mid/抖音sec_uid/小红书user_id',
  nickname        VARCHAR(128) NOT NULL DEFAULT '',
  avatar_url      VARCHAR(1024) DEFAULT NULL,
  home_url        VARCHAR(1024) DEFAULT NULL,
  follower_count  BIGINT       DEFAULT NULL,
  is_watched      TINYINT(1)   NOT NULL DEFAULT 0,
  first_seen_at   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  last_seen_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_plat_uid (platform_id, platform_uid)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='创作者';

-- ---------- 作品主表（当前累计指标） ----------
CREATE TABLE IF NOT EXISTS content (
  id                  BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  platform_id         TINYINT UNSIGNED NOT NULL,
  platform_content_id VARCHAR(96)  NOT NULL COMMENT 'bvid/aweme_id/note_id',
  content_type        TINYINT      NOT NULL DEFAULT 1 COMMENT '1视频 2图文 3文章',
  title               VARCHAR(512) NOT NULL DEFAULT '',
  cover_url           VARCHAR(1024) DEFAULT NULL,
  content_url         VARCHAR(1024) DEFAULT NULL,
  creator_id          BIGINT UNSIGNED DEFAULT NULL,
  creator_name        VARCHAR(128) DEFAULT NULL COMMENT '冗余，避免榜单查询 join',
  category_code       VARCHAR(64)  DEFAULT NULL,
  category_name       VARCHAR(64)  DEFAULT NULL COMMENT '分区名称，仅展示用（各平台分区体系不同，不做跨平台筛选）',
  publish_time        DATETIME     NOT NULL,
  duration_sec        INT          DEFAULT NULL,
  tags                VARCHAR(512) DEFAULT NULL,

  view_count          BIGINT       DEFAULT NULL COMMENT '播放/浏览量，缺失为 NULL',
  like_count          BIGINT       DEFAULT NULL,
  comment_count       BIGINT       DEFAULT NULL,
  share_count         BIGINT       DEFAULT NULL,
  collect_count       BIGINT       DEFAULT NULL,
  danmaku_count       BIGINT       DEFAULT NULL,
  coin_count          BIGINT       DEFAULT NULL,
  heat_score          DECIMAL(18,4) DEFAULT NULL COMMENT '跨平台归一热度',

  source_pool         VARCHAR(32)  NOT NULL DEFAULT 'RANK' COMMENT 'RANK/HOT/SEARCH/WATCH',
  suspect_flag        TINYINT      NOT NULL DEFAULT 0 COMMENT '0正常 1疑似刷量',
  first_seen_at       DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  last_seen_at        DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  stat_updated_at     DATETIME     DEFAULT NULL,
  is_deleted          TINYINT(1)   NOT NULL DEFAULT 0,

  PRIMARY KEY (id),
  UNIQUE KEY uk_plat_cid (platform_id, platform_content_id),
  KEY idx_plat_pub_like (platform_id, publish_time, like_count DESC),
  KEY idx_plat_pub_view (platform_id, publish_time, view_count DESC),
  KEY idx_plat_pub_cmt  (platform_id, publish_time, comment_count DESC),
  KEY idx_pub (publish_time),
  KEY idx_creator (creator_id),
  KEY idx_heat (heat_score DESC)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='作品主表';

-- ---------- 每日快照 ----------
CREATE TABLE IF NOT EXISTS content_snapshot (
  content_id    BIGINT UNSIGNED NOT NULL,
  snapshot_date DATE            NOT NULL,
  view_count    BIGINT          DEFAULT NULL,
  like_count    BIGINT          DEFAULT NULL,
  comment_count BIGINT          DEFAULT NULL,
  share_count   BIGINT          DEFAULT NULL,
  collect_count BIGINT          DEFAULT NULL,
  heat_score    DECIMAL(18,4)   DEFAULT NULL,
  created_at    DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (content_id, snapshot_date),
  KEY idx_date (snapshot_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='每日快照，增速榜与趋势曲线';

-- ---------- 采集任务 ----------
CREATE TABLE IF NOT EXISTS crawl_task (
  id               INT UNSIGNED NOT NULL AUTO_INCREMENT,
  task_code        VARCHAR(64)  NOT NULL,
  platform_id      TINYINT UNSIGNED NOT NULL,
  task_type        VARCHAR(32)  NOT NULL COMMENT 'RANK/HOT/SEARCH/DETAIL/WATCH',
  name             VARCHAR(128) NOT NULL,
  cron_expr        VARCHAR(64)  NOT NULL,
  params_json      JSON         DEFAULT NULL,
  qps_limit        DECIMAL(4,2) NOT NULL DEFAULT 1.00,
  page_interval_ms INT          NOT NULL DEFAULT 800,
  max_pages        INT          NOT NULL DEFAULT 1,
  enabled          TINYINT(1)   NOT NULL DEFAULT 1,
  last_run_at      DATETIME     DEFAULT NULL,
  last_status      VARCHAR(16)  DEFAULT NULL,
  next_run_at      DATETIME     DEFAULT NULL,
  trigger_at       DATETIME     DEFAULT NULL COMMENT '手动触发：由后台写入，采集端轮询消费后清空',
  PRIMARY KEY (id),
  UNIQUE KEY uk_code (task_code),
  KEY idx_plat (platform_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='采集任务配置';

-- ---------- 采集日志 ----------
CREATE TABLE IF NOT EXISTS crawl_log (
  id            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  task_id       INT UNSIGNED NOT NULL,
  task_code     VARCHAR(64)  NOT NULL DEFAULT '',
  platform_id   TINYINT UNSIGNED NOT NULL,
  trace_id      VARCHAR(48)  NOT NULL,
  started_at    DATETIME(3)  NOT NULL,
  finished_at   DATETIME(3)  DEFAULT NULL,
  duration_ms   INT          DEFAULT NULL,
  status        VARCHAR(16)  NOT NULL COMMENT 'RUNNING/SUCCESS/PARTIAL/FAILED',
  http_count    INT          NOT NULL DEFAULT 0,
  items_fetched INT          NOT NULL DEFAULT 0,
  items_new     INT          NOT NULL DEFAULT 0,
  items_updated INT          NOT NULL DEFAULT 0,
  error_code    VARCHAR(32)  DEFAULT NULL,
  error_msg     VARCHAR(1024) DEFAULT NULL,
  PRIMARY KEY (id),
  KEY idx_task_time (task_id, started_at DESC),
  KEY idx_time (started_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='采集日志';

-- ---------- 断点续采 ----------
CREATE TABLE IF NOT EXISTS crawl_cursor (
  task_id    INT UNSIGNED NOT NULL,
  cursor_key VARCHAR(128) NOT NULL,
  cursor_val VARCHAR(512) NOT NULL,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (task_id, cursor_key)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='断点续采游标';

-- ---------- 榜单批次 ----------
CREATE TABLE IF NOT EXISTS rank_batch (
  id           BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  biz_date     DATE         NOT NULL,
  trigger_type VARCHAR(16)  NOT NULL COMMENT 'CRON/MANUAL/AFTER_CRAWL',
  status       VARCHAR(16)  NOT NULL COMMENT 'RUNNING/SUCCESS/FAILED',
  row_count    INT          NOT NULL DEFAULT 0,
  started_at   DATETIME(3)  NOT NULL,
  finished_at  DATETIME(3)  DEFAULT NULL,
  duration_ms  INT          DEFAULT NULL,
  remark       VARCHAR(512) DEFAULT NULL,
  PRIMARY KEY (id),
  KEY idx_date (biz_date, id DESC)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='榜单计算批次';

-- ---------- 榜单结果 ----------
CREATE TABLE IF NOT EXISTS rank_result (
  id             BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  batch_id       BIGINT UNSIGNED NOT NULL,
  window_code    VARCHAR(16)  NOT NULL COMMENT 'D1/D3/D5/D7/D30/Q_CUR/Q_PRE/Y_CUR/Y_PRE',
  metric_code    VARCHAR(16)  NOT NULL COMMENT 'VIEW/LIKE/COMMENT/HEAT',
  platform_scope VARCHAR(32)  NOT NULL,
  category_code  VARCHAR(64)  NOT NULL DEFAULT 'ALL',
  rank_no        SMALLINT UNSIGNED NOT NULL,
  content_id     BIGINT UNSIGNED NOT NULL,
  metric_value   BIGINT       NOT NULL,
  view_count     BIGINT       DEFAULT NULL,
  like_count     BIGINT       DEFAULT NULL,
  comment_count  BIGINT       DEFAULT NULL,
  heat_score     DECIMAL(18,4) DEFAULT NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uk_slot (batch_id, window_code, metric_code, platform_scope, category_code, rank_no),
  KEY idx_query (window_code, metric_code, platform_scope, category_code, batch_id, rank_no),
  KEY idx_content (content_id),
  KEY idx_batch (batch_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='榜单结果快照';

-- ---------- 关键词候选池 ----------
CREATE TABLE IF NOT EXISTS keyword_pool (
  id              INT UNSIGNED NOT NULL AUTO_INCREMENT,
  platform_id     TINYINT UNSIGNED NOT NULL,
  keyword         VARCHAR(128) NOT NULL,
  category_code   VARCHAR(64)  DEFAULT NULL,
  weight          SMALLINT     NOT NULL DEFAULT 100,
  sort_type       VARCHAR(16)  NOT NULL DEFAULT 'HOT' COMMENT 'HOT/TIME',
  enabled         TINYINT(1)   NOT NULL DEFAULT 1,
  last_crawled_at DATETIME     DEFAULT NULL,
  created_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_plat_kw (platform_id, keyword)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='搜索关键词池';

-- ---------- 达人监控池 ----------
CREATE TABLE IF NOT EXISTS watchlist (
  id              INT UNSIGNED NOT NULL AUTO_INCREMENT,
  platform_id     TINYINT UNSIGNED NOT NULL,
  creator_id      BIGINT UNSIGNED DEFAULT NULL,
  platform_uid    VARCHAR(96)  NOT NULL,
  nickname        VARCHAR(128) DEFAULT NULL,
  remark          VARCHAR(256) DEFAULT NULL,
  enabled         TINYINT(1)   NOT NULL DEFAULT 1,
  last_crawled_at DATETIME     DEFAULT NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uk_plat_uid (platform_id, platform_uid)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='达人监控池';

-- ---------- 账号登录态 ----------
CREATE TABLE IF NOT EXISTS account (
  id            INT UNSIGNED NOT NULL AUTO_INCREMENT,
  platform_id   TINYINT UNSIGNED NOT NULL,
  account_name  VARCHAR(64)  NOT NULL,
  cookie_enc    TEXT         DEFAULT NULL,
  status        VARCHAR(16)  NOT NULL DEFAULT 'UNKNOWN' COMMENT 'VALID/EXPIRED/BANNED/UNKNOWN/NA',
  fail_count    INT          NOT NULL DEFAULT 0,
  last_check_at DATETIME     DEFAULT NULL,
  last_used_at  DATETIME     DEFAULT NULL,
  remark        VARCHAR(256) DEFAULT NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uk_plat_acc (platform_id, account_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='平台账号登录态';

-- ---------- 数据源开关 ----------
CREATE TABLE IF NOT EXISTS data_source (
  id          INT UNSIGNED NOT NULL AUTO_INCREMENT,
  platform_id TINYINT UNSIGNED NOT NULL,
  source_type VARCHAR(16)  NOT NULL COMMENT 'SELF_CRAWL/THIRD_PARTY',
  provider    VARCHAR(64)  NOT NULL,
  priority    TINYINT      NOT NULL DEFAULT 1,
  enabled     TINYINT(1)   NOT NULL DEFAULT 1,
  config_json JSON         DEFAULT NULL,
  PRIMARY KEY (id),
  KEY idx_plat (platform_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='数据源适配开关（降级用）';
