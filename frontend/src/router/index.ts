import { createRouter, createWebHistory } from 'vue-router'

import Overview from '@/views/Overview.vue'
import ApprovalView from '@/views/ApprovalView.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    { path: '/approval', name: 'approval', component: ApprovalView },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
