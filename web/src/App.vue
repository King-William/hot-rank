<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api } from '@/api'

const route = useRoute()
const router = useRouter()

const health = ref<any>({})
const batchLabel = ref('—')
const recalculating = ref(false)

const menus = [
  { path: '/rank', title: '热榜榜单', icon: 'TrendCharts' },
  { path: '/dashboard', title: '总览看板', icon: 'DataBoard' },
  { path: '/task', title: '采集监控', icon: 'Monitor' },
  { path: '/pool', title: '候选池', icon: 'Files' },
  { path: '/settings', title: '系统设置', icon: 'Setting' },
]

const crawlerLight = computed(() => {
  const s = health.value?.crawler
  if (s === 'UP') return { cls: 'up', text: '采集正常' }
  if (s === 'STALE') return { cls: 'warn', text: '采集停滞' }
  return { cls: 'idle', text: '未运行' }
})

async function loadHealth() {
  try {
    health.value = await api.health()
    const b = health.value?.batchFinishedAt
    batchLabel.value = b ? String(b).slice(5, 16) : '尚未生成'
  } catch {
    /* 忽略：后端未就绪时页面仍可打开 */
  }
}

async function doRecalc() {
  try {
    await ElMessageBox.confirm(
      '将重新计算全部 9 个时间窗口 × 4 个维度的榜单，期间旧榜单仍可访问。是否继续？',
      '重算榜单',
      { confirmButtonText: '开始重算', cancelButtonText: '取消', type: 'warning' },
    )
  } catch {
    return
  }
  recalculating.value = true
  try {
    const r = await api.recalc()
    ElMessage.success(r.running ? '重算已在执行中' : `重算完成，批次 #${r.batchId}`)
    await loadHealth()
  } finally {
    recalculating.value = false
  }
}

onMounted(loadHealth)
</script>

<template>
  <div class="shell">
    <aside class="side">
      <div class="brand">
        <div class="logo">🔥</div>
        <div>
          <div class="brand-name">热榜雷达</div>
          <div class="brand-sub">Hot Rank Radar</div>
        </div>
      </div>

      <nav class="nav">
        <div
          v-for="m in menus"
          :key="m.path"
          class="nav-item"
          :class="{ active: route.path === m.path }"
          @click="router.push(m.path)"
        >
          <el-icon><component :is="m.icon" /></el-icon>
          <span>{{ m.title }}</span>
        </div>
      </nav>

      <div class="side-foot">
        <div class="foot-line">
          <span class="dot" :class="crawlerLight.cls" />
          {{ crawlerLight.text }}
        </div>
        <div class="foot-line dim">榜单批次 {{ batchLabel }}</div>
      </div>
    </aside>

    <main class="main">
      <header class="topbar">
        <div class="topbar-left">
          <span class="crumb">{{ menus.find((m) => m.path === route.path)?.title || '' }}</span>
          <el-tag v-if="health?.currentBatchId" size="small" effect="dark" type="info">
            批次 #{{ health.currentBatchId }} · {{ health.batchRowCount ?? 0 }} 行
          </el-tag>
        </div>
        <div class="topbar-right">
          <el-button
            type="primary"
            :loading="recalculating"
            :icon="'Refresh'"
            @click="doRecalc"
          >
            重算榜单
          </el-button>
        </div>
      </header>

      <div class="content">
        <router-view v-slot="{ Component }">
          <keep-alive :max="6">
            <component :is="Component" />
          </keep-alive>
        </router-view>
      </div>
    </main>
  </div>
</template>

<style scoped>
.shell {
  display: flex;
  height: 100vh;
  background: var(--hr-bg);
}

.side {
  width: 200px;
  flex: 0 0 200px;
  background: #11161d;
  border-right: 1px solid var(--hr-border);
  display: flex;
  flex-direction: column;
  padding: 18px 12px;
}

.brand {
  display: flex;
  gap: 10px;
  align-items: center;
  padding: 0 6px 22px;
}
.logo {
  width: 34px;
  height: 34px;
  border-radius: 9px;
  display: grid;
  place-items: center;
  background: linear-gradient(135deg, #ff4d4f, #ff8a3d);
  font-size: 18px;
}
.brand-name {
  font-size: 15px;
  font-weight: 600;
  letter-spacing: 0.5px;
}
.brand-sub {
  font-size: 10px;
  color: var(--hr-text-dim);
  letter-spacing: 0.8px;
}

.nav {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.nav-item {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 10px 12px;
  border-radius: 8px;
  cursor: pointer;
  color: var(--hr-text-dim);
  font-size: 13.5px;
  transition: all 0.15s;
}
.nav-item:hover {
  background: #1a212b;
  color: var(--hr-text);
}
.nav-item.active {
  background: linear-gradient(90deg, rgba(255, 77, 79, 0.18), rgba(255, 77, 79, 0.02));
  color: #ff7a7c;
  box-shadow: inset 2px 0 0 var(--hr-accent);
}

.side-foot {
  margin-top: auto;
  padding: 12px 8px 4px;
  border-top: 1px solid var(--hr-border);
  font-size: 11.5px;
}
.foot-line {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 3px 0;
}
.foot-line.dim {
  color: var(--hr-text-dim);
}
.dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #4b5563;
}
.dot.up {
  background: #2ea043;
  box-shadow: 0 0 0 3px rgba(46, 160, 67, 0.18);
}
.dot.warn {
  background: #f0a020;
  box-shadow: 0 0 0 3px rgba(240, 160, 32, 0.18);
}

.main {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.topbar {
  height: 56px;
  flex: 0 0 56px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 22px;
  border-bottom: 1px solid var(--hr-border);
  background: rgba(17, 22, 29, 0.7);
  backdrop-filter: blur(8px);
}
.topbar-left {
  display: flex;
  align-items: center;
  gap: 12px;
}
.crumb {
  font-size: 14px;
  font-weight: 600;
}

.content {
  flex: 1;
  overflow: auto;
  padding: 20px 22px 40px;
}
</style>
