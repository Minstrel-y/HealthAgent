<template>
  <div class="review-page">
    <div class="page-title">医生解读申请</div>
    <p class="muted">选择一份已上传的体检报告，补充想咨询的问题。医生接单并回复后，结果和复查待办会显示在本页。</p>
    <el-alert title="本功能用于报告解读与复查建议。急症或症状明显加重时请及时到医疗机构就诊。" type="info" :closable="false" show-icon />
    <el-alert v-if="!healthConsent" title="提交申请前，请先在个人设置中同意体检数据处理。" type="warning" :closable="false" style="margin-top:10px">
      <template #default><el-button link type="primary" @click="$router.push('/settings')">前往个人设置</el-button></template>
    </el-alert>

    <div class="review-layout">
      <section class="card">
        <div class="card-title">提交申请</div>
        <el-form label-position="top" @submit.prevent="submit">
          <el-form-item label="体检报告">
            <el-select v-model="form.record_id" placeholder="选择需要解读的报告" style="width:100%">
              <el-option v-for="row in records" :key="row.id" :value="row.id"
                         :label="`${row.metrics?._exam_date || row.record_time} · ${row.check_type_name || '体检报告'} (#${row.id})`" />
            </el-select>
          </el-form-item>
          <el-form-item label="目前症状或背景（选填）">
            <el-input v-model.trim="form.symptoms" type="textarea" :rows="3" maxlength="1000" show-word-limit
                      placeholder="例如：最近头晕、已服用的药物、既往病史；无相关情况可留空" />
          </el-form-item>
          <el-form-item label="希望医生解答的问题">
            <el-input v-model.trim="form.question" type="textarea" :rows="4" maxlength="1000" show-word-limit
                      placeholder="至少填写 2 个字，例如：请帮我解读血压和血糖变化" />
          </el-form-item>
          <el-button type="primary" :loading="submitting" :disabled="!records.length || !healthConsent" @click="submit">提交解读申请</el-button>
          <el-button v-if="!records.length" @click="$router.push('/entry')">先上传体检报告</el-button>
        </el-form>
      </section>

      <section class="card">
        <div class="card-title">申请进度与复查待办</div>
        <el-skeleton v-if="loading" :rows="5" animated />
        <el-empty v-else-if="!requests.length" description="暂无解读申请" />
        <div v-for="item in requests" :key="item.id" class="review-item">
          <div class="review-head">
            <strong>报告 #{{ item.record_id }} · {{ item.parsed_data?._exam_date || item.record_time }}</strong>
            <el-tag :type="statusType[item.status] || 'info'" size="small">{{ statusText[item.status] || item.status }}</el-tag>
          </div>
          <div class="muted">申请于 {{ item.created_at }}<span v-if="item.doctor_username"> · 接单医生：{{ item.doctor_username }}</span></div>
          <p><b>咨询问题：</b>{{ item.question }}</p>
          <p v-if="item.symptoms"><b>补充情况：</b>{{ item.symptoms }}</p>
          <div v-if="item.status === 'completed'" class="review-reply">
            <b>{{ item.title || '医生意见' }}</b>
            <p>评估：{{ item.impression }}</p>
            <p>建议：{{ item.advice }}</p>
            <p v-if="item.follow_up">复查说明：{{ item.follow_up }}</p>
            <div v-if="item.followup_exam" class="followup">
              <div><b>复查待办：</b>{{ item.followup_exam }}<span v-if="item.followup_date"> · 建议 {{ item.followup_date }} 前完成</span></div>
              <el-button size="small" :type="item.followup_done ? 'success' : 'primary'" plain
                         @click="markDone(item)">{{ item.followup_done ? '已完成 · 撤销' : '标记已完成' }}</el-button>
            </div>
          </div>
        </div>
      </section>
    </div>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { useRoute } from 'vue-router'
import { api, auth } from '@/api'
import { ElMessage } from 'element-plus'

const records = ref([])
const requests = ref([])
const loading = ref(true)
const submitting = ref(false)
const healthConsent = ref(false)
const form = reactive({ record_id: null, symptoms: '', question: '' })
const route = useRoute()
const statusText = { pending: '等待接单', in_progress: '医生处理中', completed: '已回复' }
const statusType = { pending: 'warning', in_progress: 'primary', completed: 'success' }

async function load() {
  loading.value = true
  try {
    const [recordResult, requestResult, profile] = await Promise.all([api.listRecords(), api.myReviewRequests(), auth.profile()])
    healthConsent.value = !!profile.health_consent_at
    records.value = [...recordResult].reverse()
    requests.value = requestResult.requests || []
    const requestedId = Number(route.query.record_id)
    if (records.value.some(row => row.id === requestedId)) form.record_id = requestedId
    else if (!form.record_id && records.value.length) form.record_id = records.value[0].id
  } catch { /* 全局拦截器提示错误 */ }
  finally { loading.value = false }
}
async function submit() {
  if (submitting.value) return
  if (!form.record_id) { ElMessage.warning('请先选择一份体检报告'); return }
  if (form.question.trim().length < 2) { ElMessage.warning('咨询问题至少填写 2 个字'); return }
  submitting.value = true
  try {
    await api.requestReview({ record_id: form.record_id, symptoms: form.symptoms.trim(), question: form.question.trim() })
    form.symptoms = ''
    form.question = ''
    await load()
    ElMessage.success('申请已提交，医生接单后可在此查看进度')
  } catch { /* 全局拦截器提示错误 */ }
  finally { submitting.value = false }
}
async function markDone(item) {
  try {
    await api.markFollowup(item.id, !item.followup_done)
    item.followup_done = item.followup_done ? 0 : 1
    ElMessage.success(item.followup_done ? '复查待办已完成' : '已恢复为待复查')
  } catch { /* 全局拦截器提示错误 */ }
}
onMounted(load)
</script>

<style scoped>
.review-page > .muted { margin: 6px 0 14px; line-height: 1.7; }
.review-layout { display: grid; grid-template-columns: minmax(280px, .8fr) minmax(0, 1.2fr); gap: 16px; margin-top: 16px; align-items: start; }
.review-layout > .card { margin: 0; }
.review-item { border: 1px solid #e2e8f0; border-radius: 10px; padding: 15px; margin-top: 12px; line-height: 1.7; overflow-wrap: anywhere; }
.review-item p { margin: 7px 0; }
.review-head, .followup { display: flex; justify-content: space-between; align-items: center; gap: 10px; }
.review-head strong { color: #0f172a; }
.review-reply { background: #f8fafc; border-radius: 8px; padding: 12px; margin-top: 12px; }
.followup { border-top: 1px solid #e2e8f0; padding-top: 10px; margin-top: 10px; }
@media (max-width: 800px) { .review-layout { grid-template-columns: 1fr; } .review-head, .followup { flex-wrap: wrap; } }
</style>
