<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { api, type BoardsData, type RankItem } from '@/api'
import { formatDuration, formatNumber, platformOf, timeAgo } from '@/utils/format'
import ContentDrawer from '@/components/ContentDrawer.vue'

const loading = ref(false)
const boards = ref<BoardsData | null>(null)
const rows = ref<RankItem[]>([])
const total = ref(0)
const page = ref(1)
const size = ref(20)

const windowCode = ref('D7')
const metricCode = ref('LIKE')
const platform = ref('bilibili')

const coverage = ref<{ platform: string; cnt: number; maxRank: number }[]>([])
const drawerVisible = ref(false)
const activeContentId = ref<number>()

const isCrossPlatform = computed(() => platform.value === 'ALL')
/** 跨平台不能用原始指标混排，后端会强制用综合热度 */
const effectiveMetric = computed(() => (isCrossPlatform.value ? 'HEAT' : metricCode.value))

const metricLabel = computed(
  () => boards.value?.metrics.find((m) => m.code === effectiveMetric.value)?.name || '',
)

const platformCounts = computed(() => {
  const map: Record<string, number> = {}
  coverage.value.forEach((c) => (map[c.platform] = c.cnt))
  return map
})

async function loadBoards() {
  boards.value = await api.boards()
}

async function loadList() {
  loading.value = true
  try {
    const res = await api.rankList({
      window: windowCode.value,
      metric: effectiveMetric.value,
      platform: platform.value,
      page: page.value,
      size: size.value,
    })
    rows.value = res.records
    total.value = res.total
  } finally {
    loading.value = false
  }
}

async function loadCoverage() {
  try {
    coverage.value = await api.coverage(windowCode.value)
  } catch {
    coverage.value = []
  }
}

function openDetail(row: RankItem) {
  activeContentId.value = row.contentId
  drawerVisible.value = true
}

function exportCsv() {
  const qs = new URLSearchParams({
    window: windowCode.value,
    metric: effectiveMetric.value,
    platform: platform.value,
  })
  window.open(`/api/v1/rank/export?${qs.toString()}`, '_blank')
  ElMessage.success('已开始下载 CSV（可用 Excel 直接打开）')
}

watch([windowCode, platform], () => {
  page.value = 1
  loadList()
  loadCoverage()
})

watch(metricCode, () => {
  page.value = 1
  loadList()
})

onMounted(async () => {
  await loadBoards()
  await Promise.all([loadList(), loadCoverage()])
})
</script>

<template>
  <div class="page">
    <div class="filters hr-card">
      <div class="filter-row">
        <span class="label">时间窗口</span>
        <el-radio-group v-model="windowCode" size="default">
          <el-radio-button v-for="w in boards?.windows || []" :key="w.code" :value="w.code">
            {{ w.name }}
          </el-radio-button>
        </el-radio-group>
      </div>

      <div class="filter-row">
        <span class="label">排序维度</span>
        <el-radio-group v-model="metricCode" :disabled="isCrossPlatform">
          <el-radio-button v-for="m in boards?.metrics || []" :key="m.code" :value="m.code">
            {{ m.name }}
          </el-radio-button>
        </el-radio-group>

        <span class="label" style="margin-left: 18px">平台</span>
        <el-radio-group v-model="platform">
          <el-radio-button value="bilibili">B站</el-radio-button>
          <el-radio-button value="douyin" :disabled="!platformCounts['douyin']">
            抖音
          </el-radio-button>
          <el-radio-button value="xiaohongshu" :disabled="!platformCounts['xiaohongshu']">
            小红书
          </el-radio-button>
          <el-radio-button value="ALL">跨平台</el-radio-button>
        </el-radio-group>

        <div class="spacer" />
        <el-button :icon="'Download'" @click="exportCsv">导出 CSV</el-button>
      </div>

      <div class="hint">
        <el-icon><InfoFilled /></el-icon>
        <span>
          榜单口径为「候选池内 TOP100」，非平台全量数据。当前窗口入榜：
          <b v-for="(c, i) in coverage" :key="c.platform">
            {{ platformOf(c.platform).name }} {{ c.cnt }}<span v-if="i < coverage.length - 1"> · </span>
          </b>
          <span v-if="!coverage.length">暂无数据</span>
        </span>
        <span v-if="isCrossPlatform" class="force-tip">
          跨平台榜按对数化综合热度排序（不同平台播放量量纲不可直接比较）
        </span>
      </div>
    </div>

    <div class="table-card hr-card">
      <el-table
        v-loading="loading"
        :data="rows"
        row-key="contentId"
        size="default"
        :row-style="{ cursor: 'pointer' }"
        empty-text="该窗口暂无数据 —— 可先到「采集监控」手动执行一次采集"
        @row-click="openDetail"
      >
        <el-table-column label="排名" width="76" align="center">
          <template #default="{ row }">
            <span class="rank" :class="`r${row.rankNo <= 3 ? row.rankNo : 0}`">
              {{ row.rankNo }}
            </span>
            <div class="delta" :class="row.rankDelta > 0 ? 'up' : row.rankDelta < 0 ? 'down' : ''">
              <template v-if="row.rankDelta > 0">▲{{ row.rankDelta }}</template>
              <template v-else-if="row.rankDelta < 0">▼{{ -row.rankDelta }}</template>
              <template v-else-if="row.rankDelta === 0">—</template>
            </div>
          </template>
        </el-table-column>

        <el-table-column label="作品" min-width="330">
          <template #default="{ row }">
            <div class="work">
              <img
                v-if="row.coverUrl"
                :src="row.coverUrl"
                class="thumb"
                referrerpolicy="no-referrer"
                loading="lazy"
              />
              <div v-else class="thumb thumb-empty" />
              <div class="work-main">
                <div class="work-title" :title="row.title">{{ row.title }}</div>
                <div class="work-meta">
                  <span class="plat-dot" :style="{ background: platformOf(row.platform).color }" />
                  <span>{{ row.creatorName || '未知' }}</span>
                  <span class="sep">·</span>
                  <span>{{ row.categoryName || '—' }}</span>
                  <span class="sep">·</span>
                  <span>{{ timeAgo(row.publishTime) }}</span>
                  <span class="sep">·</span>
                  <span>{{ formatDuration(row.durationSec) }}</span>
                </div>
              </div>
            </div>
          </template>
        </el-table-column>

        <el-table-column label="播放/浏览" width="112" align="right">
          <template #default="{ row }">
            <span class="num" :class="{ active: effectiveMetric === 'VIEW' }">
              {{ formatNumber(row.viewCount) }}
            </span>
          </template>
        </el-table-column>

        <el-table-column label="点赞" width="102" align="right">
          <template #default="{ row }">
            <span class="num" :class="{ active: effectiveMetric === 'LIKE' }">
              {{ formatNumber(row.likeCount) }}
            </span>
          </template>
        </el-table-column>

        <el-table-column label="评论" width="96" align="right">
          <template #default="{ row }">
            <span class="num" :class="{ active: effectiveMetric === 'COMMENT' }">
              {{ formatNumber(row.commentCount) }}
            </span>
          </template>
        </el-table-column>

        <el-table-column label="热度" width="86" align="right">
          <template #default="{ row }">
            <span class="num heat" :class="{ active: effectiveMetric === 'HEAT' }">
              {{ row.heatScore ?? '—' }}
            </span>
          </template>
        </el-table-column>

        <el-table-column label="操作" width="84" align="center">
          <template #default="{ row }">
            <el-button
              text
              size="small"
              @click.stop="window.open(row.contentUrl, '_blank')"
            >
              原链接
            </el-button>
          </template>
        </el-table-column>
      </el-table>

      <div class="pager">
        <span class="pager-tip">共 {{ total }} 条 · 按{{ metricLabel }}排序</span>
        <el-pagination
          v-model:current-page="page"
          :page-size="size"
          :total="total"
          layout="prev, pager, next"
          background
          @current-change="loadList"
        />
      </div>
    </div>

    <ContentDrawer v-model="drawerVisible" :content-id="activeContentId" />
  </div>
</template>

<style scoped>
.page {
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.filters {
  padding: 16px 18px 12px;
}
.filter-row {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 12px;
  flex-wrap: wrap;
}
.label {
  font-size: 12.5px;
  color: var(--hr-text-dim);
  flex: 0 0 60px;
}
.spacer {
  flex: 1;
}
.hint {
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: 11.5px;
  color: var(--hr-text-dim);
  border-top: 1px dashed var(--hr-border);
  padding-top: 10px;
  flex-wrap: wrap;
}
.hint b {
  color: var(--hr-text);
  font-weight: 500;
}
.force-tip {
  margin-left: auto;
  color: #f0a020;
}

.table-card {
  padding: 6px 14px 12px;
}
.rank {
  display: inline-grid;
  place-items: center;
  width: 24px;
  height: 24px;
  border-radius: 7px;
  font-size: 12.5px;
  font-weight: 600;
  color: #8b949e;
  background: #1f2630;
}
.rank.r1 {
  background: linear-gradient(135deg, #ffd75e, #f7a500);
  color: #3a2600;
}
.rank.r2 {
  background: linear-gradient(135deg, #dfe6ee, #a8b3c1);
  color: #2a2f36;
}
.rank.r3 {
  background: linear-gradient(135deg, #f0a06a, #c4703c);
  color: #2f1a08;
}
.delta {
  font-size: 9.5px;
  line-height: 1.4;
  color: #5c6673;
  height: 12px;
}
.delta.up {
  color: var(--hr-up);
}
.delta.down {
  color: var(--hr-down);
}

.work {
  display: flex;
  gap: 11px;
  align-items: center;
  padding: 4px 0;
}
.thumb {
  width: 76px;
  height: 45px;
  border-radius: 6px;
  object-fit: cover;
  flex: 0 0 76px;
  background: #1c2129;
}
.thumb-empty {
  display: block;
}
.work-main {
  min-width: 0;
}
.work-title {
  font-size: 13px;
  line-height: 1.45;
  color: var(--hr-text);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  margin-bottom: 5px;
}
.work-meta {
  display: flex;
  align-items: center;
  gap: 5px;
  font-size: 11.5px;
  color: var(--hr-text-dim);
  flex-wrap: wrap;
}
.plat-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  display: inline-block;
}
.sep {
  opacity: 0.45;
}
.num {
  color: var(--hr-text-dim);
}
.num.active {
  color: #ff7a7c;
  font-weight: 600;
}
.num.heat.active {
  color: #ffb020;
}

.pager {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding-top: 12px;
}
.pager-tip {
  font-size: 11.5px;
  color: var(--hr-text-dim);
}
</style>
