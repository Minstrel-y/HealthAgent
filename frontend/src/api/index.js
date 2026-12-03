import axios from 'axios'
import { ElMessage } from 'element-plus'

const http = axios.create({ baseURL: '/api', timeout: 180000 })

const fieldNames = {
  title: '诊断标题', impression: '临床评估', advice: '处理及健康建议', follow_up: '复查建议',
  phone: '手机号', code: '验证码', username: '账号', password: '密码'
}

function validationMessage(error) {
  const field = fieldNames[error?.loc?.at(-1)] || '填写内容'
  const count = error?.ctx?.min_length ?? error?.ctx?.max_length
  if (error?.type === 'missing') return `${field}不能为空`
  if (error?.type === 'string_too_short') return `${field}至少填写 ${count} 个字`
  if (error?.type === 'string_too_long') return `${field}最多填写 ${count} 个字`
  if (error?.type === 'string_type') return `${field}格式不正确`
  return `${field}不符合填写要求`
}

function responseMessage(err) {
  const detail = err?.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) return [...new Set(detail.map(validationMessage))].join('；') || '填写内容不符合要求'
  if (detail && typeof detail === 'object') return detail.message || '填写内容不符合要求'
  return err?.message || '请求失败'
}

http.interceptors.request.use((config) => {
  const token = localStorage.getItem('ha_token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

http.interceptors.response.use(
  (res) => res.data,
  (err) => {
    const msg = responseMessage(err)
    if (err?.response?.status === 401) {
      localStorage.removeItem('ha_token')
      localStorage.removeItem('ha_user')
      localStorage.removeItem('ha_role')
      // 路由是 path 模式（createWebHistory），整页跳到 /login；
      // 已在 /login 时不再跳，避免反复整页刷新
      if (location.pathname !== '/login') location.href = '/login'
    }
    ElMessage.error(msg)
    return Promise.reject(err)
  }
)

export const auth = {
  methods: () => http.get('/auth/methods'),
  register: (username, password, role = 'user') => http.post('/auth/register', { username, password, role }),
  login: (username, password, role = 'user') => http.post('/auth/login', { username, password, role }),
  sendPhoneCode: (phone) => http.post('/auth/phone/send-code', { phone }),
  phoneLogin: (phone, code) => http.post('/auth/phone/login', { phone, code }),
  profile: () => http.get('/auth/profile'),
  updateConsents: (health_data, external_ai) => http.put('/auth/consents', { health_data, external_ai }),
  changePassword: (current_password, new_password) => http.put('/auth/password', { current_password, new_password }),
  updateProfile: (patch) => http.put('/auth/profile', patch),
  uploadAvatar: (file) => {
    const fd = new FormData()
    fd.append('file', file)
    return http.post('/auth/avatar', fd, { headers: { 'Content-Type': 'multipart/form-data' } })
  }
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
  requestReview: (payload) => http.post('/review-requests', payload),
  myReviewRequests: () => http.get('/review-requests/mine'),
  markFollowup: (id, done) => http.put(`/review-requests/${id}/followup`, { done }),
  getRecord: (id) => http.get(`/records/${id}`),
  genReport: (id) => http.post(`/records/${id}/report`),
  updateRecord: (id, payload) => http.put(`/records/${id}`, payload),
  deleteRecord: (id) => http.delete(`/records/${id}`),
  overview: () => http.get('/overview'),
  trend: () => http.get('/trend'),
  chronicTrend: () => http.get('/trend/chronic'),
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
  reviewAIReport: (id, data) => http.post(`/staff/records/${id}/ai-review`, data),
  insights: (id) => http.get(`/staff/records/${id}/insights`),
  diagnoses: (id) => http.get(`/staff/records/${id}/diagnoses`),
  diagnose: (id, data) => http.post(`/staff/records/${id}/diagnoses`, data),
  reviewRequests: (status = '') => http.get('/staff/review-requests', { params: { status } }),
  claimReview: (id) => http.post(`/staff/review-requests/${id}/claim`),
  completeReview: (id, data) => http.post(`/staff/review-requests/${id}/complete`, data),
  myDiagnoses: () => http.get('/diagnoses/mine'),
  adminAuditLogs: (limit = 100) => http.get('/admin/audit-logs', { params: { limit } }),
  adminUsers: (params = {}) => http.get('/admin/users', { params }),
  adminChangeRole: (username, role) => http.put(`/admin/users/${encodeURIComponent(username)}/role`, { role }),
  adminDeleteUser: (username) => http.delete(`/admin/users/${encodeURIComponent(username)}`),
  adminCreateRecord: (username, data) => http.post(`/admin/patients/${encodeURIComponent(username)}/records`, data),
  adminUpdateRecord: (id, data) => http.put(`/admin/records/${id}`, data),
  adminDeleteRecord: (id) => http.delete(`/admin/records/${id}`),
  adminRegenerateReport: (id) => http.post(`/admin/records/${id}/report`)
}
