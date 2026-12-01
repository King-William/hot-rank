package com.hotrank.module.rank.dto;

import java.util.List;

import lombok.AllArgsConstructor;
import lombok.Data;

@Data
public class BoardsVO {

    private List<WindowVO> windows;
    private List<MetricVO> metrics;
    private List<PlatformVO> platforms;
    private BatchVO currentBatch;

    @Data
    @AllArgsConstructor
    public static class WindowVO {
        private String code;
        private String name;
        private String hint;
    }

    @Data
    @AllArgsConstructor
    public static class MetricVO {
        private String code;
        private String name;
    }

    @Data
    @AllArgsConstructor
    public static class PlatformVO {
        private String code;
        private String name;
        private String color;
    }
}
