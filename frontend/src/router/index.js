import { createRouter, createWebHistory } from 'vue-router'
import { auth } from '@/api'
import Login from '@/views/Login.vue'
import Overview from '@/views/Overview.vue'
import Entry from '@/views/Entry.vue'
import Trend from '@/views/Trend.vue'
import History from '@/views/History.vue'
import Chat from '@/views/Chat.vue'
import Settings from '@/views/Settings.vue'
import WechatMock from '@/views/WechatMock.vue'
import StaffWorkspace from '@/views/StaffWorkspace.vue'
import SuperAdminPanel from '@/views/SuperAdminPanel.vue'
import ForceChangePassword from '@/views/ForceChangePassword.vue'

export const homeForRole = (role) =>
  role === 'super_admin' ? '/super_admin/dashboard'
  : role === 'admin' ? '/admin/dashboard'
  : role === 'doctor' ? '/doctor/dashboard'
  : '/overview'

const userRoutes = [
  ['/overview', '报告总览', Overview], ['/entry', '录入体检', Entry],
  ['/trend', '指标趋势', Trend], ['/history', '历史档案', History], ['/chat', 'AI 问答', Chat]
].map(([path, title, component]) => ({ path, component, meta: { title, roles: ['user'] } }))
const roleRoutes = (role, sections) => sections.map(([section, title]) => ({
  path: `/${role}/${section}`, component: StaffWorkspace,
  meta: { title, roles: [role], section }
}))
const routes = [
  { path: '/login', component: Login, meta: { public: true } },
  { path: '/wechat-mock', component: WechatMock, meta: { public: true } },
  { path: '/change-password', component: ForceChangePassword, meta: { title: '修改初始密码', mustChange: true } },
  { path: '/', redirect: '/overview' },
  ...userRoutes,
  ...roleRoutes('doctor', [['dashboard','医生工作台'],['reports','体检报告'],['trends','健康趋势']]),
  ...roleRoutes('admin', [['dashboard','数据维护'],['users','用户管理'],['audit','操作日志']]),
  ...[['dashboard','账号总览'],['users','账号管理'],['diagnoses','医生批改'],['audit','审计日志']].map(([section, title]) => ({
    path: `/super_admin/${section}`, component: SuperAdminPanel,
    meta: { title, roles: ['super_admin'], section }
  })),
  { path: '/staff', redirect: '/doctor/dashboard' },
  { path: '/settings', component: Settings, meta: { title: '个人设置', roles: ['user','doctor','admin','super_admin'] } },
  { path: '/:pathMatch(.*)*', redirect: '/overview' }
]
const router = createRouter({ history: createWebHistory(), routes })
export function resetRoleCache() {}
router.beforeEach(async (to) => {
  const token = localStorage.getItem('ha_token')
  if (to.meta.public) return token && to.path === '/login' ? homeForRole(await getRole(token).catch(() => 'user')) : true
  if (!token) return '/login'
  try {
    const profile = await auth.profile()
    const role = profile.role || 'user'
    const mustChange = !!profile.must_change_password
    localStorage.setItem('ha_role', role)
    // 首次强制改密：除改密页外一律跳转过去，改完才能进业务页
    if (mustChange && to.path !== '/change-password') return '/change-password'
    if (!mustChange && to.path === '/change-password') return homeForRole(role)
    if (to.path === '/staff') return homeForRole(role)
    if (to.meta.roles && !to.meta.roles.includes(role)) return homeForRole(role)
    return true
  } catch {
    resetRoleCache()
    localStorage.removeItem('ha_token')
    localStorage.removeItem('ha_user')
    localStorage.removeItem('ha_role')
    return '/login'
  }
})
export default router
