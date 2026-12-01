<template>
  <div class="login-wrap">
    <div class="login-card">
      <div class="login-title">修改初始密码</div>
      <div class="login-sub">首次登录需设置自己的密码（至少 8 位）</div>
      <el-form label-position="top" @submit.prevent="submit">
        <el-form-item label="账号">
          <el-input v-model="username" disabled />
        </el-form-item>
        <el-form-item label="初始密码（管理员告知）">
          <el-input v-model="oldPassword" type="password" show-password autocomplete="current-password" />
        </el-form-item>
        <el-form-item label="新密码（至少 8 位）">
          <el-input v-model="newPassword" type="password" show-password autocomplete="new-password" />
        </el-form-item>
        <el-form-item label="确认新密码">
          <el-input v-model="confirmPassword" type="password" show-password autocomplete="new-password" />
        </el-form-item>
        <el-alert v-if="err" type="error" :closable="false" show-icon :title="err" style="margin-bottom:12px;" />
        <el-button type="primary" native-type="submit" :loading="loading" style="width:100%">确认修改并重新登录</el-button>
      </el-form>
      <p style="text-align:center;margin-top:14px;">
        <el-button link type="primary" @click="logout">退出登录</el-button>
      </p>
    </div>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { auth } from '@/api'
import { ElMessage } from 'element-plus'

const router = useRouter()
const username = ref(localStorage.getItem('ha_user') || '')
const oldPassword = ref('')
const newPassword = ref('')
const confirmPassword = ref('')
const loading = ref(false)
const err = ref('')

async function submit() {
  err.value = ''
  if (!username.value) {
    err.value = '账号信息丢失，请重新登录'
    return
  }
  if (newPassword.value.length < 8) {
    err.value = '新密码至少 8 位'
    return
  }
  if (newPassword.value !== confirmPassword.value) {
    err.value = '两次输入的新密码不一致'
    return
  }
  loading.value = true
  try {
    await auth.changePassword(username.value, oldPassword.value, newPassword.value)
    // 改密成功后旧 token 已失效：清掉本地登录态，跳登录页重新登录
    localStorage.removeItem('ha_token')
    localStorage.removeItem('ha_user')
    localStorage.removeItem('ha_role')
    ElMessage.success('密码修改成功，请用新密码重新登录')
    await router.replace('/login')
  } catch (e) {
    err.value = e?.response?.data?.detail || '修改失败，请检查初始密码'
  } finally {
    loading.value = false
  }
}

function logout() {
  localStorage.removeItem('ha_token')
  localStorage.removeItem('ha_user')
  localStorage.removeItem('ha_role')
  router.replace('/login')
}
</script>
