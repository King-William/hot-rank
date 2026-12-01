package com.hotrank.module.rank.controller;

import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.List;
import java.util.Map;

import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import com.hotrank.common.PageResult;
import com.hotrank.common.R;
import com.hotrank.module.rank.dto.BatchVO;
import com.hotrank.module.rank.dto.BoardsVO;
import com.hotrank.module.rank.dto.RankItemVO;
import com.hotrank.module.rank.service.RankQueryService;
import com.hotrank.module.rank.service.RankRecalcService;

@RestController
@RequestMapping("/api/v1/rank")
public class RankController {

    private final RankQueryService queryService;
    private final RankRecalcService recalcService;

    public RankController(RankQueryService queryService, RankRecalcService recalcService) {
        this.queryService = queryService;
        this.recalcService = recalcService;
    }

    /** 筛选项元数据：窗口/维度/平台/分区 + 当前生效批次 */
    @GetMapping("/boards")
    public R<BoardsVO> boards() {
        return R.ok(queryService.boards());
    }

    @GetMapping("/list")
    public R<PageResult<RankItemVO>> list(
            @RequestParam(defaultValue = "D7") String window,
            @RequestParam(defaultValue = "LIKE") String metric,
            @RequestParam(defaultValue = "bilibili") String platform,
            @RequestParam(defaultValue = "ALL") String category,
            @RequestParam(defaultValue = "1") int page,
            @RequestParam(defaultValue = "20") int size) {
        return R.ok(queryService.list(window, metric, platform, category, page, size));
    }

    @GetMapping("/top")
    public R<List<RankItemVO>> top(
            @RequestParam(defaultValue = "D7") String window,
            @RequestParam(defaultValue = "LIKE") String metric,
            @RequestParam(defaultValue = "bilibili") String platform,
            @RequestParam(defaultValue = "10") int limit) {
        return R.ok(queryService.top(window, metric, platform, limit));
    }

    @GetMapping("/compare")
    public R<Map<String, List<RankItemVO>>> compare(
            @RequestParam(defaultValue = "D1,D7,D30") String windows,
            @RequestParam(defaultValue = "LIKE") String metric,
            @RequestParam(defaultValue = "bilibili") String platform,
            @RequestParam(defaultValue = "10") int limit) {
        List<String> ws = Arrays.stream(windows.split(","))
                .map(String::trim).filter(s -> !s.isEmpty()).toList();
        return R.ok(queryService.compare(ws, metric, platform, limit));
    }

    @PostMapping("/recalc")
    public R<Map<String, Object>> recalc() {
        Map<String, Object> result = new java.util.HashMap<>();
        if (recalcService.isRunning()) {
            result.put("running", true);
            result.put("batchId", recalcService.getCurrentBatchId());
            return R.ok(result);
        }
        Long batchId = recalcService.recalc("MANUAL");
        result.put("running", false);
        result.put("batchId", batchId);
        return R.ok(result);
    }

    @GetMapping("/batch/{id}")
    public R<BatchVO> batch(@PathVariable Long id) {
        return R.ok(queryService.batch(id));
    }

    @GetMapping("/batches")
    public R<List<BatchVO>> batches(@RequestParam(defaultValue = "10") int limit) {
        return R.ok(queryService.batches(limit));
    }

    /** 各窗口下各平台的入榜条数，用于判断候选池覆盖率 */
    @GetMapping("/coverage")
    public R<List<Map<String, Object>>> coverage(@RequestParam(defaultValue = "D7") String window) {
        return R.ok(recalcService.coverage(recalcService.latestSuccessBatchId(), window));
    }

    @GetMapping("/export")
    public ResponseEntity<byte[]> export(
            @RequestParam(defaultValue = "D7") String window,
            @RequestParam(defaultValue = "LIKE") String metric,
            @RequestParam(defaultValue = "bilibili") String platform,
            @RequestParam(defaultValue = "ALL") String category) {
        byte[] body = queryService.exportCsv(window, metric, platform, category);
        String name = "hotrank_" + window + "_" + metric + "_" + platform + ".csv";
        String encoded = URLEncoder.encode(name, StandardCharsets.UTF_8).replace("+", "%20");
        return ResponseEntity.ok()
                .header(HttpHeaders.CONTENT_DISPOSITION,
                        "attachment; filename=\"rank.csv\"; filename*=UTF-8''" + encoded)
                .contentType(new MediaType("text", "csv", StandardCharsets.UTF_8))
                .body(body);
    }
}
