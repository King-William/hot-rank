<script setup lang="ts">
import { nextTick, onMounted, ref } from 'vue'
import * as echarts from 'echarts'
import { api, type RankItem } from '@/api'
import { formatNumber, platformOf, timeAgo } from '@/utils/format'

const stats = ref<any>({})
const health = ref<any>({})
const tops = ref<Record<string, RankItem[]>>({})
const trendEl = ref<HTMLDivElement>()
const shareEl = ref<HTMLDivElement>()
let trendChart: echarts.ECharts | null = null
let shareChart: echarts.ECharts | null = null

const platforms = ['bilibili', 'douyin', 'xiaohongshu']

async function load() {
  const [s, h, trend, share] = await Promise.all([
    api.contentStats().catch(() => ({})),
    api.health().catch(() => ({})),
    api.dailyTrend(7).catch(() => []),
    api.platformShare().catch(() => []),
  ])
  stats.value = s
  health.value = h

  const topResults = await Promise.all(
    platforms.map((p) => api.rankTop({ window: 'D7', metric: 'LIKE', platform: p, limit: 5 }).catch(() => [])),
  )
  tops.value = Object.fromEntries(platforms.map((p, i) => [p, topResults[i]]))

  await nextTick()
  renderTrend(trend as any[])
  renderShare(share as any[])
}

function renderTrend(rows: any[]) {
  if (!trendEl.value) return
  const dates = [...new Set(rows.map((r) => String(r.date)))].sort()
  const series = platforms.map((p) => ({
    name: platformOf(p).name,
    type: 'line',
    smooth: true,
    symbol: 'circle',
    symbolSize: 4,
    data: dates.map((d) => rows.find((r) => String(r.date) === d && r.platform === p)?.cnt ?? 0),
    lineStyle: { width: 2, color: platformOf(p).color },
    itemStyle: { color: platformOf(p).color },
  }))
  trendChart ??= echarts.init(trendEl.value, 'dark')
  trendChart.setOption(
    {
      backgroundColor: 'transparent',
      grid: { left: 40, right: 16, top: 34, bottom: 26 },
      tooltip: { trigger: 'axis' },
      legend: { top: 0, textStyle: { color: '#8b949e', fontSize: 11 } },
      xAxis: {
        type: 'category',
        data: dates,
        axisLine: { lineStyle: { color: '#262d38' } },
        axisLabel: { color: '#8b949e', fontSize: 10 },
      },
      yAxis: {
        type: 'value',
        splitLine: { lineStyle: { color: '#1e242e' } },
        axisLabel: { color: '#8b949e', fontSize: 10 },
      },
      series,
    },
    true,
  )
  trendChart.resize()
}

function renderShare(rows: any[]) {
  if (!shareEl.value) return
  shareChart ??= echarts.init(shareEl.value, 'dark')
  shareChart.setOption(
    {
      backgroundColor: 'transparent',
      tooltip: { trigger: 'item' },
      legend: { bottom: 0, textStyle: { color: '#8b949e', fontSize: 11 } },
      series: [
        {
          type: 'pie',
          radius: ['48%', '70%'],
          center: ['50%', '44%'],
          avoidLabelOverlap: true,
          label: { show: false },
          itemStyle: { borderColor: '#161b22', borderWidth: 2 },
          data: rows.map((r) => ({
            name: platformOf(r.platform).name,
            value: r.cnt,
            itemStyle: { color: platformOf(r.platform).color },
          })),
        },
      ],
    },
    true,
  )
  shareChart.resize()
}

onMounted(load)
</script>

<template>
  <div class="page">
    <div class="cards">
      <div class="stat hr-card">
        <div class="stat-key">作品总量</div>
        <div class="stat-val num">{{ formatNumber(stats.contentTotal) }}</div>
        <div class="stat-sub">今日入库 {{ stats.contentToday ?? 0 }} 条</div>
      </div>
      <div class="stat hr-card">
        <div class="stat-key">近 7 天新增</div>
        <div class="stat-val num">{{ formatNumber(stats.weekNew) }}</div>
        <div class="stat-sub">来源：榜单 + 搜索候选池</div>
      </div>
      <div class="stat hr-card">
        <div class="stat-key">当前榜单批次</div>
        <div class="stat-val num">#{{ health.currentBatchId ?? '—' }}</div>
        <div class="stat-sub">{{ health.batchFinishedAt || '尚未生成' }}</div>
      </div>
      <div class="stat hr-card">
        <div class="stat-key">采集状态</div>
        <div class="stat-val" :class="health.crawler === 'UP' ? 'ok' : 'warn'">
          {{ health.crawler === 'UP' ? '正常' : health.crawler === 'STALE' ? '停滞' : '未知' }}
        </div>
        <div class="stat-sub">
          最近采集 {{ health.minutesSinceCrawl != null ? health.minutesSinceCrawl + ' 分钟前' : '—' }}
        </div>
      </div>
    </div>

    <div class="grid">
      <div class="panel hr-card">
        <div class="panel-head">
          <span class="panel-title">近 7 天入库趋势</span>
          <span class="panel-sub">按平台分线</span>
        </div>
        <div ref="trendEl" class="chart" />
      </div>
      <div class="panel hr-card">
        <div class="panel-head">
          <span class="panel-title">近 30 天平台占比</span>
          <span class="panel-sub">按发布量</span>
        </div>
        <div ref="shareEl" class="chart" />
      </div>
    </div>

    <div class="tops">
      <div v-for="p in platforms" :key="p" class="top hr-card">
        <div class="panel-head">
          <span class="panel-title">
            <span class="dot" :style="{ background: platformOf(p).color }" />
            {{ platformOf(p).name }} · 近7天点赞 TOP5
          </span>
        </div>
        <div v-if="!(tops[p] || []).length" class="empty">
          暂无数据<br />
          <span class="dim">该平台采集尚未接入或候选池为空</span>
        </div>
        <div
          v-for="item in tops[p] || []"
          :key="item.contentId"
          class="top-item"
        >
          <span class="no">{{ item.rankNo }}</span>
          <img v-if="item.coverUrl" :src="item.coverUrl" class="mini" referrerpolicy="no-referrer" />
          <div class="top-main">
            <div class="top-title">{{ item.title }}</div>
            <div class="top-meta">
              {{ item.creatorName }} · {{ timeAgo(item.publishTime) }} ·
              {{ formatNumber(item.likeCount) }} 赞
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.page {
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.cards {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 14px;
}
.stat {
  padding: 16px 18px;
}
.stat-key {
  font-size: 12px;
  color: var(--hr-text-dim);
}
.stat-val {
  font-size: 26px;
  font-weight: 700;
  margin: 6px 0 4px;
  letter-spacing: -0.5px;
}
.stat-val.ok {
  color: #2ea043;
}
.stat-val.warn {
  color: #f0a020;
}
.stat-sub {
  font-size: 11px;
  color: var(--hr-text-dim);
}
.grid {
  display: grid;
  grid-template-columns: 1.6fr 1fr;
  gap: 14px;
}
.panel {
  padding: 14px 16px 8px;
}
.panel-head {
  display: flex;
  align-items: baseline;
  gap: 8px;
  margin-bottom: 6px;
}
.panel-title {
  font-size: 13.5px;
  font-weight: 600;
  display: flex;
  align-items: center;
  gap: 6px;
}
.panel-sub {
  font-size: 11px;
  color: var(--hr-text-dim);
}
.chart {
  height: 230px;
  width: 100%;
}
.tops {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 14px;
}
.top {
  padding: 14px 16px 10px;
}
.top-item {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 8px 0;
  border-top: 1px solid var(--hr-border);
}
.no {
  width: 18px;
  font-size: 12px;
  font-weight: 600;
  color: #8b949e;
  text-align: center;
  flex: 0 0 18px;
}
.mini {
  width: 56px;
  height: 33px;
  border-radius: 5px;
  object-fit: cover;
  flex: 0 0 56px;
  background: #1c2129;
}
.top-main {
  min-width: 0;
}
.top-title {
  font-size: 12.5px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.top-meta {
  font-size: 11px;
  color: var(--hr-text-dim);
  margin-top: 3px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  display: inline-block;
}
.empty {
  padding: 26px 0;
  text-align: center;
  font-size: 12px;
  color: var(--hr-text-dim);
  border-top: 1px solid var(--hr-border);
}
.dim {
  font-size: 11px;
  opacity: 0.7;
}
</style>
