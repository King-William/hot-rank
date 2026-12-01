export function formatNumber(v?: number | null): string {
  if (v === null || v === undefined) return '—'
  if (v >= 100000000) return (v / 100000000).toFixed(1).replace(/\.0$/, '') + '亿'
  if (v >= 10000) return (v / 10000).toFixed(1).replace(/\.0$/, '') + '万'
  return String(v)
}

export function formatDuration(sec?: number | null): string {
  if (!sec || sec <= 0) return '—'
  const m = Math.floor(sec / 60)
  const s = sec % 60
  return `${m}:${String(s).padStart(2, '0')}`
}

export const platformMeta: Record<string, { name: string; color: string; bg: string }> = {
  bilibili: { name: 'B站', color: '#FB7299', bg: 'rgba(251,114,153,0.14)' },
  douyin: { name: '抖音', color: '#25F4EE', bg: 'rgba(37,244,238,0.12)' },
  xiaohongshu: { name: '小红书', color: '#FF2442', bg: 'rgba(255,36,66,0.12)' },
}

export function platformOf(code: string) {
  return platformMeta[code] || { name: code, color: '#8b949e', bg: 'rgba(139,148,158,0.12)' }
}

/** 相对发布时间，例如 "3小时前" */
export function timeAgo(s?: string): string {
  if (!s) return '—'
  const t = new Date(s.replace(/-/g, '/')).getTime()
  if (Number.isNaN(t)) return s
  const diff = Date.now() - t
  if (diff < 0) return '刚刚'
  const m = Math.floor(diff / 60000)
  if (m < 60) return `${m || 1}分钟前`
  const h = Math.floor(m / 60)
  if (h < 24) return `${h}小时前`
  const d = Math.floor(h / 24)
  if (d < 30) return `${d}天前`
  const mo = Math.floor(d / 30)
  if (mo < 12) return `${mo}个月前`
  return `${Math.floor(mo / 12)}年前`
}
