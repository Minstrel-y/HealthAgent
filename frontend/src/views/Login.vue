<template>
  <div class="login-wrap">
    <div class="login-card">
      <div class="login-title">康鉴智航</div>
      <div class="login-sub">健康干预 AI 智能体 · 登录</div>

      <el-tabs v-model="tab" stretch>
        <el-tab-pane label="账号登录" name="account">
          <RoleLoginPanel />
        </el-tab-pane>

        <el-tab-pane v-if="phoneEnabled" label="手机号登录" name="phone">
          <el-form class="phone-form" label-position="top" @submit.prevent="submitPhone">
            <el-form-item label="手机号">
              <el-input v-model.trim="phone" maxlength="11" inputmode="numeric"
                        autocomplete="tel" placeholder="请输入 11 位手机号" />
            </el-form-item>
            <el-form-item label="验证码">
              <div class="code-row">
                <el-input v-model.trim="code" maxlength="6" inputmode="numeric"
                          autocomplete="one-time-code" placeholder="输入后端终端显示的验证码" />
                <el-button :disabled="secondsLeft > 0 || sending" :loading="sending" @click="sendCode">
                  {{ secondsLeft ? `${secondsLeft}s 后重试` : '获取验证码' }}
                </el-button>
              </div>
            </el-form-item>
            <p class="phone-hint">本地演示阶段不发送短信。点击获取后，请在运行后端的终端查看 6 位验证码，有效期 5 分钟。</p>
            <el-button type="primary" native-type="submit" class="phone-submit" :loading="loggingIn">
              手机号登录
            </el-button>
          </el-form>
        </el-tab-pane>
      </el-tabs>

      <p style="text-align:center;color:#8a8f98;font-size:12px;margin-top:18px;line-height:1.7;">
        本系统输出仅为健康科普参考<br />不能替代执业医师诊断
      </p>
    </div>
  </div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { resetRoleCache } from '@/router'
import { auth } from '@/api'
import { ElMessage } from 'element-plus'
import RoleLoginPanel from '@/components/RoleLoginPanel.vue'

const router = useRouter()
const tab = ref('account')
const phoneEnabled = ref(false)
const phone = ref('')
const code = ref('')
const sending = ref(false)
const loggingIn = ref(false)
const secondsLeft = ref(0)
let countdown = null

watch(phone, () => { code.value = '' })

const startCountdown = (seconds) => {
  if (countdown) clearInterval(countdown)
  secondsLeft.value = seconds
  countdown = setInterval(() => {
    secondsLeft.value -= 1
    if (secondsLeft.value <= 0) {
      clearInterval(countdown)
      countdown = null
    }
  }, 1000)
}

const sendCode = async () => {
  if (!/^1[3-9]\d{9}$/.test(phone.value)) {
    ElMessage.warning('请输入有效的 11 位手机号')
    return
  }
  if (sending.value || secondsLeft.value > 0) return
  sending.value = true
  try {
    const result = await auth.sendPhoneCode(phone.value)
    startCountdown(result.retry_after || 60)
    ElMessage.success('验证码已输出到后端终端')
  } catch { /* 全局 API 拦截器已提示错误 */ }
  finally { sending.value = false }
}

const submitPhone = async () => {
  if (!/^1[3-9]\d{9}$/.test(phone.value) || !/^\d{6}$/.test(code.value)) {
    ElMessage.warning('请填写有效的手机号和 6 位验证码')
    return
  }
  if (loggingIn.value) return
  loggingIn.value = true
  try {
    const result = await auth.phoneLogin(phone.value, code.value)
    localStorage.setItem('ha_token', result.access_token)
    localStorage.setItem('ha_user', result.username)
    localStorage.setItem('ha_role', result.role)
    resetRoleCache()
    ElMessage.success('登录成功')
    await router.replace('/overview')
  } catch { /* 全局 API 拦截器已提示错误 */ }
  finally { loggingIn.value = false }
}

onBeforeUnmount(() => { if (countdown) clearInterval(countdown) })
onMounted(async () => {
  try { phoneEnabled.value = !!(await auth.methods()).phone }
  catch { /* 账号密码登录仍可使用 */ }
})
</script>

<style scoped>
.phone-form { padding-top: 14px; }
.code-row { display: flex; gap: 8px; width: 100%; }
.code-row .el-input { flex: 1; min-width: 0; }
.code-row .el-button { flex: none; min-width: 112px; }
.phone-hint { margin: 4px 0 16px; color: var(--sub); font-size: 12px; line-height: 1.65; }
.phone-submit { width: 100%; }
</style>
