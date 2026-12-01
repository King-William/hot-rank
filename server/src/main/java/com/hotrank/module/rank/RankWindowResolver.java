package com.hotrank.module.rank;

import java.time.LocalDate;
import java.time.LocalDateTime;
import java.util.ArrayList;
import java.util.List;

import org.springframework.stereotype.Component;

/**
 * 窗口区间解析。与 Python 端 app/core/windows.py 保持一致的语义：
 *  - Dn      : [现在 - n 天, 现在)
 *  - Q_CUR   : [本季度首日, 下季度首日)
 *  - Q_PRE   : [上季度首日, 本季度首日)
 *  - Y_CUR   : [本年 1/1, 次年 1/1)
 *  - Y_PRE   : [去年 1/1, 本年 1/1)
 */
@Component
public class RankWindowResolver {

    public List<RankWindow> resolveAll() {
        LocalDateTime now = LocalDateTime.now();
        List<RankWindow> list = new ArrayList<>(RankMeta.WINDOWS.size());
        for (RankMeta.WindowDef def : RankMeta.WINDOWS) {
            list.add(resolve(def.code(), now));
        }
        return list;
    }

    public RankWindow resolve(String code, LocalDateTime now) {
        LocalDate today = now.toLocalDate();
        LocalDate quarterStart = quarterStart(today);
        LocalDateTime endOfToday = today.plusDays(1).atStartOfDay();

        return switch (code) {
            case "D1" -> new RankWindow(code, now.minusDays(1), endOfToday);
            case "D3" -> new RankWindow(code, now.minusDays(3), endOfToday);
            case "D5" -> new RankWindow(code, now.minusDays(5), endOfToday);
            case "D7" -> new RankWindow(code, now.minusDays(7), endOfToday);
            case "D30" -> new RankWindow(code, now.minusDays(30), endOfToday);
            case "Q_CUR" -> new RankWindow(code,
                    quarterStart.atStartOfDay(), quarterStart.plusMonths(3).atStartOfDay());
            case "Q_PRE" -> new RankWindow(code,
                    quarterStart.minusMonths(3).atStartOfDay(), quarterStart.atStartOfDay());
            case "Y_CUR" -> new RankWindow(code,
                    LocalDate.of(today.getYear(), 1, 1).atStartOfDay(),
                    LocalDate.of(today.getYear() + 1, 1, 1).atStartOfDay());
            case "Y_PRE" -> new RankWindow(code,
                    LocalDate.of(today.getYear() - 1, 1, 1).atStartOfDay(),
                    LocalDate.of(today.getYear(), 1, 1).atStartOfDay());
            default -> throw new IllegalArgumentException("未知窗口: " + code);
        };
    }

    private LocalDate quarterStart(LocalDate d) {
        int month = ((d.getMonthValue() - 1) / 3) * 3 + 1;
        return LocalDate.of(d.getYear(), month, 1);
    }
}
