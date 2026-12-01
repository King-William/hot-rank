package com.hotrank.module.rank.controller;

import java.util.Map;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import com.hotrank.common.R;
import com.hotrank.config.HotRankProperties;
import com.hotrank.module.rank.scheduler.RankScheduler;

/**
 * 采集端回调入口。用共享 token 鉴权，不接受外部访问。
 */
@RestController
@RequestMapping("/internal")
public class InternalController {

    private static final Logger log = LoggerFactory.getLogger(InternalController.class);

    private final RankScheduler scheduler;
    private final HotRankProperties props;

    public InternalController(RankScheduler scheduler, HotRankProperties props) {
        this.scheduler = scheduler;
        this.props = props;
    }

    @PostMapping("/crawl/finished")
    public R<Void> crawlFinished(@RequestHeader(value = "X-Internal-Token", required = false) String token,
                                 @RequestBody(required = false) Map<String, Object> body) {
        if (!props.getInternalToken().equals(token)) {
            log.warn("内部回调 token 不匹配，忽略");
            return R.fail(40300, "forbidden");
        }
        String task = body == null ? "-" : String.valueOf(body.get("taskCode"));
        scheduler.markDirty("task=" + task);
        return R.ok();
    }
}
