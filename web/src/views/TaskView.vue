<script setup lang="ts">
import { nextTick, onMounted, ref } from 'vue'
import * as echarts from 'echarts'
import { ElMessage } from 'element-plus'
import { api, type CrawlLog, type TaskItem } from '@/api'
import { platformOf } from '@/utils/format'

const overview = ref<any>({ today: {}, byPlatform: [], hourly: [] })
const tasks = ref<TaskItem[]>([])
const logs = ref<CrawlLog[]>([])
const logTotal = ref(0)
const page = ref(1)
const size = ref(15)
const statusFilter = ref('')
const hourlyEl = ref<HTMLDivElement>()
let chart: echarts.ECharts | null = null

const statusType: Record<string, string> = {
  SUCCESS: 'success',
  FAILED: 'danger',
  PARTIAL: 'warning',
  RUNNING: 'info',
}

async function loadOverview() {
  overview.value = await api.taskOverview()
  await nextTick()
  renderHourly()
}

async function loadTasks() {
  tasks.value = await api.tasks()
}

async function loadLogs() {
  const res = await api.taskLogs({
    status: statusFilter.value || undefined,
    page: page.value,
    size: size.value,
  })
  logs.value = res.records
  logTotal.value = res.total
}

function renderHourly() {
  if (!hourlyEl.value) return
  const rows = overview.value.hourly || []
  chart ??= echarts.init(hourlyEl.value, 'dark')
  chart.setOption(
    {
      backgroundColor: 'transparent',
      grid: { left: 44, right: 16, top: 20, bottom: 40 },
      tooltip: { trigger: 'axis' },
      xAxis: {
        type: 'category',
        data: rows.map((r: any) => r.hour),
        axisLine: { lineStyle: { color: '#262d38' } },
        axisLabel: { color: '#8b949e', fontSize: 9, rotate: 40 },
      },
      yAxis: {
        type: 'value',
        splitLine: { lineStyle: { color: '#1e242e' } },
        axisLabel: { color: '#8b949e', fontSize: 10 },
      },
      series: [
        {
          type: 'bar',
          data: rows.map((r: any) => r.http),
          barMaxWidth: 18,
          itemStyle: { color: '#ff4d4f', borderRadius: [3, 3, 0, 0] },
        },
      ],
    },
    true,
  )
  chart.resize()
}

async function toggle(task: TaskItem) {
  try {
    await api.setTaskEnabled(task.id, task.enabled)
    ElMessage.success(task.enabled ? '已启用' : '已停用')
  } catch {
    task.enabled = !task.enabled
  }
}

async function trigger(task: TaskItem) {
  const msg = await api.triggerTask(task.id)
  ElMessage.success(msg || '已排队')
}

async function refresh() {
  await Promise.all([loadOverview(), loadTasks(), loadLogs()])
}

onMounted(refresh)
</script>

<template>
  <div class="page">
    <div class="cards">
      <div class="stat hr-card">
        <div class="k">今日运行</div>
        <div class="v num">{{ overview.today?.runs ?? 0 }}</div>
        <div class="s">成功 {{ overview.today?.success ?? 0 }} / 失败 {{ overview.today?.failed ?? 0 }}</div>
      </div>
      <div class="stat hr-card">
        <div class="k">今日抓取</div>
        <div class="v num">{{ overview.today?.items ?? 0 }}</div>
        <div class="s">新增 {{ overview.today?.itemsNew ?? 0 }}</div>
      </div>
      <div class="stat hr-card">
        <div class="k">HTTP 请求</div>
        <div class="v num">{{ overview.today?.http ?? 0 }}</div>
        <div class="s">近 24h 分布见下方</div>
      </div>
      <div class="stat hr-card">
        <div class="k">最近采集</div>
        <div class="v small">{{ overview.lastRunAt || '—' }}</div>
        <div class="s">运行中 {{ overview.running ?? 0 }} 个任务</div>
      </div>
    </div>

    <div class="section">
      <div class="section-head">
        <span class="section-title">采集任务</span>
        <el-button size="small" :icon="'Refresh'" @click="refresh">刷新</el-button>
      </div>
      <div class="task-grid">
        <div v-for="t in tasks" :key="t.id" class="task hr-card" :class="{ disabled: !t.enabled }">
          <div class="task-top">
            <span class="dot" :style="{ background: platformOf(t.platform).color }" />
            <span class="task-name">{{ t.name }}</span>
            <el-tag v-if="t.lastStatus" size="small" :type="statusType[t.lastStatus] as any" effect="dark">
              {{ t.lastStatus }}
            </el-tag>
            <el-tag v-else size="small" type="info" effect="plain">未运行</el-tag>
          </div>
          <div class="task-code">{{ t.taskCode }} · {{ t.taskType }}</div>
          <div class="task-rows">
            <div><span class="k2">Cron</span><span class="v2">{{ t.cronExpr }}</span></div>
            <div><span class="k2">近24h</span><span class="v2">{{ t.runs24h }} 次 / {{ t.items24h }} 条</span></div>
            <div><span class="k2">上次</span><span class="v2">{{ t.lastRunAt || '—' }}</span></div>
            <div><span class="k2">限速</span><span class="v2">{{ t.qpsLimit }} QPS</span></div>
          </div>
          <div class="task-actions">
            <el-switch v-model="t.enabled" size="small" @change="toggle(t)" />
            <el-button size="small" text :icon="'VideoPlay'" @click="trigger(t)">立即执行</el-button>
          </div>
        </div>
      </div>
    </div>

    <div class="panel hr-card">
      <div class="section-head">
        <span class="section-title">近 24 小时请求量</span>
      </div>
      <div ref="hourlyEl" class="chart" />
    </div>

    <div class="panel hr-card">
      <div class="section-head">
        <span class="section-title">采集日志</span>
        <el-select v-model="statusFilter" size="small" placeholder="全部状态" clearable style="width: 140px"
          @change="page = 1; loadLogs()">
          <el-option label="成功" value="SUCCESS" />
          <el-option label="部分成功" value="PARTIAL" />
          <el-option label="失败" value="FAILED" />
        </el-select>
      </div>
      <el-table :data="logs" size="small" empty-text="暂无采集记录">
        <el-table-column prop="startedAt" label="开始时间" width="160" />
        <el-table-column prop="taskCode" label="任务" width="140" />
        <el-table-column label="平台" width="86">
          <template #default="{ row }">{{ platformOf(row.platform).name }}</template>
        </el-table-column>
        <el-table-column label="状态" width="96">
          <template #default="{ row }">
            <el-tag size="small" :type="statusType[row.status] as any" effect="dark">
              {{ row.status }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="durationMs" label="耗时(ms)" width="96" align="right" />
        <el-table-column prop="httpCount" label="请求" width="76" align="right" />
        <el-table-column prop="itemsFetched" label="抓取" width="76" align="right" />
        <el-table-column prop="itemsNew" label="新增" width="76" align="right" />
        <el-table-column prop="itemsUpdated" label="更新" width="76" align="right" />
        <el-table-column label="错误" min-width="180">
          <template #default="{ row }">
            <span v-if="row.errorCode" class="err">{{ row.errorCode }}：{{ row.errorMsg }}</span>
            <span v-else class="dim">—</span>
          </template>
        </el-table-column>
      </el-table>
      <div class="pager">
        <span class="dim">共 {{ logTotal }} 条</span>
        <el-pagination v-model:current-page="page" :page-size="size" :total="logTotal"
          layout="prev, pager, next" background small @current-change="loadLogs" />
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
  padding: 15px 18px;
}
.stat .k {
  font-size: 12px;
  color: var(--hr-text-dim);
}
.stat .v {
  font-size: 24px;
  font-weight: 700;
  margin: 6px 0 4px;
}
.stat .v.small {
  font-size: 14px;
  font-weight: 500;
}
.stat .s {
  font-size: 11px;
  color: var(--hr-text-dim);
}
.section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
}
.section-title {
  font-size: 13.5px;
  font-weight: 600;
}
.task-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(290px, 1fr));
  gap: 12px;
}
.task {
  padding: 13px 15px;
}
.task.disabled {
  opacity: 0.55;
}
.task-top {
  display: flex;
  align-items: center;
  gap: 7px;
  margin-bottom: 4px;
}
.task-name {
  font-size: 13px;
  font-weight: 600;
  flex: 1;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.task-code {
  font-size: 11px;
  color: var(--hr-text-dim);
  margin-bottom: 9px;
}
.task-rows {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 6px 10px;
  font-size: 11.5px;
}
.task-rows > div {
  display: flex;
  gap: 6px;
  min-width: 0;
}
.k2 {
  color: var(--hr-text-dim);
  flex: 0 0 40px;
}
.v2 {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.task-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 11px;
  padding-top: 9px;
  border-top: 1px dashed var(--hr-border);
}
.panel {
  padding: 14px 16px 10px;
}
.chart {
  height: 180px;
  width: 100%;
}
.dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  display: inline-block;
}
.err {
  color: #f0a020;
  font-size: 11.5px;
}
.dim {
  color: var(--hr-text-dim);
  font-size: 11.5px;
}
.pager {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding-top: 10px;
}
</style>
