<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api } from '@/api'

const platform = ref('bilibili')
const keywords = ref<any[]>([])
const watchlist = ref<any[]>([])
const loading = ref(false)

const addVisible = ref(false)
const addForm = ref({ keyword: '', weight: 80 })
const batchVisible = ref(false)
const batchText = ref('')

const tabs = [
  { code: 'bilibili', label: 'B站' },
  { code: 'douyin', label: '抖音' },
  { code: 'xiaohongshu', label: '小红书' },
]

async function load() {
  loading.value = true
  try {
    const [k, w] = await Promise.all([api.keywords(platform.value), api.watchlist(platform.value)])
    keywords.value = k
    watchlist.value = w
  } finally {
    loading.value = false
  }
}

async function addKeyword() {
  if (!addForm.value.keyword.trim()) {
    ElMessage.warning('请输入关键词')
    return
  }
  await api.addKeyword({
    platform: platform.value,
    keyword: addForm.value.keyword.trim(),
    weight: addForm.value.weight,
  })
  ElMessage.success('已添加')
  addVisible.value = false
  addForm.value.keyword = ''
  await load()
}

async function batchImport() {
  const list = batchText.value
    .split('\n')
    .map((s) => s.trim())
    .filter(Boolean)
  if (!list.length) {
    ElMessage.warning('请每行输入一个关键词')
    return
  }
  const r: any = await api.batchKeywords({ platform: platform.value, keywords: list, weight: 80 })
  ElMessage.success(`导入完成：新增 ${r.inserted}，跳过重复 ${r.skipped}`)
  batchVisible.value = false
  batchText.value = ''
  await load()
}

async function removeKeyword(row: any) {
  await ElMessageBox.confirm(`删除关键词「${row.keyword}」？`, '确认', { type: 'warning' })
  await api.deleteKeyword(row.id)
  ElMessage.success('已删除')
  await load()
}

async function saveWeight(row: any) {
  await api.updateKeyword(row.id, { weight: row.weight })
  ElMessage.success('权重已更新')
}

async function removeWatch(row: any) {
  await ElMessageBox.confirm(`移出监控池「${row.nickname || row.platformUid}」？`, '确认', {
    type: 'warning',
  })
  await api.deleteWatch(row.id)
  await load()
}

onMounted(load)
</script>

<template>
  <div class="page">
    <div class="intro hr-card">
      <div class="intro-title">候选池决定榜单覆盖率</div>
      <div class="intro-body">
        本系统不使用「全平台全量数据」（平台不提供）。所有榜单都是<b>候选池内</b>的 TOP100。
        候选池由三部分组成：平台榜单 / 热门流、<b>关键词搜索结果</b>、达人监控池。<br />
        关键词越多、越贴近你关注的赛道，榜单就越接近你想要的"爆款"。每个关键词会在
        9 个时间窗口下分别检索一次，所以关键词数量直接影响采集耗时（约 12 秒/词/轮）。
      </div>
    </div>

    <div class="hr-card body">
      <el-tabs v-model="platform" @tab-change="load">
        <el-tab-pane v-for="t in tabs" :key="t.code" :label="t.label" :name="t.code" />
      </el-tabs>

      <div class="toolbar">
        <span class="title">关键词池（{{ keywords.length }}）</span>
        <div class="spacer" />
        <el-button size="small" :icon="'Plus'" @click="addVisible = true">新增</el-button>
        <el-button size="small" :icon="'Upload'" @click="batchVisible = true">批量导入</el-button>
      </div>

      <el-table v-loading="loading" :data="keywords" size="small" empty-text="暂无关键词">
        <el-table-column prop="keyword" label="关键词" min-width="180" />
        <el-table-column label="权重" width="160">
          <template #default="{ row }">
            <el-input-number
              v-model="row.weight"
              :min="1"
              :max="999"
              size="small"
              controls-position="right"
              style="width: 110px"
              @change="saveWeight(row)"
            />
          </template>
        </el-table-column>
        <el-table-column prop="sortType" label="排序方式" width="110">
          <template #default="{ row }">
            {{ row.sortType === 'HOT' ? '按热度' : '按时间' }}
          </template>
        </el-table-column>
        <el-table-column prop="lastCrawledAt" label="最后采集" width="170">
          <template #default="{ row }">{{ row.lastCrawledAt || '—' }}</template>
        </el-table-column>
        <el-table-column label="操作" width="80" align="center">
          <template #default="{ row }">
            <el-button text size="small" type="danger" @click="removeKeyword(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>

      <div class="toolbar" style="margin-top: 22px">
        <span class="title">达人监控池（{{ watchlist.length }}）</span>
        <span class="dim">用于补采指定创作者的近期作品，M2 起生效</span>
      </div>
      <el-table :data="watchlist" size="small" empty-text="尚未添加监控达人">
        <el-table-column prop="nickname" label="昵称" min-width="140">
          <template #default="{ row }">{{ row.nickname || '—' }}</template>
        </el-table-column>
        <el-table-column prop="platformUid" label="平台 ID" min-width="180" />
        <el-table-column prop="remark" label="备注" min-width="140">
          <template #default="{ row }">{{ row.remark || '—' }}</template>
        </el-table-column>
        <el-table-column label="操作" width="80" align="center">
          <template #default="{ row }">
            <el-button text size="small" type="danger" @click="removeWatch(row)">移除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <el-dialog v-model="addVisible" title="新增关键词" width="420px">
      <el-form label-width="70px">
        <el-form-item label="关键词">
          <el-input v-model="addForm.keyword" placeholder="例如：露营、AI、游戏" />
        </el-form-item>
        <el-form-item label="权重">
          <el-input-number v-model="addForm.weight" :min="1" :max="999" />
          <span class="dim" style="margin-left: 8px">越大越先被采集</span>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="addVisible = false">取消</el-button>
        <el-button type="primary" @click="addKeyword">确定</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="batchVisible" title="批量导入关键词" width="520px">
      <el-input
        v-model="batchText"
        type="textarea"
        :rows="8"
        placeholder="每行一个关键词，例如：&#10;露营&#10;AI 绘画&#10;独立游戏"
      />
      <template #footer>
        <el-button @click="batchVisible = false">取消</el-button>
        <el-button type="primary" @click="batchImport">导入</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.page {
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.intro {
  padding: 14px 18px;
}
.intro-title {
  font-size: 13.5px;
  font-weight: 600;
  margin-bottom: 7px;
  color: #ffb020;
}
.intro-body {
  font-size: 12.5px;
  line-height: 1.75;
  color: var(--hr-text-dim);
}
.intro-body b {
  color: var(--hr-text);
  font-weight: 500;
}
.body {
  padding: 8px 18px 16px;
}
.toolbar {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 6px 0 10px;
}
.toolbar .title {
  font-size: 13px;
  font-weight: 600;
}
.spacer {
  flex: 1;
}
.dim {
  color: var(--hr-text-dim);
  font-size: 11.5px;
}
</style>
