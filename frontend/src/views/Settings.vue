<template>
  <div>
    <div class="page-title">个人设置</div>
    <p class="muted">头像、字号、性别等偏好会同步到你的账号；性别会影响部分指标的参考区间。</p>

    <div v-if="loading" class="card"><el-skeleton :rows="6" animated /></div>

    <div v-else class="set-grid">
      <!-- 左：头像与基本信息 -->
      <div class="card">
        <div class="card-title">头像与基本信息</div>

        <div class="avatar-block">
          <div class="avatar-preview">
            <img v-if="form.avatar?.startsWith('/uploads')" :src="form.avatar" alt="头像" />
            <span v-else>{{ form.avatar || initial }}</span>
          </div>
          <div style="flex:1;min-width:0;">
            <el-button size="small" :loading="uploading" @click="pickFile">上传图片</el-button>
            <input ref="fileRef" type="file" accept="image/*" hidden @change="onFile" />
            <p class="faint" style="margin:6px 0 10px;">支持 png / jpg / webp，不超过 3MB</p>
            <div class="preset-row">
              <span v-for="(p, i) in presets" :key="i" class="preset" :class="{ active: form.avatar === p }"
                    @click="usePreset(p)">{{ p }}</span>
              <span class="preset none" :class="{ active: !form.avatar }" @click="usePreset('')">无头像</span>
            </div>
          </div>
        </div>

        <div class="form-row">
          <label>昵称</label>
          <el-input v-model="form.nickname" placeholder="显示用的名字" style="max-width:240px;" />
        </div>

        <div class="form-row">
          <label>性别</label>
          <el-radio-group v-model="form.sex">
            <el-radio value="male">男</el-radio>
            <el-radio value="female">女</el-radio>
            <el-radio value="unknown">不填</el-radio>
          </el-radio-group>
          <span class="faint">肌酐、尿酸的参考区间男女不同，填写后判读更准确</span>
        </div>

        <div class="form-row">
          <label>出生日期</label>
          <el-input v-model="form.birthday" placeholder="YYYY-MM-DD" style="max-width:240px;" />
        </div>
      </div>

      <!-- 右：显示偏好 -->
      <div class="card">
        <div class="card-title">显示偏好</div>

        <div class="font-block">
          <div class="font-head">
            <span>界面字号</span>
            <b>{{ Math.round(fontScale * 100) }}%</b>
          </div>
          <el-slider v-model="fontScale" :min="85" :max="140" :step="5" show-stops
                     @input="applyScale" @change="save" />
          <div class="font-preview">
            <div class="pv-title">预览效果</div>
            <div class="pv-text">
              收缩压 138 mmHg 属于临界范围，建议控制盐分摄入并保持规律有氧运动。
            </div>
            <el-button size="small" style="margin-top:10px;" disabled>示例按钮</el-button>
          </div>
          <el-button text size="small" @click="resetScale">恢复默认 100%</el-button>
        </div>

        <el-divider />

        <div class="save-bar">
          <el-button type="primary" :loading="saving" @click="save">保存设置</el-button>
          <el-button @click="load">放弃修改</el-button>
        </div>

        <p class="faint" style="margin-top:12px;">
          字号会作用于整个界面（含卡片、图表文字），并随账号同步；<br />
          下次在其他设备登录会自动应用。
        </p>
      </div>
    </div>

    <div class="card" style="margin-top:16px;">
      <div class="card-title">健康信息处理选择</div>
      <p class="muted">以下两项分别选择，均不会自动勾选。撤回后停止对应的新处理；已保存的历史记录仍可在历史档案中管理。</p>
      <p v-if="operatorName || privacyPolicyUrl" class="muted">运营主体：{{ operatorName || '待配置' }}。<a v-if="privacyPolicyUrl" :href="privacyPolicyUrl" target="_blank" rel="noopener noreferrer">查看隐私政策</a></p>
      <el-checkbox v-model="healthConsent" @change="onHealthConsentChange">同意保存和分析我提交的体检报告、症状与历史指标，并向我申请解读的工作人员展示必要数据</el-checkbox>
      <div style="margin-top:10px;"><el-checkbox v-model="aiConsent" :disabled="!healthConsent">单独同意将报告内容、指标及提问发送给 {{ aiProviderName }} 进行识别、解读和问答</el-checkbox></div>
      <p class="muted" style="font-size:12px;line-height:1.6;">不选择外部 AI 时，可使用手动录入、文字型 PDF 本地解析和本地规则；扫描图片识别与 AI 问答不可用。</p>
      <el-button type="primary" :loading="savingConsents" @click="saveConsents">保存选择</el-button>
    </div>

    <div class="card" style="margin-top:16px;">
      <div class="card-title">账号</div>
      <div class="form-row">
        <label>用户名</label>
        <span style="color:var(--ink);font-weight:600;">{{ form.username }}</span>
        <el-tag size="small" type="info" style="margin-left:8px;">注册于 {{ form.created_at }}</el-tag>
      </div>
      <el-divider />
      <div class="card-title">修改密码</div>
      <el-form label-position="top" style="max-width:360px" @submit.prevent="changePassword">
        <el-form-item label="当前密码"><el-input v-model="passwordForm.current" type="password" show-password autocomplete="current-password" /></el-form-item>
        <el-form-item label="新密码（至少 10 位）"><el-input v-model="passwordForm.next" type="password" show-password autocomplete="new-password" /></el-form-item>
        <el-form-item label="确认新密码"><el-input v-model="passwordForm.confirm" type="password" show-password autocomplete="new-password" /></el-form-item>
        <el-button :loading="changingPassword" @click="changePassword">修改并重新登录</el-button>
      </el-form>
      <el-divider />
      <el-button size="small" @click="logout">退出登录</el-button>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, onBeforeUnmount, ref } from 'vue'
import { useRouter } from 'vue-router'
import { auth } from '@/api'
import { clearChatSession } from '@/composables/useChatSession'
import { ElMessage } from 'element-plus'

const router = useRouter()
const loading = ref(true)
const saving = ref(false)
const uploading = ref(false)
const savingConsents = ref(false)
const changingPassword = ref(false)
const passwordForm = ref({ current: '', next: '', confirm: '' })
const healthConsent = ref(false)
const aiConsent = ref(false)
const aiProviderName = ref('当前配置的外部 AI 服务商')
const operatorName = ref('')
const privacyPolicyUrl = ref('')
const onHealthConsentChange = () => { if (!healthConsent.value) aiConsent.value = false }
const fileRef = ref(null)
const form = ref({ username: '', nickname: '', avatar: '', sex: 'unknown', birthday: '', font_scale: 1, created_at: '' })
const fontScale = ref(100)
const presets = ['健', '安', '宁', '和', '康', '悦', '明', '知']

// 字号即时生效：写入根环境变量，预览与全站同步变化
const applyScale = (v) => {
  document.documentElement.style.setProperty('--font-scale', String((v || 100) / 100))
}

const initial = computed(() => (form.value.nickname || form.value.username || 'U').slice(0, 1).toUpperCase())

const load = async () => {
  loading.value = true
  try {
    const p = await auth.profile()
    form.value = p
    healthConsent.value = !!p.health_consent_at
    aiConsent.value = !!p.ai_consent_at
    fontScale.value = Math.round((p.font_scale || 1) * 100)
    applyScale(fontScale.value)
  } catch {
    // 接口拦截器已提示错误。
  } finally {
    loading.value = false
  }
}

const saveConsents = async () => {
  if (savingConsents.value) return
  savingConsents.value = true
  try {
    const result = await auth.updateConsents(healthConsent.value, aiConsent.value)
    healthConsent.value = !!result.health_consent_at
    aiConsent.value = !!result.ai_consent_at
    ElMessage.success('健康信息处理选择已保存')
  } catch { /* 全局接口提示错误 */ }
  finally { savingConsents.value = false }
}

const changePassword = async () => {
  if (changingPassword.value) return
  if (!passwordForm.value.current || passwordForm.value.next.length < 10) {
    ElMessage.warning('请输入当前密码，新密码至少 10 位')
    return
  }
  if (passwordForm.value.next !== passwordForm.value.confirm) {
    ElMessage.warning('两次输入的新密码不一致')
    return
  }
  changingPassword.value = true
  try {
    await auth.changePassword(passwordForm.value.current, passwordForm.value.next)
    passwordForm.value = { current: '', next: '', confirm: '' }
    ElMessage.success('密码已修改，请重新登录')
    logout()
  } catch { /* 全局接口提示错误 */ }
  finally { changingPassword.value = false }
}

const save = async () => {
  if (saving.value) return
  saving.value = true
  try {
    const updated = await auth.updateProfile({
      nickname: form.value.nickname,
      avatar: form.value.avatar,
      sex: form.value.sex,
      birthday: form.value.birthday,
      font_scale: fontScale.value / 100
    })
    form.value = updated
    localStorage.setItem('ha_font_scale', String(fontScale.value / 100))
    ElMessage.success('设置已保存')
  } catch {
    // 接口拦截器已提示错误，保留表单供用户重试。
  } finally {
    saving.value = false
  }
}

const pickFile = () => fileRef.value?.click()

const onFile = async (e) => {
  const file = e.target.files?.[0]
  if (!file) return
  if (file.size > 3 * 1024 * 1024) {
    ElMessage.warning('图片不能超过 3MB')
    e.target.value = ''
    return
  }
  uploading.value = true
  try {
    const res = await auth.uploadAvatar(file)
    form.value.avatar = res.avatar
    await save()
  } catch {
    ElMessage.error('上传失败')
  } finally {
    uploading.value = false
    e.target.value = ''
  }
}

const usePreset = (v) => {
  form.value.avatar = v
  save()
}

const resetScale = () => {
  fontScale.value = 100
  applyScale(100)
  save()
}

const logout = () => {
  clearChatSession()
  localStorage.removeItem('ha_token')
  localStorage.removeItem('ha_user')
  localStorage.removeItem('ha_role')
  localStorage.removeItem('ha_font_scale')
  form.value.font_scale = 1
  applyScale(100)
  router.replace('/login')
}

onMounted(async () => {
  await load()
  try {
    const methods = await auth.methods()
    aiProviderName.value = methods.ai_provider === 'deepseek' ? 'DeepSeek' : methods.ai_provider === 'dashscope' ? '阿里云百炼' : '当前配置的外部 AI 服务商'
    operatorName.value = methods.operator_name || ''
    privacyPolicyUrl.value = methods.privacy_policy_url || ''
  } catch { /* 使用默认文案 */ }
})
onBeforeUnmount(() => {
  // 离开页面时恢复账号里的字号，避免预览未保存的值残留
  applyScale(Math.round((form.value.font_scale || 1) * 100))
})
</script>

<style scoped>
.set-grid { display: grid; grid-template-columns: 1.2fr 1fr; gap: 16px; align-items: start; margin-top: 16px; }

.avatar-block { display: flex; gap: 18px; align-items: flex-start; margin-bottom: 18px; }
.avatar-preview {
  width: 76px; height: 76px; flex: none; border-radius: 22px;
  display: grid; place-items: center; overflow: hidden;
  background: linear-gradient(140deg, var(--brand), var(--accent)); color: #fff;
  font-size: 26px; font-weight: 700; box-shadow: var(--sh-sm);
}
.avatar-preview img { width: 100%; height: 100%; object-fit: cover; }

.preset-row { display: flex; flex-wrap: wrap; gap: 6px; }
.preset {
  width: 30px; height: 30px; border-radius: 9px; display: grid; place-items: center;
  background: #f1f5f9; cursor: pointer; font-size: 15px; border: 1px solid transparent; transition: all .15s ease;
}
.preset:hover { background: var(--brand-soft); }
.preset.active { border-color: var(--brand); background: var(--brand-soft); }
.preset.none { width: auto; padding: 0 8px; font-size: 12px; color: var(--sub); }

.form-row { display: flex; align-items: center; gap: 12px; padding: 9px 0; flex-wrap: wrap; }
.form-row label { width: 68px; flex: none; font-size: 13px; color: var(--sub); }

.font-head { display: flex; align-items: baseline; justify-content: space-between; margin-bottom: 2px; }
.font-head span { font-size: 13px; color: var(--sub); }
.font-head b { font-size: 18px; color: var(--brand); }

.font-preview {
  margin-top: 14px; padding: 14px; border: 1px dashed var(--line); border-radius: var(--r-md); background: #fbfdfe;
}
.pv-title { font-size: 15px; font-weight: 600; color: var(--ink); margin-bottom: 6px; }
.pv-text { font-size: 14px; color: var(--text); line-height: 1.7; }

.save-bar { display: flex; gap: 10px; }

@media (max-width: 1000px) { .set-grid { grid-template-columns: 1fr; } }
</style>
