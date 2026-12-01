package com.hotrank;

import org.mybatis.spring.annotation.MapperScan;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.scheduling.annotation.EnableScheduling;

import com.hotrank.config.HotRankProperties;

@SpringBootApplication
@EnableScheduling
@EnableConfigurationProperties(HotRankProperties.class)
@MapperScan("com.hotrank.module.rank.mapper")
public class HotRankApplication {

    public static void main(String[] args) {
        SpringApplication.run(HotRankApplication.class, args);
    }
}
