package com.hotrank.module.rank.dto;

import java.time.LocalDateTime;

import lombok.Data;

@Data
public class RankItemVO {
    private Integer rankNo;
    private Long contentId;
    private String platform;
    private String platformName;
    private String title;
    private String coverUrl;
    private String contentUrl;
    private String creatorName;
    private Long creatorId;
    private String categoryCode;
    private String categoryName;
    private LocalDateTime publishTime;
    private Integer durationSec;

    private String metricCode;
    private Long metricValue;
    private Long viewCount;
    private Long likeCount;
    private Long commentCount;
    private Double heatScore;

    private Integer suspectFlag;
    /** 与上一批次同榜对比的名次变化，正数=上升 */
    private Integer rankDelta;
    private Integer previousRank;
}
