package com.hotrank.config;

import org.springframework.boot.context.properties.ConfigurationProperties;

/**
 * 后台业务配置，对应 application.yml 的 hotrank.* 节点。
 */
@ConfigurationProperties(prefix = "hotrank")
public class HotRankProperties {

    private String internalToken = "hot-rank-internal";
    private String recalcCron = "0 30 2 * * ?";
    private int debounceSeconds = 300;
    private int keepBatches = 7;
    private int topN = 100;

    public String getInternalToken() {
        return internalToken;
    }

    public void setInternalToken(String internalToken) {
        this.internalToken = internalToken;
    }

    public String getRecalcCron() {
        return recalcCron;
    }

    public void setRecalcCron(String recalcCron) {
        this.recalcCron = recalcCron;
    }

    public int getDebounceSeconds() {
        return debounceSeconds;
    }

    public void setDebounceSeconds(int debounceSeconds) {
        this.debounceSeconds = debounceSeconds;
    }

    public int getKeepBatches() {
        return keepBatches;
    }

    public void setKeepBatches(int keepBatches) {
        this.keepBatches = keepBatches;
    }

    public int getTopN() {
        return topN;
    }

    public void setTopN(int topN) {
        this.topN = topN;
    }
}
