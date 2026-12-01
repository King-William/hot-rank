package com.hotrank.module.rank.dto;

import java.time.LocalDate;
import java.time.LocalDateTime;

import lombok.Data;

@Data
public class BatchVO {
    private Long id;
    private LocalDate bizDate;
    private String triggerType;
    private String status;
    private Integer rowCount;
    private LocalDateTime startedAt;
    private LocalDateTime finishedAt;
    private Integer durationMs;
    private String remark;
}
