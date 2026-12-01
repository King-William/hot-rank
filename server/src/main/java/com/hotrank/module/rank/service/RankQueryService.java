package com.hotrank.module.rank.service;

import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;

import com.hotrank.common.BizException;
import com.hotrank.common.PageResult;
import com.hotrank.module.rank.RankMeta;
import com.hotrank.module.rank.dto.BatchVO;
import com.hotrank.module.rank.dto.BoardsVO;
import com.hotrank.module.rank.dto.RankItemVO;
import com.hotrank.module.rank.mapper.RankMapper;

@Service
public class RankQueryService {

    private static final String ALL = "ALL";

    private final RankMapper rankMapper;
    private final RankRecalcService recalcService;
    private final JdbcTemplate jdbc;

    public RankQueryService(RankMapper rankMapper,
                            RankRecalcService recalcService,
                            JdbcTemplate jdbc) {
        this.rankMapper = rankMapper;
        this.recalcService = recalcService;
        this.jdbc = jdbc;
    }

    // ---------- 元数据 ----------

    public BoardsVO boards() {
        BoardsVO vo = new BoardsVO();

        vo.setWindows(RankMeta.WINDOWS.stream()
                .map(w -> new BoardsVO.WindowVO(w.code(), w.name(), w.hint()))
                .toList());
        vo.setMetrics(RankMeta.METRICS.stream()
                .map(m -> new BoardsVO.MetricVO(m.code(), m.name()))
                .toList());

        List<BoardsVO.PlatformVO> platforms = jdbc.query(
                "SELECT code, name, theme_color FROM platform WHERE enabled = 1 ORDER BY sort_no",
                (rs, i) -> new BoardsVO.PlatformVO(rs.getString("code"), rs.getString("name"),
                        rs.getString("theme_color")));
        vo.setPlatforms(platforms);

        Long batchId = recalcService.latestSuccessBatchId();
        if (batchId != null) {
            vo.setCurrentBatch(recalcService.getBatch(batchId));
        }
        return vo;
    }

    // ---------- 榜单查询 ----------

    public PageResult<RankItemVO> list(String window, String metric, String platform,
                                       String category, int page, int size) {
        String plat = blankTo(platform, ALL);
        // v1 只提供平台级榜，category 恒为 ALL（分区榜见 RankRecalcService 类注释）
        String cat = ALL;
        String met = blankTo(metric, "LIKE");
        recalcService.validateWindowMetric(window, met);

        if (ALL.equals(plat)) {
            // 跨平台混排必须用对数热度，否则抖音/小红书的播放量会碾压 B站
            met = "HEAT";
        }

        Long batchId = recalcService.latestSuccessBatchId();
        if (batchId == null) {
            return PageResult.of(List.of(), 0, page, size);
        }

        int p = Math.max(page, 1);
        int s = Math.min(Math.max(size, 1), 100);
        long total = rankMapper.countRankList(batchId, window, met, plat, cat);
        if (total == 0) {
            return PageResult.of(List.of(), 0, p, s);
        }

        List<RankItemVO> records = rankMapper.selectRankList(
                batchId, window, met, plat, cat, (p - 1) * s, s);
        fillRankDelta(records, batchId, window, met, plat, cat);
        return PageResult.of(records, total, p, s);
    }

    public List<RankItemVO> top(String window, String metric, String platform, int limit) {
        String plat = blankTo(platform, ALL);
        String met = ALL.equals(plat) ? "HEAT" : blankTo(metric, "LIKE");
        recalcService.validateWindowMetric(window, met);
        Long batchId = recalcService.latestSuccessBatchId();
        if (batchId == null) {
            return List.of();
        }
        return rankMapper.selectTop(batchId, window, met, plat, Math.min(Math.max(limit, 1), 100));
    }

    /** 多窗口对照：同一个维度下，各窗口的 TOP N 并排比较 */
    public Map<String, List<RankItemVO>> compare(List<String> windows, String metric,
                                                 String platform, int limit) {
        Map<String, List<RankItemVO>> result = new LinkedHashMap<>();
        for (String w : windows) {
            result.put(w, top(w, metric, platform, limit));
        }
        return result;
    }

    private void fillRankDelta(List<RankItemVO> records, Long batchId, String window,
                               String metric, String platform, String category) {
        Long prevBatch = recalcService.previousSuccessBatchId(batchId);
        if (prevBatch == null) {
            records.forEach(r -> r.setRankDelta(null));
            return;
        }
        List<RankItemVO> prev = rankMapper.selectPreviousRanks(
                prevBatch, window, metric, platform, category);
        Map<Long, Integer> prevMap = new HashMap<>(prev.size() * 2);
        for (RankItemVO r : prev) {
            prevMap.put(r.getContentId(), r.getRankNo());
        }
        for (RankItemVO r : records) {
            Integer old = prevMap.get(r.getContentId());
            r.setPreviousRank(old);
            r.setRankDelta(old == null ? null : old - r.getRankNo());
        }
    }

    // ---------- 导出 ----------

    public byte[] exportCsv(String window, String metric, String platform, String category) {
        List<RankItemVO> rows = new ArrayList<>();
        int page = 1;
        while (true) {
            PageResult<RankItemVO> pr = list(window, metric, platform, category, page, 100);
            rows.addAll(pr.records());
            if (rows.size() >= pr.total() || pr.records().isEmpty()) {
                break;
            }
            page++;
        }

        StringBuilder sb = new StringBuilder();
        // BOM 让 Excel 正确识别 UTF-8
        sb.append('\uFEFF');
        sb.append("排名,平台,标题,作者,分区,播放量,点赞量,评论量,热度,发布时间,链接\n");
        for (RankItemVO r : rows) {
            sb.append(r.getRankNo()).append(',')
              .append(csv(r.getPlatformName())).append(',')
              .append(csv(r.getTitle())).append(',')
              .append(csv(r.getCreatorName())).append(',')
              .append(csv(r.getCategoryName() == null ? r.getCategoryCode() : r.getCategoryName())).append(',')
              .append(num(r.getViewCount())).append(',')
              .append(num(r.getLikeCount())).append(',')
              .append(num(r.getCommentCount())).append(',')
              .append(r.getHeatScore() == null ? "" : r.getHeatScore()).append(',')
              .append(r.getPublishTime() == null ? "" : r.getPublishTime()).append(',')
              .append(csv(r.getContentUrl())).append('\n');
        }
        return sb.toString().getBytes(StandardCharsets.UTF_8);
    }

    private static String num(Long v) {
        return v == null ? "" : v.toString();
    }

    private static String csv(String v) {
        if (v == null) {
            return "";
        }
        String s = v.replace("\"", "\"\"").replace("\n", " ").replace("\r", " ");
        return "\"" + s + "\"";
    }

    private static String blankTo(String v, String def) {
        return (v == null || v.isBlank()) ? def : v;
    }

    public BatchVO batch(Long id) {
        BatchVO b = recalcService.getBatch(id);
        if (b == null) {
            throw new BizException("批次不存在: " + id);
        }
        return b;
    }

    public List<BatchVO> batches(int limit) {
        return recalcService.recentBatches(Math.min(Math.max(limit, 1), 50));
    }
}
