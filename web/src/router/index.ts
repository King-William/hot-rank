import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  { path: '/', redirect: '/rank' },
  {
    path: '/rank',
    name: 'rank',
    component: () => import('@/views/RankView.vue'),
    meta: { title: '热榜榜单', icon: 'TrendCharts' },
  },
  {
    path: '/dashboard',
    name: 'dashboard',
    component: () => import('@/views/DashboardView.vue'),
    meta: { title: '总览看板', icon: 'DataBoard' },
  },
  {
    path: '/task',
    name: 'task',
    component: () => import('@/views/TaskView.vue'),
    meta: { title: '采集监控', icon: 'Monitor' },
  },
  {
    path: '/pool',
    name: 'pool',
    component: () => import('@/views/PoolView.vue'),
    meta: { title: '候选池', icon: 'Files' },
  },
  {
    path: '/settings',
    name: 'settings',
    component: () => import('@/views/SettingsView.vue'),
    meta: { title: '系统设置', icon: 'Setting' },
  },
]

export default createRouter({
  history: createWebHistory(),
  routes,
})
