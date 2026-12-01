<template>
  <section class="role-auth" aria-label="账号登录与注册">
    <el-tabs v-model="mode" stretch class="mode-tabs">
      <el-tab-pane label="登录" name="login" />
      <el-tab-pane label="注册" name="register" />
    </el-tabs>
    <el-form label-position="top" @submit.prevent="submit">
      <el-form-item label="账号">
        <el-input v-model.trim="username" autocomplete="username" placeholder="输入账号" />
      </el-form-item>
      <el-form-item label="密码">
        <el-input v-model="password" type="password" show-password
                  :autocomplete="mode === 'register' ? 'new-password' : 'current-password'"
                  placeholder="输入密码" />
      </el-form-item>
      <el-button type="primary" native-type="submit" :loading="loading" class="submit-btn">
        {{ mode === 'login' ? '登录' : '注册并登录' }}
      </el-button>
    </el-form>
  </section>
</template>

<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { homeForRole } from '@/router'
import { ElMessage } from 'element-plus'
import { auth } from '../api/index.js'

const router = useRouter()
const mode = ref('login')
const username = ref('')
const password = ref('')
const loading = ref(false)

async function submit() {
  if (!username.value || !password.value) {
    ElMessage.warning('请输入账号和密码')
    return
  }
  if (mode.value === 'register' && password.value.length < 6) {
    ElMessage.warning('密码至少 6 位')
    return
  }
  loading.value = true
  try {
    // 注册固定为普通用户角色；登录不再传角色，后端按账号识别。
    if (mode.value === 'register') {
      await auth.register(username.value, password.value)
    }
    const data = await auth.login(username.value, password.value)
    const token = data?.access_token
    if (!token) throw new Error('登录接口没有返回 access_token')
    localStorage.setItem('ha_token', token)
    localStorage.setItem('ha_user', username.value)

    // 权限以服务端为准：取 profile 拿真实角色和强制改密标志。
    const profile = await auth.profile()
    const serverRole = profile?.role ?? profile?.profile?.role ?? 'user'
    localStorage.setItem('ha_role', serverRole)

    if (profile?.must_change_password) {
      ElMessage.info('首次登录请先修改初始密码')
      await router.replace('/change-password')
      return
    }
    ElMessage.success(mode.value === 'register' ? '注册成功' : '登录成功')
    await router.replace(homeForRole(serverRole))
  } catch (error) {
    ElMessage.error(error?.message || (mode.value === 'register' ? '注册失败' : '登录失败'))
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.role-auth { width: 100%; }
.mode-tabs { margin-bottom: 4px; }
.submit-btn { width: 100%; margin-top: 6px; }
</style>
