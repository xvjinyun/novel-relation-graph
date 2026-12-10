import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  {
    path: '/',
    name: 'works',
    component: () => import('../views/WorkListView.vue'),
    meta: { title: '作品库' }
  },
  {
    path: '/works/:workId/graph',
    name: 'graph',
    component: () => import('../views/GraphView.vue'),
    meta: { title: '人物关系图谱' }
  },
  {
    path: '/:pathMatch(.*)*',
    name: 'not-found',
    component: () => import('../views/NotFoundView.vue'),
    meta: { title: '页面不存在' }
  }
]

export default createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior: () => ({ top: 0 })
})
