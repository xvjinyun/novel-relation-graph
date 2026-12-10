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
    path: '/works/:workId/characters/:characterId',
    name: 'character',
    component: () => import('../views/CharacterView.vue'),
    meta: { title: '人物详情' }
  },
  {
    path: '/works/:workId/sentiment',
    name: 'sentiment',
    component: () => import('../views/SentimentView.vue'),
    meta: { title: '情感曲线' }
  },
  {
    path: '/works/:workId/qa',
    name: 'qa',
    component: () => import('../views/QaView.vue'),
    meta: { title: '智能问答' }
  },
  {
    path: '/works/:workId/chapters/:chapterNo',
    name: 'chapter',
    component: () => import('../views/ChapterView.vue'),
    meta: { title: '章节正文' }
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
