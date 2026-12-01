package com.hotrank.module.rank.scheduler;

import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicLong;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

import com.hotrank.config.HotRankProperties;
import com.hotrank.module.rank.service.RankRecalcService;

/**
 * 重算触发：
 *  1) 采集完成后 debounce 重算（避免每跑一个任务就重算一次）
 *  2) 每日 CRON 兜底，保证每天至少有一个完整批次
 */
@Component
public class RankScheduler {

    private static final Logger log = LoggerFactory.getLogger(RankScheduler.class);

    private final RankRecalcService recalcService;
    private final HotRankProperties props;

    private final AtomicLong lastCrawlAt = new AtomicLong(0);
    private final AtomicBoolean dirty = new AtomicBoolean(false);

    public RankScheduler(RankRecalcService recalcService, HotRankProperties props) {
        this.recalcService = recalcService;
        this.props = props;
    }

    /** 采集端回调后调用：标记"有数据变更"，等待安静期再重算 */
    public void markDirty(String reason) {
        lastCrawlAt.set(System.currentTimeMillis());
        dirty.set(true);
        log.info("收到数据变更通知({})，将在 {} 秒安静期后重算", reason, props.getDebounceSeconds());
    }

    @Scheduled(fixedDelay = 60_000L, initialDelay = 60_000L)
    public void maybeRecalc() {
        if (!dirty.get()) {
            return;
        }
        long idle = System.currentTimeMillis() - lastCrawlAt.get();
        if (idle < props.getDebounceSeconds() * 1000L) {
            return;
        }
        if (!dirty.compareAndSet(true, false)) {
            return;
        }
        try {
            recalcService.recalc("AFTER_CRAWL");
        } catch (Exception e) {
            log.error("自动重算失败: {}", e.getMessage());
            dirty.set(true); // 下次再试
        }
    }

    @Scheduled(cron = "${hotrank.recalc-cron}")
    public void dailyRecalc() {
        log.info("每日兜底重算开始");
        try {
            recalcService.recalc("CRON");
        } catch (Exception e) {
            log.error("每日重算失败: {}", e.getMessage());
        }
    }
}
