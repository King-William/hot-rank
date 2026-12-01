<script setup lang="ts">
import { nextTick, ref, watch } from 'vue'
import * as echarts from 'echarts'
import { api } from '@/api'
import { formatNumber, platformOf, timeAgo } from '@/utils/format'

const props = defineProps<{ modelValue: boolean; contentId?: number }>()
const emit = defineEmits<{ (e: 'update:modelValue', v: boolean): void }>()

const loading = ref(false)
const detail = ref<any>(null)
const trend = ref<any[]>([])
const rankRows = ref<any[]>([])
const activeTab = ref('trend')
const chartEl = ref<HTMLDivElement>()
let chart: echarts.ECharts | null = null

function close() {
  emit('update:modelValue', false)
}

async function load(id: number) {
  loading.value = true
  try {
    const [d, t, r] = await Promise.all([
      api.content(id),
      api.contentTrend(id, 30),
      api.contentRanks(id),
    ])
    detail.value = d
    trend.value = t
    rankRows.value = r
    activeTab.value = t.length > 1 ? 'trend' : 'ranks'
    await nextTick()
    renderChart()
  } finally {
    loading.value = false
  }
}

function renderChart() {
  if (!chartEl.value) return
  if (trend.value.length < 2) {
    chart?.dispose()
    chart = null
    return
  }
  if (!chart) chart = echarts.init(chartEl.value, 'dark')
  const dates = trend.value.map((x) => x.date)
  chart.setOption(
    {
      backgroundColor: 'transparent',
      grid: { left: 46, right: 46, top: 28, bottom: 28 },
      tooltip: { trigger: 'axis' },
      legend: { top: 0, textStyle: { color: '#8b949e', fontSize: 11 } },
      xAxis: {
        type: 'category',
        data: dates,
        axisLine: { lineStyle: { color: '#262d38' } },
        axisLabel: { color: '#8b949e', fontSize: 10 },
      },
      yAxis: [
        {
          type: 'value',
          name: '播放',
          nameTextStyle: { color: '#8b949e', fontSize: 10 },
          splitLine: { lineStyle: { color: '#1e242e' } },
          axisLabel: { color: '#8b949e', fontSize: 10, formatter: (v: number) => formatNumber(v) },
        },
        {
          type: 'value',
          name: '互动',
          nameTextStyle: { color: '#8b949e', fontSize: 10 },
          splitLine: { show: false },
          axisLabel: { color: '#8b949e', fontSize: 10, formatter: (v: number) => formatNumber(v) },
        },
      ],
      series: [
        {
          name: '播放量',
          type: 'line',
          smooth: true,
          symbol: 'none',
          data: trend.value.map((x) => x.viewCount),
          lineStyle: { width: 2, color: '#FB7299' },
          areaStyle: { color: 'rgba(251,114,153,0.12)' },
        },
        {
          name: '点赞',
          type: 'line',
          smooth: true,
          symbol: 'none',
          yAxisIndex: 1,
          data: trend.value.map((x) => x.likeCount),
          lineStyle: { width: 2, color: '#ffb020' },
        },
        {
          name: '评论',
          type: 'line',
          smooth: true,
          symbol: 'none',
          yAxisIndex: 1,
          data: trend.value.map((x) => x.commentCount),
          lineStyle: { width: 2, color: '#2ea043' },
        },
      ],
    },
    true,
  )
  chart.resize()
}

watch(
  () => props.modelValue,
  (v) => {
    if (v && props.contentId) load(props.contentId)
  },
)
</script>

<template>
  <el-drawer
    :model-value="modelValue"
    size="720px"
    :with-header="false"
    @update:model-value="emit('update:modelValue', $event)"
    @closed="chart?.dispose(); chart = null"
  >
    <div v-loading="loading" class="wrap">
      <template v-if="detail">
        <div class="head">
          <img v-if="detail.coverUrl" :src="detail.coverUrl" class="cover" referrerpolicy="no-referrer" />
          <div class="head-main">
            <div class="badges">
              <span
                class="plat"
                :style="{
                  color: platformOf(detail.platform).color,
                  background: platformOf(detail.platform).bg,
                }"
              >
                {{ platformOf(detail.platform).name }}
              </span>
              <span v-if="detail.categoryName" class="tag">{{ detail.categoryName }}</span>
              <span v-if="detail.suspectFlag" class="tag warn">疑似刷量</span>
            </div>
            <h3 class="title">{{ detail.title }}</h3>
            <div class="meta">
              <span>{{ detail.creatorName || '未知作者' }}</span>
              <span class="sep">·</span>
              <span>{{ timeAgo(detail.publishTime) }}</span>
              <span class="sep">·</span>
              <span>{{ detail.publishTime }}</span>
            </div>
            <a v-if="detail.contentUrl" :href="detail.contentUrl" target="_blank" class="link">
              打开原作品 ↗
            </a>
          </div>
          <el-button class="close-btn" text :icon="'Close'" @click="close" />
        </div>

        <div class="metrics">
          <div class="metric">
            <div class="m-val num">{{ formatNumber(detail.viewCount) }}</div>
            <div class="m-key">播放/浏览</div>
          </div>
          <div class="metric">
            <div class="m-val num">{{ formatNumber(detail.likeCount) }}</div>
            <div class="m-key">点赞</div>
          </div>
          <div class="metric">
            <div class="m-val num">{{ formatNumber(detail.commentCount) }}</div>
            <div class="m-key">评论</div>
          </div>
          <div class="metric">
            <div class="m-val num">{{ formatNumber(detail.collectCount) }}</div>
            <div class="m-key">收藏</div>
          </div>
          <div class="metric">
            <div class="m-val num">{{ formatNumber(detail.shareCount) }}</div>
            <div class="m-key">分享</div>
          </div>
          <div class="metric">
            <div class="m-val num">{{ detail.heatScore ?? '—' }}</div>
            <div class="m-key">综合热度</div>
          </div>
        </div>

        <el-tabs v-model="activeTab">
          <el-tab-pane label="指标趋势" name="trend">
            <div v-if="trend.length > 1" ref="chartEl" class="chart" />
            <el-empty
              v-else
              description="快照数据不足 —— 每日快照积累 2 天后即可查看趋势曲线"
              :image-size="80"
            />
          </el-tab-pane>

          <el-tab-pane label="上榜记录" name="ranks">
            <el-table :data="rankRows" size="small" empty-text="该作品暂未进入任何榜单">
              <el-table-column label="窗口" width="90">
                <template #default="{ row }">{{ row.windowCode }}</template>
              </el-table-column>
              <el-table-column label="维度" width="100">
                <template #default="{ row }">{{ row.metricCode }}</template>
              </el-table-column>
              <el-table-column prop="bestRank" label="最高名次" width="90" />
              <el-table-column prop="latestRank" label="最新名次" width="90" />
              <el-table-column prop="appearBatches" label="上榜批次数" width="100" />
              <el-table-column prop="firstSeenDate" label="首次上榜" />
            </el-table>
          </el-tab-pane>

          <el-tab-pane label="采集信息" name="raw">
            <el-descriptions :column="2" size="small" border>
              <el-descriptions-item label="作品 ID">{{ detail.platformContentId }}</el-descriptions-item>
              <el-descriptions-item label="来源池">{{ detail.sourcePool }}</el-descriptions-item>
              <el-descriptions-item label="时长">
                {{ detail.durationSec ? detail.durationSec + ' 秒' : '—' }}
              </el-descriptions-item>
              <el-descriptions-item label="弹幕/投币">
                {{ detail.danmakuCount ?? '—' }} / {{ detail.coinCount ?? '—' }}
              </el-descriptions-item>
              <el-descriptions-item label="首次采集">{{ detail.firstSeenAt }}</el-descriptions-item>
              <el-descriptions-item label="指标更新">{{ detail.statUpdatedAt }}</el-descriptions-item>
            </el-descriptions>
          </el-tab-pane>
        </el-tabs>
      </template>
    </div>
  </el-drawer>
</template>

<style scoped>
.wrap {
  padding: 4px 6px 20px;
  min-height: 200px;
}
.head {
  display: flex;
  gap: 14px;
  position: relative;
}
.cover {
  width: 150px;
  height: 88px;
  object-fit: cover;
  border-radius: 8px;
  flex: 0 0 150px;
  background: #1c2129;
}
.head-main {
  min-width: 0;
  flex: 1;
}
.badges {
  display: flex;
  gap: 6px;
  margin-bottom: 7px;
}
.plat,
.tag {
  font-size: 11px;
  padding: 2px 7px;
  border-radius: 4px;
  background: #1f2630;
  color: #8b949e;
}
.tag.warn {
  background: rgba(240, 160, 32, 0.16);
  color: #f0a020;
}
.title {
  font-size: 15px;
  line-height: 1.45;
  margin: 0 0 8px;
  font-weight: 600;
  padding-right: 30px;
}
.meta {
  font-size: 12px;
  color: var(--hr-text-dim);
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
}
.sep {
  opacity: 0.5;
}
.link {
  display: inline-block;
  margin-top: 8px;
  font-size: 12px;
  color: #ff7a7c;
}
.close-btn {
  position: absolute;
  top: -6px;
  right: -6px;
}
.metrics {
  display: grid;
  grid-template-columns: repeat(6, 1fr);
  gap: 8px;
  margin: 18px 0 6px;
}
.metric {
  background: #1a2029;
  border: 1px solid var(--hr-border);
  border-radius: 8px;
  padding: 10px 6px;
  text-align: center;
}
.m-val {
  font-size: 16px;
  font-weight: 600;
}
.m-key {
  font-size: 11px;
  color: var(--hr-text-dim);
  margin-top: 3px;
}
.chart {
  height: 260px;
  width: 100%;
}
</style>
