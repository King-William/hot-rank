<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api } from '@/api'
import { platformOf } from '@/utils/format'

const accounts = ref<any[]>([])
const batches = ref<any[]>([])
const stats = ref<any>({})
const health = ref<any>({})
const busy = ref(false)

async function load() {
  const [a, b, s, h] = await Promise.all([
    api.accounts().catch(() => []),
    api.batches(10).catch(() => []),
    api.stats().catch(() => ({})),
    api.health().catch(() => ({})),
  ])
  accounts.value = a as any[]
  batches.value = b as any[]
  stats.value = s
  health.value = h
}

async function recalc() {
  await ElMessageBox.confirm('将重算全部窗口与维度的榜单，是否继续？', '重算榜单', { type: 'warning' })
  busy.value = true
  try {
    const r = await api.recalc()
    ElMessage.success(`完成，批次 #${r.batchId}`)
    await load()
  } finally {
    busy.value = false
  }
}

const statusMap: Record<string, { text: string; type: string }> = {
  VALID: { text: '有效', type: 'success' },
  EXPIRED: { text: '已失效', type: 'danger' },
  BANNED: { text: '已封禁', type: 'danger' },
  UNKNOWN: { text: '未知', type: 'info' },
  NA: { text: '无需登录', type: 'info' },
}

onMounted(load)
</script>

<template>
  <div class="page">
    <div class="grid">
      <div class="panel hr-card">
        <div class="head">
          <span class="title">平台账号登录态</span>
        </div>
        <el-table :data="accounts" size="small">
          <el-table-column label="平台" width="100">
            <template #default="{ row }">
              <span class="dot" :style="{ background: platformOf(row.platform).color }" />
              {{ platformOf(row.platform).name }}
            </template>
          </el-table-column>
          <el-table-column prop="accountName" label="账号" min-width="140" />
          <el-table-column label="状态" width="100">
            <template #default="{ row }">
              <el-tag size="small" :type="(statusMap[row.status]?.type || 'info') as any" effect="dark">
                {{ statusMap[row.status]?.text || row.status }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="remark" label="说明" min-width="160">
            <template #default="{ row }">
              <span class="dim">{{ row.remark || '—' }}</span>
            </template>
          </el-table-column>
        </el-table>
        <div class="note">
          抖音 / 小红书需要真实浏览器登录态（Cookie）。失效后采集自动暂停并告警，
          重新扫码登录后由采集端通过 CDP 重新读取 Cookie 即可恢复。
        </div>
      </div>

      <div class="panel hr-card">
        <div class="head">
          <span class="title">数据规模</span>
          <el-button size="small" :icon="'Refresh'" @click="load">刷新</el-button>
        </div>
        <div class="kv">
          <div><span>作品总量</span><b>{{ stats.contentTotal ?? '—' }}</b></div>
          <div><span>今日入库</span><b>{{ stats.contentToday ?? '—' }}</b></div>
          <div><span>每日快照</span><b>{{ stats.snapshotTotal ?? '—' }}</b></div>
          <div><span>榜单结果行数</span><b>{{ stats.rankResultTotal ?? '—' }}</b></div>
          <div><span>采集日志</span><b>{{ stats.crawlLogTotal ?? '—' }}</b></div>
          <div><span>库体积 (MB)</span><b>{{ stats.dbSizeMb ?? '—' }}</b></div>
          <div><span>启用关键词</span><b>{{ stats.keywordTotal ?? '—' }}</b></div>
          <div><span>监控达人</span><b>{{ stats.watchTotal ?? '—' }}</b></div>
        </div>
      </div>
    </div>

    <div class="panel hr-card">
      <div class="head">
        <span class="title">榜单批次</span>
        <div class="spacer" />
        <el-button size="small" type="primary" :loading="busy" @click="recalc">手动重算</el-button>
      </div>
      <el-table :data="batches" size="small" empty-text="尚无批次">
        <el-table-column prop="id" label="批次" width="80">
          <template #default="{ row }">#{{ row.id }}</template>
        </el-table-column>
        <el-table-column prop="bizDate" label="业务日期" width="120" />
        <el-table-column prop="triggerType" label="触发方式" width="120" />
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="row.status === 'SUCCESS' ? 'success' : row.status === 'RUNNING' ? 'info' : 'danger'"
              effect="dark">{{ row.status }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="rowCount" label="结果行数" width="110" align="right" />
        <el-table-column prop="durationMs" label="耗时(ms)" width="110" align="right" />
        <el-table-column prop="startedAt" label="开始时间" width="170" />
        <el-table-column prop="remark" label="备注" min-width="160">
          <template #default="{ row }"><span class="dim">{{ row.remark || '—' }}</span></template>
        </el-table-column>
      </el-table>
    </div>

    <div class="panel hr-card">
      <div class="head"><span class="title">运行环境</span></div>
      <div class="kv">
        <div><span>数据库</span><b>{{ health.db === 'up' ? '正常' : '异常' }}</b></div>
        <div><span>采集端</span><b>{{ health.crawler }}</b></div>
        <div><span>最近采集</span><b>{{ health.lastCrawlAt || '—' }}</b></div>
        <div><span>当前批次</span><b>#{{ health.currentBatchId ?? '—' }}</b></div>
        <div><span>重算中</span><b>{{ health.recalcRunning ? '是' : '否' }}</b></div>
        <div><span>批次耗时</span><b>{{ health.batchRowCount ?? '—' }} 行</b></div>
      </div>
      <div class="note">
        数据库：MySQL 8 (127.0.0.1:3307/hot_rank) · 采集端：Python + APScheduler · 后台：Spring Boot 3.3.5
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
.grid {
  display: grid;
  grid-template-columns: 1.3fr 1fr;
  gap: 14px;
}
.panel {
  padding: 14px 18px 14px;
}
.head {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 10px;
}
.title {
  font-size: 13.5px;
  font-weight: 600;
}
.spacer {
  flex: 1;
}
.kv {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px 22px;
}
.kv > div {
  display: flex;
  justify-content: space-between;
  font-size: 12.5px;
  padding: 7px 0;
  border-bottom: 1px dashed var(--hr-border);
}
.kv span {
  color: var(--hr-text-dim);
}
.kv b {
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}
.note {
  margin-top: 12px;
  font-size: 11.5px;
  line-height: 1.7;
  color: var(--hr-text-dim);
}
.dim {
  color: var(--hr-text-dim);
}
.dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  display: inline-block;
  margin-right: 5px;
}
</style>
