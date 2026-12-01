package com.hotrank.module.rank;

import java.time.LocalDateTime;

import lombok.AllArgsConstructor;
import lombok.Data;
import lombok.NoArgsConstructor;

/** 一个时间窗口的闭开区间 [start, end)。 */
@Data
@NoArgsConstructor
@AllArgsConstructor
public class RankWindow {
    private String code;
    private LocalDateTime start;
    private LocalDateTime end;
}
