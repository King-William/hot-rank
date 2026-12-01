package com.hotrank.module.rank.service;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.dao.DataAccessException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;

import com.hotrank.common.BizException;
import com.hotrank.config.HotRankProperties;
import com.hotrank.module.rank.RankMeta;
import com.hotrank.module.rank.RankWindow;
import com.hotrank.module.rank.RankWindowResolver;
import com.hotrank.module.rank.dto.BatchVO;
import com.hotrank.module.rank.mapper.RankMapper;

/**
 * 榜单重算：一个小批次原子地重算全部 9 窗口 × 4 维度。
 *
 * 核心思路：把"窗口"变成一张 9 行的派生表，与 content 做 JOIN，
 * 再用 CROSS JOIN 展开 3 个维度，靠 ROW_NUMBER() 一次算出所有榜。
 *
 * v1 只产出「每平台 × 窗口 × 维度」与「跨平台综合热度」两类榜；
 * 分区榜暂不做 —— 各平台分区体系互不兼容，且搜索接口返回子分区 tid，
 * 与榜单接口的主分区 tid 无法直接对齐，强行混用会导致口径错乱。
 * 这样采集成本与窗口数完全解耦 —— 一次采集支撑 9 个窗口。
 */
@Service
public class RankRecalcService {

    private static final Logger log = LoggerFactory.getLogger(RankRecalcService.class);

    private final RankMapper rankMapper;
    private final RankWindowResolver windowResolver;
    private final HotRankProperties props;
    private final JdbcTemplate jdbc;

    private final Object lock = new Object();
    private volatile boolean running = false;
    private volatile Long currentBatchId;

    public RankRecalcService(RankMapper rankMapper,
                             RankWindowResolver windowResolver,
                             HotRankProperties props,
                             JdbcTemplate jdbc) {
        this.rankMapper = rankMapper;
        this.windowResolver = windowResolver;
        this.props = props;
        this.jdbc = jdbc;
    }

    public boolean isRunning() {
        return running;
    }

    public Long getCurrentBatchId() {
        return currentBatchId;
    }

    /**
     * 执行一次全量重算。已在进行中时直接返回当前批次号。
     */
    public Long recalc(String triggerType) {
        synchronized (lock) {
            if (running) {
                log.info("榜单重算已在进行中，跳过本次触发(batchId={})", currentBatchId);
                return currentBatchId;
            }
            running = true;
        }

        BatchVO batch = new BatchVO();
        batch.setBizDate(java.time.LocalDate.now());
        batch.setTriggerType(triggerType);
        rankMapper.insertBatch(batch);
        Long batchId = batch.getId();
        currentBatchId = batchId;
        long t0 = System.currentTimeMillis();
        log.info("▶ 开始重算榜单 batchId={} trigger={}", batchId, triggerType);

        try {
            List<RankWindow> windows = windowResolver.resolveAll();
            int topN = props.getTopN();

            int platformRows = rankMapper.insertPlatformRanks(batchId, windows, topN);
            int crossRows = rankMapper.insertCrossPlatformRanks(batchId, windows, topN);
            int total = platformRows + crossRows;

            int cost = (int) (System.currentTimeMillis() - t0);
            rankMapper.updateBatchSuccess(batchId, total, cost);
            log.info("■ 重算完成 batchId={} 平台榜={} 综合榜={} 合计={} 耗时={}ms",
                    batchId, platformRows, crossRows, total, cost);

            cleanupOldBatches();
            return batchId;
        } catch (Exception e) {
            log.error("重算失败 batchId={}", batchId, e);
            rankMapper.deleteResultByBatch(batchId);
            rankMapper.updateBatchFailed(batchId, truncate(e.getMessage(), 400));
            currentBatchId = null;
            throw new BizException("榜单重算失败: " + e.getMessage());
        } finally {
            running = false;
        }
    }

    private void cleanupOldBatches() {
        try {
            rankMapper.deleteBatchOlderThan(props.getKeepBatches());
        } catch (DataAccessException e) {
            log.warn("清理旧批次失败(忽略): {}", e.getMessage());
        }
    }

    public BatchVO getBatch(Long id) {
        return rankMapper.selectBatch(id);
    }

    public List<BatchVO> recentBatches(int limit) {
        return rankMapper.selectRecentBatches(limit);
    }

    /** 当前对外生效的批次：最近一个 SUCCESS 批次 */
    public Long latestSuccessBatchId() {
        return rankMapper.selectLatestSuccessBatchId();
    }

    public Long previousSuccessBatchId(Long currentId) {
        if (currentId == null) {
            return null;
        }
        List<BatchVO> recent = rankMapper.selectRecentBatches(20);
        for (BatchVO b : recent) {
            if ("SUCCESS".equals(b.getStatus()) && b.getId() < currentId) {
                return b.getId();
            }
        }
        return null;
    }

    /** 各平台的入榜条数，用于"数据健康"提示 */
    public List<Map<String, Object>> coverage(Long batchId, String window) {
        if (batchId == null) {
            return new ArrayList<>();
        }
        return rankMapper.selectCoverage(batchId, window);
    }

    private static String truncate(String s, int max) {
        if (s == null) {
            return null;
        }
        return s.length() <= max ? s : s.substring(0, max);
    }

    /** 供健康检查使用：content 表规模 */
    public long contentCount() {
        Long n = jdbc.queryForObject("SELECT COUNT(*) FROM content WHERE is_deleted = 0", Long.class);
        return n == null ? 0 : n;
    }

    public void validateWindowMetric(String window, String metric) {
        if (!RankMeta.isValidWindow(window)) {
            throw new BizException("未知时间窗口: " + window);
        }
        if (!RankMeta.isValidMetric(metric)) {
            throw new BizException("未知排序维度: " + metric);
        }
    }
}
