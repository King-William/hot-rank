import client from './client'

export interface RankItem {
  rankNo: number
  contentId: number
  platform: string
  platformName: string
  title: string
  coverUrl?: string
  contentUrl?: string
  creatorName?: string
  categoryCode?: string
  categoryName?: string
  publishTime?: string
  durationSec?: number
  metricCode: string
  metricValue: number
  viewCount?: number
  likeCount?: number
  commentCount?: number
  heatScore?: number
  suspectFlag?: number
  rankDelta?: number | null
  previousRank?: number | null
}

export interface PageResult<T> {
  records: T[]
  total: number
  page: number
  size: number
}

export interface BoardsData {
  windows: { code: string; name: string; hint?: string }[]
  metrics: { code: string; name: string }[]
  platforms: { code: string; name: string; color?: string }[]
  currentBatch?: {
    id: number
    bizDate: string
    status: string
    rowCount: number
    finishedAt?: string
  }
}

export interface TaskItem {
  id: number
  taskCode: string
  platform: string
  platformName: string
  taskType: string
  name: string
  cronExpr: string
  enabled: boolean
  qpsLimit: number
  pageIntervalMs: number
  maxPages: number
  lastRunAt?: string
  lastStatus?: string
  runs24h: number
  success24h: number
  items24h: number
}

export interface CrawlLog {
  id: number
  taskCode: string
  platform: string
  status: string
  startedAt: string
  durationMs?: number
  httpCount: number
  itemsFetched: number
  itemsNew: number
  itemsUpdated: number
  errorCode?: string
  errorMsg?: string
}

export const api = {
  boards: () => client.get<any, BoardsData>('/rank/boards'),

  rankList: (params: {
    window: string
    metric: string
    platform: string
    page?: number
    size?: number
  }) => client.get<any, PageResult<RankItem>>('/rank/list', { params }),

  rankTop: (params: { window: string; metric: string; platform: string; limit?: number }) =>
    client.get<any, RankItem[]>('/rank/top', { params }),

  recalc: () => client.post<any, { running: boolean; batchId: number }>('/rank/recalc'),

  batches: (limit = 10) => client.get<any, any[]>('/rank/batches', { params: { limit } }),

  coverage: (window: string) =>
    client.get<any, { platform: string; cnt: number; maxRank: number }[]>('/rank/coverage', {
      params: { window },
    }),

  content: (id: number) => client.get<any, any>(`/content/${id}`),
  contentTrend: (id: number, days = 30) =>
    client.get<any, any[]>(`/content/${id}/trend`, { params: { days } }),
  contentRanks: (id: number) => client.get<any, any[]>(`/content/${id}/ranks`),
  contentStats: () => client.get<any, any>('/content/stats'),
  dailyTrend: (days = 7) => client.get<any, any[]>('/content/daily-trend', { params: { days } }),
  platformShare: () => client.get<any, any[]>('/content/platform-share'),

  tasks: (platform?: string) => client.get<any, TaskItem[]>('/task/list', { params: { platform } }),
  setTaskEnabled: (id: number, enabled: boolean) =>
    client.patch(`/task/${id}/enabled`, null, { params: { enabled } }),
  triggerTask: (id: number) => client.post<any, string>(`/task/${id}/trigger`),
  taskLogs: (params: { taskId?: number; status?: string; page?: number; size?: number }) =>
    client.get<any, PageResult<CrawlLog>>('/task/logs', { params }),
  taskOverview: () => client.get<any, any>('/task/overview'),
  accounts: () => client.get<any, any[]>('/task/accounts'),

  keywords: (platform: string) => client.get<any, any[]>('/pool/keywords', { params: { platform } }),
  addKeyword: (data: any) => client.post('/pool/keywords', data),
  updateKeyword: (id: number, data: any) => client.put(`/pool/keywords/${id}`, data),
  deleteKeyword: (id: number) => client.delete(`/pool/keywords/${id}`),
  batchKeywords: (data: any) => client.post<any, any>('/pool/keywords/batch', data),
  watchlist: (platform: string) => client.get<any, any[]>('/pool/watchlist', { params: { platform } }),
  addWatch: (data: any) => client.post('/pool/watchlist', data),
  deleteWatch: (id: number) => client.delete(`/pool/watchlist/${id}`),

  health: () => client.get<any, any>('/system/health'),
  stats: () => client.get<any, any>('/system/stats'),
}
