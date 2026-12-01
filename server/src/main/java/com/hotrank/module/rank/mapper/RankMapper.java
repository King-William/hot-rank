package com.hotrank.module.rank.mapper;

import java.time.LocalDate;
import java.util.List;

import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;

import com.hotrank.module.rank.RankWindow;
import com.hotrank.module.rank.dto.BatchVO;
import com.hotrank.module.rank.dto.RankItemVO;

@Mapper
public interface RankMapper {

    // ---------- 批次 ----------

    int insertBatch(BatchVO batch);

    int updateBatchSuccess(@Param("id") Long id,
                           @Param("rowCount") int rowCount,
                           @Param("durationMs") int durationMs);

    int updateBatchFailed(@Param("id") Long id, @Param("remark") String remark);

    BatchVO selectBatch(@Param("id") Long id);

    Long selectLatestSuccessBatchId();

    List<BatchVO> selectRecentBatches(@Param("limit") int limit);

    int deleteResultByBatch(@Param("batchId") Long batchId);

    int deleteBatchOlderThan(@Param("keep") int keep);

    // ---------- 重算 ----------

    int insertPlatformRanks(@Param("batchId") Long batchId,
                            @Param("windows") List<RankWindow> windows,
                            @Param("topN") int topN);

    int insertCrossPlatformRanks(@Param("batchId") Long batchId,
                                 @Param("windows") List<RankWindow> windows,
                                 @Param("topN") int topN);

    // ---------- 查询 ----------

    List<RankItemVO> selectRankList(@Param("batchId") Long batchId,
                                    @Param("window") String window,
                                    @Param("metric") String metric,
                                    @Param("platform") String platform,
                                    @Param("category") String category,
                                    @Param("offset") int offset,
                                    @Param("size") int size);

    long countRankList(@Param("batchId") Long batchId,
                       @Param("window") String window,
                       @Param("metric") String metric,
                       @Param("platform") String platform,
                       @Param("category") String category);

    /** 上一批次同榜的名次映射 contentId -> rankNo */
    List<RankItemVO> selectPreviousRanks(@Param("batchId") Long batchId,
                                        @Param("window") String window,
                                        @Param("metric") String metric,
                                        @Param("platform") String platform,
                                        @Param("category") String category);

    List<RankItemVO> selectTop(@Param("batchId") Long batchId,
                               @Param("window") String window,
                               @Param("metric") String metric,
                               @Param("platform") String platform,
                               @Param("limit") int limit);

    /** 各平台在各窗口下的入榜条数，用于体检/看板 */
    List<java.util.Map<String, Object>> selectCoverage(@Param("batchId") Long batchId,
                                                       @Param("window") String window);

    LocalDate selectLatestBizDate();
}
