package com.hotrank.module.rank;

import java.util.List;

/**
 * 榜单维度定义。窗口顺序即前端展示顺序。
 */
public final class RankMeta {

    private RankMeta() {
    }

    public record WindowDef(String code, String name, String hint) {
    }

    public record MetricDef(String code, String name) {
    }

    public static final List<WindowDef> WINDOWS = List.of(
            new WindowDef("D1", "近1天", null),
            new WindowDef("D3", "近3天", null),
            new WindowDef("D5", "近5天", null),
            new WindowDef("D7", "近7天", null),
            new WindowDef("D30", "近30天", null),
            new WindowDef("Q_CUR", "本季度", null),
            new WindowDef("Q_PRE", "上季度", "按发布时间归属，覆盖依赖历史候选池"),
            new WindowDef("Y_CUR", "本年", null),
            new WindowDef("Y_PRE", "去年", "按发布时间归属，覆盖依赖历史候选池")
    );

    public static final List<MetricDef> METRICS = List.of(
            new MetricDef("VIEW", "播放/浏览"),
            new MetricDef("LIKE", "点赞"),
            new MetricDef("COMMENT", "评论"),
            new MetricDef("HEAT", "综合热度")
    );

    public static boolean isValidWindow(String code) {
        return WINDOWS.stream().anyMatch(w -> w.code().equals(code));
    }

    public static boolean isValidMetric(String code) {
        return METRICS.stream().anyMatch(m -> m.code().equals(code));
    }
}
