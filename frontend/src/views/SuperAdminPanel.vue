<template>
  <div class="sa-page theme-super">
    <div class="staff-head">
      <div>
        <h2>{{ pageTitle }}</h2>
        <p>◈ 身份与权限中枢 · 账号生命周期管理 · 最高权限监督 · 超级管理员专属</p>
      </div>
      <el-tag type="danger" effect="dark" size="large">超级管理员</el-tag>
    </div>

    <div v-loading="loading" element-loading-text="读取中…">
      <div v-if="section === 'dashboard'" class="staff-dashboard">
        <div class="card staff-summary"><b>账号总数</b><strong>{{ users.length }}</strong><small>含医护与患者</small></div>
        <div class="card staff-summary"><b>医生批改记录</b><strong>{{ diagnoses.length }}</strong><small>全量诊断</small></div>
        <div class="card staff-summary"><b>审计事件</b><strong>{{ auditLogs.length }}</strong><small>最近 200 条</small></div>
      </div>

      <!-- 账号管理 -->
      <template v-if="section === 'users' || section === 'dashboard'">
        <section class="card">
          <div class="flex-between" style="margin-bottom:12px;">
            <b>开通新账号</b>
            <span class="hint">只能开通医生 / 管理员；超级管理员请用 bootstrap_admin.py --promote</span>
          </div>
          <el-form :inline="true" @submit.prevent="createUser">
            <el-form-item label="账号"><el-input v-model.trim="newUsername" placeholder="登录账号" style="width:180px;" /></el-form-item>
            <el-form-item label="角色">
              <el-select v-model="newRole" style="width:130px;">
                <el-option label="医生" value="doctor" />
                <el-option label="管理员" value="admin" />
              </el-select>
            </el-form-item>
            <el-form-item><el-button type="primary" :loading="creating" @click="createUser">开通并生成初始密码</el-button></el-form-item>
          </el-form>
        </section>

        <section class="card" style="margin-top:16px;">
          <div class="flex-between" style="margin-bottom:12px;">
            <b>账号列表</b>
            <el-input v-model="keyword" clearable placeholder="搜索账号" style="width:200px;" @keyup.enter="loadAll">
              <template #append><el-button @click="loadAll">搜索</el-button></template>
            </el-input>
          </div>
          <el-table :data="users" size="small" stripe v-loading="loading">
            <el-table-column prop="username" label="账号" min-width="130" />
            <el-table-column prop="nickname" label="昵称" min-width="110" />
            <el-table-column label="角色" width="140">
              <template #default="{ row }">
                <el-select :model-value="row.role" size="small" :disabled="row.username === myUsername"
                           @change="changeRole(row, $event)">
                  <el-option label="普通用户" value="user" />
                  <el-option label="医生" value="doctor" />
                  <el-option label="管理员" value="admin" />
                  <el-option label="超级管理员" value="super_admin" />
                </el-select>
              </template>
            </el-table-column>
            <el-table-column label="状态" width="100">
              <template #default="{ row }">
                <el-tag :type="row.enabled ? 'success' : 'danger'" size="small">{{ row.enabled ? '启用' : '已停用' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="操作" min-width="230" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" size="small" :disabled="row.username === myUsername"
                           @click="toggleEnabled(row)">{{ row.enabled ? '停用' : '启用' }}</el-button>
                <el-button link type="warning" size="small" :disabled="row.username === myUsername"
                           @click="resetPwd(row)">重置密码</el-button>
              </template>
            </el-table-column>
          </el-table>
          <el-empty v-if="!users.length && !loading" description="没有账号" />
        </section>
      </template>

      <!-- 医生批改记录：superadmin 最高权限查看 -->
      <section v-if="section === 'diagnoses'" class="card">
        <div class="flex-between" style="margin-bottom:12px;">
          <b>全量医生诊断 / 批改记录</b>
          <el-button size="small" @click="loadDiagnoses">刷新</el-button>
        </div>
        <el-table :data="diagnoses" size="small" stripe max-height="620">
          <el-table-column prop="created_at" label="时间" min-width="150" />
          <el-table-column prop="doctor_username" label="医生" min-width="110" />
          <el-table-column prop="patient" label="患者" min-width="110" />
          <el-table-column prop="title" label="诊断标题" min-width="160" />
          <el-table-column prop="record_id" label="记录号" width="90" />
          <el-table-column type="expand">
            <template #default="{ row }">
              <div class="diag-detail">
                <p><b>临床评估：</b>{{ row.impression }}</p>
                <p><b>处理建议：</b>{{ row.advice }}</p>
                <p v-if="row.follow_up"><b>复查建议：</b>{{ row.follow_up }}</p>
              </div>
            </template>
          </el-table-column>
        </el-table>
        <el-empty v-if="!diagnoses.length && !loading" description="暂无医生诊断记录" />
      </section>

      <!-- 审计日志 -->
      <section v-if="section === 'audit'" class="card">
        <div class="flex-between" style="margin-bottom:12px;"><b>全量审计日志（含 admin / doctor / super_admin 操作）</b><el-button size="small" @click="loadAudit">刷新</el-button></div>
        <el-table :data="auditLogs" size="small" stripe max-height="620">
          <el-table-column prop="created_at" label="时间" min-width="165" />
          <el-table-column prop="actor_username" label="操作人" min-width="115" />
          <el-table-column prop="action" label="操作类型" min-width="220" />
          <el-table-column prop="target_username" label="目标用户" min-width="120" />
          <el-table-column prop="record_id" label="记录编号" width="100" />
        </el-table>
        <el-empty v-if="!auditLogs.length && !loading" description="暂无操作记录" />
      </section>
    </div>

    <!-- 初始密码弹窗：明文只显示这一次 -->
    <el-dialog v-model="pwdDialog" title="初始密码（仅显示一次）" width="460px" append-to-body
               :close-on-click-modal="false" :show-close="false">
      <el-alert type="warning" :closable="false" show-icon
                title="请立即复制并线下转交用户；关闭后无法再次查看，遗失请使用「重置密码」。" style="margin-bottom:14px;" />
      <div class="pwd-box">
        <code>{{ initialPassword }}</code>
        <el-button size="small" @click="copyPwd">复制</el-button>
      </div>
      <template #footer><el-button type="primary" @click="pwdDialog = false">我已保存</el-button></template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { superAdminApi } from '@/api'

const route = useRoute()
const section = computed(() => route.meta.section || 'dashboard')
const pageTitle = computed(() => route.meta.title || '账号管理')
const myUsername = localStorage.getItem('ha_user') || ''
const users = ref([])
const diagnoses = ref([])
const keyword = ref('')
const auditLogs = ref([])
const newUsername = ref('')
const newRole = ref('doctor')
const creating = ref(false)
const loading = ref(false)
const pwdDialog = ref(false)
const initialPassword = ref('')

async function loadAll() {
  loading.value = true
  try {
    const u = await superAdminApi.users(keyword.value)
    users.value = u.users || []
  } catch (e) {
    ElMessage.error('账号列表加载失败：' + (e?.response?.data?.detail || e?.message || '未知错误'))
  } finally {
    loading.value = false
  }
  if (section.value === 'diagnoses') await loadDiagnoses()
  if (section.value === 'audit') await loadAudit()
}

async function loadDiagnoses() {
  try {
    const res = await superAdminApi.diagnoses(200)
    diagnoses.value = res.items || []
  } catch (e) {
    ElMessage.error('批改记录加载失败')
  }
}

async function loadAudit() {
  try {
    const res = await superAdminApi.auditLogs(200)
    auditLogs.value = res.items || []
  } catch { /* ignore */ }
}

async function createUser() {
  if (!newUsername.value) {
    ElMessage.warning('请填写账号')
    return
  }
  creating.value = true
  try {
    const res = await superAdminApi.createUser(newUsername.value, newRole.value)
    initialPassword.value = res.initial_password
    pwdDialog.value = true
    newUsername.value = ''
    await loadAll()
  } catch (e) {
    ElMessage.error(e?.response?.data?.detail || '开通失败')
  } finally {
    creating.value = false
  }
}

async function changeRole(row, role) {
  try {
    await superAdminApi.changeRole(row.username, role)
    ElMessage.success('角色已变更，该账号需重新登录')
    await loadAll()
  } catch (e) {
    ElMessage.error(e?.response?.data?.detail || '变更失败')
    await loadAll()
  }
}

async function toggleEnabled(row) {
  const action = row.enabled ? '停用' : '启用'
  try {
    await ElMessageBox.confirm(`确认${action}账号「${row.username}」？`, '提示', { type: 'warning' })
    await superAdminApi.setEnabled(row.username, !row.enabled)
    ElMessage.success(`已${action}`)
    await loadAll()
  } catch { /* 用户取消 */ }
}

async function resetPwd(row) {
  try {
    await ElMessageBox.confirm(`重置「${row.username}」密码？旧密码立即失效。`, '提示', { type: 'warning' })
    const res = await superAdminApi.resetPassword(row.username)
    initialPassword.value = res.initial_password
    pwdDialog.value = true
  } catch (e) {
    if (e !== 'cancel') ElMessage.error(e?.response?.data?.detail || '重置失败')
  }
}

async function copyPwd() {
  try {
    await navigator.clipboard.writeText(initialPassword.value)
    ElMessage.success('已复制')
  } catch {
    ElMessage.warning('请手动复制')
  }
}

onMounted(loadAll)
</script>

<style scoped>
/* 超级管理员：紫罗兰警示主题，与 admin 红 / doctor 青绿区分 */
.theme-super { --role-accent:#7c3aed; --role-soft:#f5f3ff; --role-accent-2:#6d28d9; }
.sa-page { padding:8px 0 30px; }
.staff-head { display:flex; justify-content:space-between; align-items:center; margin-bottom:18px; border-left:5px solid var(--role-accent); padding-left:14px; }
.staff-head h2 { margin:0; font-size:24px; color:var(--role-accent); }
.staff-head p { margin:4px 0 0; color:var(--role-accent-2); font-weight:500; }
.staff-dashboard { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:16px; margin-bottom:16px; }
@media(max-width:850px){ .staff-dashboard{ grid-template-columns:1fr; } }
.staff-summary { display:flex; flex-direction:column; gap:6px; border-top:3px solid var(--role-accent); }
.staff-summary strong { font-size:25px; color:var(--role-accent); }
.staff-summary small { color:var(--sub,#64748b); }
.hint { color:var(--sub,#64748b); font-size:12px; }
.flex-between { display:flex; justify-content:space-between; align-items:center; gap:8px; }
.diag-detail p { margin:4px 0; font-size:13px; white-space:pre-wrap; }
.pwd-box { display:flex; align-items:center; gap:12px; padding:12px; background:#f5f7fa; border-radius:8px; }
.pwd-box code { flex:1; font-size:16px; word-break:break-all; user-select:all; }
</style>
