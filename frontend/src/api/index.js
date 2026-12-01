import axios from 'axios'
import { ElMessage } from 'element-plus'

const http = axios.create({ baseURL: '/api', timeout: 180000 })

http.interceptors.request.use((config) => {
  const token = localStorage.getItem('ha_token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

http.interceptors.response.use(
  (res) => res.data,
  (err) => {
    const msg = err?.response?.data?.detail || err.message || '请求失败'
    if (err?.response?.status === 401) {
      localStorage.removeItem('ha_token')
      localStorage.removeItem('ha_user')
      localStorage.removeItem('ha_role')
      // 路由是 path 模式（createWebHistory），整页跳到 /login；
      // 已在 /login 时不再跳，避免反复整页刷新
      if (location.pathname !== '/login' && location.pathname !== '/change-password') location.href = '/login'
    } else if (err?.response?.status === 428) {
      // 首次强制改密：跳到改密页，不弹错误噪音
      if (location.pathname !== '/change-password') location.href = '/change-password'
    }
    if (err?.response?.status !== 428) {
      ElMessage.error(typeof msg === 'string' ? msg : JSON.stringify(msg))
    }
    return Promise.reject(err)
  }
)

export const auth = {
  // 普通用户自助注册（免审批，固定 user 角色）；医生/管理员由 super_admin 后台开通
  register: (username, password) => http.post('/auth/register', { username, password }),
  login: (username, password) => http.post('/auth/login', { username, password }),
  changePassword: (username, oldPassword, newPassword) =>
    http.post('/auth/change-password', { username, old_password: oldPassword, new_password: newPassword }),
  profile: () => http.get('/auth/profile'),
  updateProfile: (patch) => http.put('/auth/profile', patch),
  uploadAvatar: (file) => {
    const fd = new FormData()
    fd.append('file', file)
    return http.post('/auth/avatar', fd, { headers: { 'Content-Type': 'multipart/form-data' } })
  },
  // 微信扫码登录
  wechatQr: () => http.get('/auth/wechat/qr'),
  wechatPoll: (ticket) => http.get('/auth/wechat/poll', { params: { ticket } }),
  wechatConfirm: (ticket) => http.post('/auth/wechat/confirm', { ticket })
}

export const api = {
  parseText: (text) => http.post('/parse/text', { text }),
  parseFile: (file) => {
    const fd = new FormData()
    fd.append('file', file)
    return http.post('/parse/file', fd, { headers: { 'Content-Type': 'multipart/form-data' } })
  },
  createRecord: (payload) => http.post('/records', payload),
  listRecords: () => http.get('/records'),
  getRecord: (id) => http.get(`/records/${id}`),
  genReport: (id) => http.post(`/records/${id}/report`),
  updateRecord: (id, payload) => http.put(`/records/${id}`, payload),
  deleteRecord: (id) => http.delete(`/records/${id}`),
  overview: () => http.get('/overview'),
  trend: () => http.get('/trend'),
  trendAnalysis: () => http.post('/trend/analysis'),
  chat: (question, recordId) => http.post('/chat', { question, record_id: recordId }),
  insights: (recordId) => http.get('/rules/insights/latest', { params: recordId ? { record_id: recordId } : {} }),
  metricRule: (key) => http.get(`/rules/${key}`),
  metricCatalog: () => http.get('/rules/metrics'),
  checkTypes: () => http.get('/check-types'),
  health: () => http.get('/health')
}

export default http

// 医生、管理员共用的受保护工作台接口
export const staffApi = {
  patients: (q = '') => http.get('/staff/patients', { params: { q } }),
  records: (username) => http.get(`/staff/patients/${encodeURIComponent(username)}/records`),
  record: (id) => http.get(`/staff/records/${id}`),
  insights: (id) => http.get(`/staff/records/${id}/insights`),
  diagnoses: (id) => http.get(`/staff/records/${id}/diagnoses`),
  diagnose: (id, data) => http.post(`/staff/records/${id}/diagnoses`, data),
  myDiagnoses: () => http.get('/diagnoses/mine'),
  adminAuditLogs: (limit = 100) => http.get('/admin/audit-logs', { params: { limit } }),
  adminUsers: (q = '') => http.get('/admin/users', { params: { q } }), // 只读
  adminCreateRecord: (username, data) => http.post(`/admin/patients/${encodeURIComponent(username)}/records`, data),
  adminUpdateRecord: (id, data) => http.put(`/admin/records/${id}`, data),
  adminDeleteRecord: (id) => http.delete(`/admin/records/${id}`),
  adminRegenerateReport: (id) => http.post(`/admin/records/${id}/report`)
}

// 超级管理员：账号开通 / 角色 / 启停 / 重置密码（不再有 adminChangeRole）
export const superAdminApi = {
  users: (q = '') => http.get('/super-admin/users', { params: { q } }),
  diagnoses: (limit = 200) => http.get('/super-admin/diagnoses', { params: { limit } }),
  createUser: (username, role) => http.post('/super-admin/users', { username, role }),
  changeRole: (username, role) => http.put(`/super-admin/users/${encodeURIComponent(username)}/role`, { role }),
  setEnabled: (username, enabled) => http.put(`/super-admin/users/${encodeURIComponent(username)}/enabled`, { enabled }),
  resetPassword: (username) => http.post(`/super-admin/users/${encodeURIComponent(username)}/reset-password`),
  auditLogs: (limit = 100) => http.get('/super-admin/audit-logs', { params: { limit } })
}
