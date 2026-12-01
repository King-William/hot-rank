# 热榜雷达 · 多平台爆款内容监测

拉取抖音 / B站 / 小红书 的爆火视频与笔记，按 **9 个时间窗口 × 4 个维度**生成 TOP100 榜单，并提供采集监控、候选池配置与趋势分析的管理后台。

技术栈：**Python 采集 + Spring Boot 3 后台 + Vue3 前端**，MySQL 8 单库，个人工具形态（单用户、单机部署）。

---

## 一、先读这一节：数据口径（重要）

这个系统**不是**"全网全量 TOP100"，而是**候选池内 TOP100**。原因不是实现偷懒，而是平台不提供全量数据：

- 平台只暴露「榜单 / 热门流 / 搜索结果」，不提供"某天发布的全部作品"
- 排名接口返回的是**平台自己的榜单**（通常含大量历史经典视频，不能用于"近 1 天"）
- 因此要覆盖"近 N 天的新爆款"，只能靠**关键词搜索 + 发布时间过滤**

候选池由三层组成：

| 来源 | 作用 | 任务 |
|---|---|---|
| 平台榜单（全站 + 19 个分区） | 抓平台公认的历史/当期爆款 | `bili_rank_all` |
| 热门流 | 抓近期热门 | `bili_popular` |
| **关键词搜索（9 个窗口各查一次）** | **抓"近 N 天的新爆款"，是 D1/D3/D5/D7 的主力** | `bili_search` |
| 关键词池 + 达人池 | 决定搜索覆盖面，可在后台增删 | `keyword_pool` / `watchlist` |

**结论**：关键词越贴近你关注的赛道，榜单越接近"你想要的爆款"。这是产品设计上的取舍，不是 bug。

另一个必须知道的事实：

- **近 1/3/5/7/30 天**：覆盖率好（实测近 1 天窗口 800+ 条候选）
- **本季度 / 本年**：覆盖率好
- **上季度 / 去年**：覆盖率取决于候选池是否覆盖到那些时段的老作品，通常偏低
  （前端会在窗口上打 `hint` 提示。要做到真正准确，需要从上线起每天打快照，或用第三方历史数据补齐）

---

## 二、实时拉取 vs 拉取入库（结论）

**必须入库，查询一律走库。** 只在两处发实时请求：手动"立即执行"采集、手动"重算榜单"。

理由是一个关键观察：**累计口径下，"时间窗口"只是一个 `publish_time` 的过滤条件**。

一个作品 `发布于 11-20，点赞 12 万`，这个数字对"近7天榜""近30天榜""本季度榜"都成立，
只是不该出现在"近1天榜"。所以：

```
1 次采集  → 得到候选池全部作品的当前累计指标
          → 9 个窗口 = 9 个 WHERE publish_time 区间
          → 4 个维度 = 4 个 ORDER BY 列
          → 一条 SQL 的窗口函数一次性产出全部 36 个榜
```

**采集成本与窗口数完全解耦。** 若改成"打开页面就实时拉"，需要按窗口重复请求
（9 窗口 × 15 关键词 × 2 页 ≈ 270 次），单次刷新要 3 分钟，且小红书账号当天必封。

实测：一次全量重算 **约 6 秒**产出 **5.6 万行**榜单结果。

---

## 三、快速启动

### 0. 环境要求

| 组件 | 版本 | 说明 |
|---|---|---|
| JDK | 21 | 已用 `F:\workspace\java\jdk-21.0.1` |
| Maven | 3.9+ | 已用 `F:\workspace\java\apache-maven-3.9.6` |
| Python | 3.11+ | 采集端，含 venv |
| Node | 18+ | 前端 |
| MySQL | 8.0 | `127.0.0.1:3307`，账号 `root / root123456` |

### 1. 初始化数据库

```bash
# 建库
mysql -uroot -proot123456 -P3307 -h127.0.0.1 \
  -e "CREATE DATABASE IF NOT EXISTS hot_rank DEFAULT CHARSET utf8mb4 COLLATE utf8mb4_0900_ai_ci;"

# 建表 + 种子数据（必须带 utf8mb4，否则中文报 Data too long / 注释乱码）
MB="/f/workspace/java/class-manager/.tools/mysql-8.0.28-winx64/bin"
"$MB/mysql.exe" -uroot -proot123456 -P3307 -h127.0.0.1 --default-character-set=utf8mb4 \
  hot_rank < deploy/sql/V1__schema.sql
"$MB/mysql.exe" -uroot -proot123456 -P3307 -h127.0.0.1 --default-character-set=utf8mb4 \
  hot_rank < deploy/sql/V2__seed.sql
```

> 表/字段注释若已变成「骞冲彴瀛楀吀」这类乱码，说明当初导入时漏了 `--default-character-set=utf8mb4`。
> 乱码不可逆（字节已丢失），需按 schema 文件重新 ALTER：
> `./.venv/Scripts/python.exe -m app.tools.fix_comments`

### 2. 启动采集端

```bash
cd crawler
python -m venv .venv                       # 首次
./.venv/Scripts/python.exe -m pip install -i https://pypi.tuna.tsinghua.edu.cn/simple -r requirements.txt
./.venv/Scripts/python.exe -m app.main list          # 查看任务
./.venv/Scripts/python.exe -m app.main run bili_rank_all bili_search   # 手动跑一次
./.venv/Scripts/python.exe -m app.main                # 启动定时调度
```

### 3. 启动后台

```bash
cd server
mvn spring-boot:run          # http://127.0.0.1:8080
```

### 4. 启动前端

```bash
cd web
npm install --registry=https://registry.npmmirror.com
npm run dev                  # http://localhost:5173
```

> 前端已配置 `/api` 代理到 `127.0.0.1:8080`，无需额外跨域配置。

---

## 四、目录结构

```
hot-rank/
├── crawler/                      # Python 采集端
│   ├── app/
│   │   ├── main.py               # 调度器入口 + 手动触发轮询 + CLI
│   │   ├── config.py             # pydantic-settings 读 .env
│   │   ├── core/
│   │   │   ├── http.py           # UA/限流/重试/原始 JSON 归档
│   │   │   ├── ratelimit.py      # 令牌桶
│   │   │   ├── windows.py        # D1/D7/Q_PRE 等窗口 → 时间区间
│   │   │   └── log.py
│   │   ├── sources/
│   │   │   ├── base.py           # SourceAdapter 抽象（便于切换第三方 API）
│   │   │   └── self_crawl/
│   │   │       ├── bilibili.py   # 榜单/热门/搜索/详情
│   │   │       └── bili_wbi.py   # WBI 签名（搜索接口必需）
│   │   ├── pipeline/
│   │   │   ├── normalizer.py     # 各平台 → 统一 ContentDTO（含 heat_score）
│   │   │   └── writer.py         # 批量幂等 UPSERT（creator/content/snapshot）
│   │   ├── models/db.py
│   │   ├── scheduler/jobs.py     # 任务编排 + 熔断 + 回调后台
│   │   └── tools/bootstrap.py    # 一键接入：登录检测 + 启用任务 + 首采
│   └── data/raw/YYYY-MM-DD/      # 原始响应归档，接口改版后可回溯重解析
│
├── server/                       # Spring Boot 3.3.5
│   └── src/main/java/com/hotrank/
│       ├── module/rank/          # 榜单查询 + 重算 + 批次 + 调度
│       ├── module/content/       # 作品详情/趋势/上榜记录
│       ├── module/task/          # 采集任务与日志监控
│       ├── module/pool/          # 关键词池 / 达人池
│       └── module/system/        # 健康检查 / 数据规模
│
├── web/                          # Vue3 + Vite + Element Plus + ECharts
│   └── src/views/{Rank,Dashboard,Task,Pool,Settings}View.vue
│
├── deploy/sql/                   # V1 建表 / V2 种子
└── scripts/
    ├── 开启抖音小红书采集.bat      # 一键接入（起 Chrome + 登录 + 启用 + 首采）
    └── start-chrome-debug.bat     # 只启动带调试端口的 Chrome
```

---

## 五、榜单计算核心 SQL（节选）

把「窗口」变成一张 9 行的派生表，与 `content` 做 JOIN，再 `CROSS JOIN` 展开维度，
用 `ROW_NUMBER()` 一次产出全部榜单：

```sql
INSERT INTO rank_result (...)
SELECT #{batchId}, t.window_code, t.metric_code, t.platform_scope, 'ALL',
       t.rn, t.content_id, t.metric_value, ...
FROM (
  SELECT w.window_code, m.metric_code, p.code AS platform_scope, c.id AS content_id,
         CASE m.metric_code WHEN 'VIEW' THEN c.view_count
              WHEN 'LIKE' THEN c.like_count ELSE c.comment_count END AS metric_value,
         ROW_NUMBER() OVER (
           PARTITION BY w.window_code, m.metric_code, p.code
           ORDER BY CASE m.metric_code WHEN 'VIEW' THEN c.view_count
                WHEN 'LIKE' THEN c.like_count ELSE c.comment_count END DESC, c.id
         ) AS rn
    FROM content c
    JOIN platform p ON p.id = c.platform_id
    JOIN ( SELECT 'D1', ?, ? UNION ALL SELECT 'D7', ?, ? /* ...9 个窗口 */ ) w
      ON c.publish_time >= w.start_dt AND c.publish_time < w.end_dt
    CROSS JOIN (SELECT 'VIEW' metric_code UNION ALL SELECT 'LIKE' UNION ALL SELECT 'COMMENT') m
   WHERE c.is_deleted = 0
) t
WHERE t.rn <= 100;
```

**跨平台榜不使用原始指标混排**（抖音播放量天然碾压 B站一个数量级），改用对数化综合热度：

```
heat_score = 0.50·log10(播放) + 0.35·log10(点赞) + 0.15·log10(评论)
```

对数压缩后量纲差异从 100 倍降到 2 倍以内，是工程上最省事且效果稳定的做法。

**批次原子切换**：新批次全量写入期间线上仍查旧批次，写完后 Redis/DB 指针切到新批次，
保证翻页时不会出现"第 3 页榜单已变"的错乱。

---

## 六、接入抖音 / 小红书（一键脚本）

这两个平台**必须用你的真实浏览器登录态**。原因：抖音的 `a_bogus + x-secsdk-web-signature`、
小红书的 `x-s / x-t` 签名算法都在混淆 JS 里，自造等于每周跟版本。
本系统的做法是**连上你的 Chrome，让浏览器自己算签名**，我们再从网络响应里把 JSON 抄下来
（`--remote-debugging-port` + CDP，Playwright 只负责连接，不启动无头浏览器）。

### 一键脚本（推荐）

双击 **`scripts\开启抖音小红书采集.bat`**，然后：

1. 脚本自动拉起带调试端口的 Chrome，并打开抖音、小红书
2. 你在那个窗口里**扫码登录这两个平台**，回黑窗口按任意键
3. 脚本自动完成：登录态检测 → 启用采集任务 → 立即跑一次首采 → 打印结果

成功的样子：

```
① 检查 Chrome 调试端口 (9222)
  ✓ 端口可用（Chrome/131.0.6778.86）
② 检查各平台登录态
  ✓ 抖音   已登录
  ✓ 小红书  已登录
③ 启用采集任务
  ✓ 抖音   已启用 3 个任务
  ✓ 小红书  已启用 2 个任务
④ 立即执行一次首采（验证链路真的通）
  ▶ 抖音 开始采集（可能需要 10~60 秒）...
  ✓ 抖音 抓到 3 条，新增 3 条
```

脚本执行完**不需要再做任何操作**，采集调度会按 cron 继续跑。

> ⚠️ 采集期间**不要关闭那个 Chrome 窗口**。登录态保存在独立配置目录
> `%LOCALAPPDATA%\HotRankChrome`，只需登录一次。
>
> ⚠️ **必须用独立的 `--user-data-dir`**：已经开着的 Chrome 不会重新开调试端口，
> 用日常 profile 是起不来的。
>
> ⚠️ **9222 被 headless Chrome 占用 = 小红书必然 0 条**。之前跑过自动化工具留下的
> 无界面 Chrome 会一直占着这个端口，脚本看到"端口已开"就复用它，而它没有任何登录态。
> 现在接入脚本和 `app.main check` 都会识别 headless 并直接拦下：
> 先结束那个进程（`taskkill /F /IM chrome.exe`）再重跑。

### 抖音 / 小红书 的数据口径（为什么只有几十条）

| 平台 | 实际拿得到的 | 阈值（`params_json`） |
|---|---|---|
| 抖音 | 官方「热点榜」视频流 `/aweme/v1/web/channel/hotspot`，一次会话约 **26 条**；**不是**"全部热门视频" | `{"max_age_days":7,"min_like":50000}` |
| 抖音搜索 | 热词榜自动取词 → `search?type=video`，每个词几十条，**必须登录**才返回 | `dy_search`：`{"scroll":4,"keyword_limit":8,"min_like":50000}` |
| 小红书 | 发现页/搜索 feed，`note_card` 无发布时间，靠详情页补（`detail_limit` 条/次） | `{"max_age_days":7,"min_like":10000,"detail_limit":20}` |

也就是说：**想看到"近 7 天几十万赞"量级的抖音榜，靠热点榜接口是不够的，必须登录后开
`dy_search`**（默认停用，登录成功后一键脚本只启用 `dy_hot`；要开搜索请自己
`UPDATE crawl_task SET enabled=1 WHERE task_code='dy_search'`）。

阈值是**入库前**过滤的：不达标的作品不会写进 `content`，所以也不会出现在任何榜单上。
改阈值直接改 `crawl_task.params_json`，无需重启采集端（每次任务运行都会重新读库）。

### 手动排查（脚本报错时用）

```bash
# 只自检，不改任何状态
cd crawler
./.venv/Scripts/python.exe -m app.main check

# 也可以单独跑引导（等于脚本的第③④步）
./.venv/Scripts/python.exe -m app.tools.bootstrap
```

若调试端口起不来，先关掉所有 `HotRankChrome` 窗口再重试 —— 端口被已有实例占用是最常见原因。

### 已知限制（务必知道）

| 项 | 情况 |
|---|---|
| 抖音播放量 | web 接口**不返回真实播放量**（`play_count` 恒为 0），已按"缺失"处理，不写 0 |
| 抖音发布时间 | `create_time` 有值，窗口排名可用 |
| 抖音数据量 | 热点榜接口一次会话只有约 26 条，凑不成 TOP100；要量必须开 `dy_search`（需登录） |
| 小红书发布时间 | 发现页/搜索的 `note_card` **不带时间**，现在对高赞候选逐条打开详情页补 `time`（`detail_limit` 控制，默认 20 条/次）；补不到的会丢弃并记日志 |
| 小红书浏览量 | 接口不返回，按缺失处理（不写 0） |
| 未登录 / 登录失效 | 小红书会 302 到 `/login`，现在直接报 `LOGIN_REQUIRED` 并给出可执行提示，不再伪装成「未采集到数据」 |
| 热度可比性 | 因缺播放量，热度公式改为**按可用指标重新归一分母**，避免这两个平台被系统性压低 |
| Chrome 未启动 | 任务直接**跳过**且不记失败日志；错误码 `CHROME_OFFLINE` 只在真正请求失败时出现 |
| 在后台开关任务 | 立即生效（调度器注册了全部任务，运行时判断 `enabled`），无需重启采集端 |


---

## 七、API 一览

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/v1/rank/boards` | 窗口/维度/平台元数据 + 当前批次 |
| GET | `/api/v1/rank/list` | `window&metric&platform&page&size` |
| GET | `/api/v1/rank/top` | 看板用 TOP N |
| GET | `/api/v1/rank/compare` | 多窗口对照 |
| POST | `/api/v1/rank/recalc` | 手动重算 |
| GET | `/api/v1/rank/batches` | 批次列表 |
| GET | `/api/v1/rank/coverage` | 各平台入榜条数（覆盖率体检） |
| GET | `/api/v1/rank/export` | 导出 CSV（UTF-8 BOM，Excel 直接打开） |
| GET | `/api/v1/content/{id}` | 作品详情 |
| GET | `/api/v1/content/{id}/trend` | 指标趋势（来自每日快照） |
| GET | `/api/v1/content/{id}/ranks` | 上榜记录 |
| GET | `/api/v1/task/list｜logs｜overview｜accounts` | 采集监控 |
| POST | `/api/v1/task/{id}/trigger` | 手动触发（写 `trigger_at`，采集端 60s 内消费） |
| GET/POST/PUT/DELETE | `/api/v1/pool/keywords｜watchlist` | 候选池配置 |
| GET | `/api/v1/system/health｜stats` | 健康与数据规模 |
| POST | `/internal/crawl/finished` | 采集端回调（`X-Internal-Token`），触发 debounce 重算 |

---

## 八、已知限制与后续计划

| # | 限制 | 影响 | 计划 |
|---|---|---|---|
| 1 | 分区筛选未开放 | 各平台分区体系不兼容；B站搜索返回子分区 tid（116 个），榜单返回主分区（19 个），强行混用会口径错乱 | M4 补一份 B站官方分区树做 sub→main 映射 |
| 2 | 抖音/小红书需手动开启 Chrome | 已实现采集器，但需先按第六节完成 CDP 登录 | 见第六节 |
| 3 | 上季度/去年覆盖率低 | 候选池难以覆盖很久以前的作品 | 快照积累 90 天后开启"增量榜"口径 |
| 4 | 增长榜未开放 | 需要 ≥2 天快照才能算增量 | 快照每日自动累积，M4 开放 |
| 4b | 小红书缺发布时间 | 发现页/搜索不返回时间，条目被丢弃 | M3.5 逐条取详情补全 |
| 5 | 导出为 CSV 而非 xlsx | 避免引入 EasyExcel 依赖 | CSV 带 BOM，Excel 双开正常 |
| 6 | 无登录鉴权 | 个人工具，仅本机/内网使用 | 公网部署前必须加口令 |

---

## 九、合规红线（务必遵守）

1. 只采集**公开可见**内容，不碰私信、手机号、身份证等隐私数据
2. **不绕过**登录权限、**不破解**验证码
3. 频率控制在人类浏览水平（B站 QPS ≤ 3，抖音/小红书 ≤ 0.5）
4. **仅个人研究使用，不商用、不对外售卖数据、不二次分发原文**
5. 保留采集日志与原始归档，便于自证非恶意

> 已有判例：某企业抓取小红书 294 万次公开笔记并商业化售卖，获利 11 万元，
> 最终因绕开技术防护、违反 Robots 协议、构成不正当竞争被判赔 **110 万元**。
