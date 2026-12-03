<template>
  <div class="staff-page">
    <div class="staff-head">
      <div>
        <h2>{{ pageTitle }}</h2>
        <p>{{ isAdmin ? '用户与报告管理 · 数据修正 · 审计追踪' : '患者档案 · 报告审阅 · 临床诊断与复查' }}</p>
      </div>
      <el-tag :type="isAdmin ? 'warning' : 'success'" effect="plain">{{ isAdmin ? '管理员' : '医生' }}</el-tag>
    </div>

    <div v-if="loadingProfile" class="card">正在读取账号权限…</div>
    <div v-else-if="!authorized" class="card">当前账号没有访问工作台的权限。</div>
    <template v-else>
      <section v-if="section === 'dashboard'" class="staff-dashboard">
        <div class="card staff-summary"><b>{{ isAdmin ? '账户总览' : '患者总览' }}</b><strong>{{ patients.length }}</strong><small>{{ isAdmin ? '可管理账号' : '可查看患者' }}</small></div>
        <div class="card staff-summary"><b>当前选中</b><strong>{{ records.length }}</strong><small>该账号体检报告数</small></div>
        <div class="card staff-summary"><b>{{ isAdmin ? '数据管理' : '诊断管理' }}</b><strong>{{ isAdmin ? '管理员' : '医生' }}</strong><small>{{ isAdmin ? '只修改数据，不签署诊断' : '只追加诊断，不修改数据' }}</small></div>
      </section>
      <section v-if="section === 'dashboard' && !isAdmin" class="card review-queue">
        <div class="flex-between"><div class="staff-section-title">报告解读申请 · 待处理队列</div><el-button size="small" @click="loadReviewQueue">刷新</el-button></div>
        <div class="review-queue-tools">
          <el-radio-group v-model="reviewStatus" size="small">
            <el-radio-button value="pending">待接单</el-radio-button>
            <el-radio-button value="in_progress">处理中</el-radio-button>
            <el-radio-button value="completed">已回复</el-radio-button>
          </el-radio-group>
          <span class="hint">共 {{ reviewRows.length }} 条</span>
        </div>
        <el-table :data="reviewRows" size="small" stripe max-height="310" v-loading="reviewsLoading">
          <el-table-column label="申请时间" prop="created_at" min-width="155" />
          <el-table-column label="患者 / 报告" min-width="150">
            <template #default="{ row }">{{ row.nickname || row.username }}<div class="hint">#{{ row.record_id }} · {{ row.parsed_data?._exam_date || row.record_time?.slice(0, 10) }}</div></template>
          </el-table-column>
          <el-table-column label="咨询问题" min-width="240" show-overflow-tooltip>
            <template #default="{ row }">{{ row.status === 'pending' ? '接单后可查看' : row.question }}</template>
          </el-table-column>
          <el-table-column label="负责医生" min-width="120"><template #default="{ row }">{{ row.doctor_username || '待接单' }}</template></el-table-column>
          <el-table-column label="操作" width="150" fixed="right">
            <template #default="{ row }">
              <el-button v-if="row.status !== 'pending'" link type="primary" @click="openReview(row)">查看</el-button>
              <el-button v-if="row.status === 'pending'" link type="success" @click="claimReview(row)">接单</el-button>
            </template>
          </el-table-column>
          <template #empty><el-empty description="当前没有该状态的申请" /></template>
        </el-table>
      </section>
      <section v-if="section === 'audit' && isAdmin" class="card" style="margin-bottom:16px">
        <div class="flex-between"><b>管理员操作日志</b><el-button size="small" @click="loadAudit">刷新</el-button></div>
        <el-table :data="auditLogs" size="small" stripe max-height="560">
          <el-table-column prop="created_at" label="时间" min-width="165" />
          <el-table-column prop="actor_username" label="操作人" min-width="110" />
          <el-table-column label="操作类型" min-width="180"><template #default="{ row }">{{ auditActionText(row.action) }}</template></el-table-column>
          <el-table-column prop="target_username" label="目标用户" min-width="120" />
          <el-table-column prop="record_id" label="记录编号" width="100" />
        </el-table>
        <el-empty v-if="!auditLogs.length" description="暂无操作记录" />
      </section>
      <section v-if="section === 'users' && isAdmin" class="card user-management">
        <div class="flex-between user-management-head">
          <div><div class="staff-section-title">用户管理</div><p class="hint">查看账号、调整角色及管理账号数据</p></div>
          <el-button @click="loadManagedUsers">刷新</el-button>
        </div>
        <div class="user-stats">
          <div><span>全部账号</span><strong>{{ userStats.total }}</strong></div>
          <div><span>普通用户</span><strong>{{ userStats.user }}</strong></div>
          <div><span>医生</span><strong>{{ userStats.doctor }}</strong></div>
          <div><span>管理员</span><strong>{{ userStats.admin }}</strong></div>
        </div>
        <div class="user-filters">
          <el-input v-model="userQuery" clearable placeholder="搜索账号、姓名或手机号" @keyup.enter="searchManagedUsers" @clear="searchManagedUsers" />
          <el-select v-model="userRole" placeholder="全部角色" @change="searchManagedUsers">
            <el-option label="全部角色" value="" />
            <el-option label="普通用户" value="user" />
            <el-option label="医生" value="doctor" />
            <el-option label="管理员" value="admin" />
          </el-select>
          <el-button type="primary" @click="searchManagedUsers">查询</el-button>
        </div>
        <el-table v-loading="usersLoading" :data="managedUsers" stripe size="small" style="width:100%">
          <el-table-column label="账号 / 姓名" min-width="160">
            <template #default="{ row }"><strong>{{ row.nickname || row.username }}</strong><div class="hint">{{ row.username }}</div></template>
          </el-table-column>
          <el-table-column label="手机号" min-width="125">
            <template #default="{ row }">{{ maskPhone(row.phone) }}</template>
          </el-table-column>
          <el-table-column label="角色" min-width="125">
            <template #default="{ row }">
              <el-select :model-value="row.role" size="small" :disabled="row.username === accountUsername" @change="changePatientRole(row, $event)">
                <el-option label="普通用户" value="user"/><el-option label="医生" value="doctor"/><el-option label="管理员" value="admin"/>
              </el-select>
            </template>
          </el-table-column>
          <el-table-column prop="record_count" label="报告数" width="85" />
          <el-table-column label="最近报告" min-width="150">
            <template #default="{ row }">{{ row.latest_record_time || '暂无' }}</template>
          </el-table-column>
          <el-table-column prop="created_at" label="注册时间" min-width="155" />
          <el-table-column label="操作" width="150" fixed="right">
            <template #default="{ row }">
              <el-button link type="primary" @click="openUserRecords(row)">查看报告</el-button>
              <el-button link type="danger" :disabled="row.username === accountUsername" @click="removeUser(row)">删除</el-button>
            </template>
          </el-table-column>
          <template #empty><el-empty description="没有匹配的账号" /></template>
        </el-table>
        <el-pagination v-if="userTotal > userPageSize" v-model:current-page="userPage" :page-size="userPageSize"
                       :total="userTotal" layout="prev, pager, next, total" class="user-pagination" @current-change="loadManagedUsers" />
      </section>
      <div v-if="section !== 'audit' && section !== 'users'" class="staff-layout">
      <aside class="card staff-list">
        <div class="staff-section-title">{{ isAdmin ? '全部账号' : '患者列表' }}</div>
        <el-input v-model="keyword" clearable placeholder="搜索账号或姓名" @keyup.enter="loadPatients">
          <template #append><el-button @click="loadPatients">搜索</el-button></template>
        </el-input>
        <el-scrollbar max-height="560px" class="patients-scroll">
          <div v-for="person in patients" :key="person.username" role="button" tabindex="0"
                  class="patient-row" :class="{ picked: selectedUser === person.username }"
                  @click="choosePatient(person.username)" @keydown.enter="choosePatient(person.username)">
            <span class="patient-name">{{ person.nickname || person.username }}</span>
            <small>{{ person.username }} · {{ roleText(person.role) }}</small>
          </div>
          <el-empty v-if="!patients.length" description="没有可查看的患者" :image-size="64" />
        </el-scrollbar>
      </aside>

      <main class="staff-main">
        <section v-if="section !== 'users'" class="card">
          <div class="staff-section-title">{{ selectedUser ? `${selectedUser} · 体检档案` : '请选择左侧患者' }}</div>
          <el-table v-if="selectedUser" :data="records" size="small" stripe
                    highlight-current-row @row-click="selectRecord">
            <el-table-column label="体检日期" min-width="120">
              <template #default="{ row }">{{ row.parsed_data?._exam_date || '未填写' }}</template>
            </el-table-column>
            <el-table-column prop="record_time" label="保存时间" min-width="155" />
            <el-table-column label="检查类型" min-width="130">
              <template #default="{ row }">{{ checkTypeName(row.parsed_data?._check_type) }}</template>
            </el-table-column>
            <el-table-column label="操作" width="88">
              <template #default="{ row }"><el-button link type="primary" @click.stop="selectRecord(row)">查看</el-button></template>
            </el-table-column>
          </el-table>
          <el-empty v-if="selectedUser && !records.length" description="该账号暂无体检记录" :image-size="70" />
          <p v-if="isAdmin && selectedUser && section !== 'users'" class="hint">管理员可修改或删除选中的体检记录；医生无此权限。</p>
        </section>

        <section v-if="section === 'trends' && selectedUser" class="card">
          <div class="staff-section-title">{{ selectedUser }} · 历史指标走势（原始数值）</div>
          <el-select v-model="trendMetric" filterable placeholder="选择指标" style="width:260px;margin-bottom:6px">
            <el-option v-for="item in metricOptions" :key="item.key" :label="item.name" :value="item.key" />
          </el-select>
          <div v-if="trendRows.length" ref="trendChartRef" class="trend-chart"></div>
          <el-empty v-else description="该账号暂无此指标的连续记录，无法绘制趋势" :image-size="70" />
          <el-table v-if="trendRows.length" :data="trendRows" stripe size="small" style="margin-top:12px">
            <el-table-column prop="date" label="记录日期" min-width="175"/>
            <el-table-column prop="value" label="检测结果" min-width="130"/>
          </el-table>
          <p class="hint">历史数据仅供医生参考，不自动给出确诊结论。</p>
        </section>
        <template v-if="selectedRecord && section !== 'users' && section !== 'trends'">
          <section v-if="section !== 'trends'" class="card">
            <div class="flex-between">
              <div class="staff-section-title">体检记录 #{{ selectedRecord.id }} <el-tag size="small" type="info">原始记录</el-tag></div>
              <div v-if="isAdmin && section === 'dashboard'" class="action-group">
                <el-button size="small" @click="openEditor">修改数据</el-button>
                <el-button size="small" plain @click="regenerateReport">重新生成 AI 解读</el-button>
                <el-button size="small" type="danger" plain @click="removeRecord">删除</el-button>
              </div>
            </div>
            <el-table :data="metricRows" size="small" max-height="280" stripe>
              <el-table-column prop="name" label="项目" min-width="150" />
              <el-table-column prop="value" label="结果" min-width="90" />
              <el-table-column prop="unit" label="单位" min-width="110" />
              <el-table-column prop="reference" label="参考范围" min-width="130" />
            </el-table>
            <div v-if="!isAdmin && historyDiffRows.length" class="review-comparison">
              <b>与上一次报告对比</b>
              <el-table :data="historyDiffRows" size="small" stripe max-height="210">
                <el-table-column prop="name" label="指标" min-width="130" />
                <el-table-column prop="previous" label="上次" min-width="90" />
                <el-table-column prop="latest" label="本次" min-width="90" />
                <el-table-column prop="change" label="变化" min-width="100" />
              </el-table>
              <p class="hint">仅比较数值变化；检查日期、测量条件和单位请以原报告为准。</p>
            </div>
            <div v-if="selectedRecord.raw_text" class="report-original">
              <b>原始报告文本</b>
              <el-scrollbar max-height="150px"><pre>{{ selectedRecord.raw_text }}</pre></el-scrollbar>
            </div>
          </section>

          <section v-if="!isAdmin && selectedRecord.report && ['dashboard', 'reports'].includes(section)" class="card ai-review-card">
            <div class="flex-between">
              <div>
                <div class="staff-section-title">AI 评定审核</div>
                <p class="hint">AI 内容仅供参考；请结合原始报告与指标，由医生确认最终意见。</p>
              </div>
              <el-tag :type="aiReviewTagType" effect="plain">{{ aiReviewStatusText }}</el-tag>
            </div>
            <div class="ai-review-source">
              <b>{{ selectedRecord.report.source === 'local_rules' ? '规则评定' : 'AI 评定' }}</b>
              <p>{{ selectedRecord.report.summary || '该报告没有摘要内容。' }}</p>
              <ul v-if="selectedRecord.report.departments?.length">
                <li v-for="(item, index) in selectedRecord.report.departments" :key="index"><b>{{ item.name }}：</b>{{ item.comment }}</li>
              </ul>
            </div>
            <div v-if="selectedRecord.ai_review" class="ai-review-result">
              <div class="hint">最近审核：{{ selectedRecord.ai_review.doctor_username }} · {{ selectedRecord.ai_review.created_at }}</div>
              <p><b>医生结论：</b>{{ selectedRecord.ai_review.conclusion }}</p>
              <p v-if="selectedRecord.ai_review.advice"><b>医生建议：</b>{{ selectedRecord.ai_review.advice }}</p>
              <p v-if="selectedRecord.ai_review.note"><b>审核说明：</b>{{ selectedRecord.ai_review.note }}</p>
            </div>
            <el-collapse v-if="selectedRecord.ai_review_history?.length > 1" class="ai-review-history">
              <el-collapse-item title="审核版本记录">
                <div v-for="item in selectedRecord.ai_review_history" :key="item.id" class="ai-review-history-item">
                  <b>{{ aiReviewDecisionText[item.decision] }}</b>
                  <el-tag size="small" :type="item.status === 'stale' ? 'warning' : 'success'">{{ item.status === 'stale' ? '已过期' : '对应当前报告' }}</el-tag>
                  <span class="hint">{{ item.doctor_username }} · {{ item.created_at }}</span>
                  <p>{{ item.conclusion }}</p>
                </div>
              </el-collapse-item>
            </el-collapse>
            <el-form label-position="top" class="ai-review-form">
              <el-form-item label="审核结果">
                <el-radio-group v-model="aiReviewForm.decision">
                  <el-radio-button value="accepted">认可评定</el-radio-button>
                  <el-radio-button value="revised">修正后确认</el-radio-button>
                  <el-radio-button value="rejected">不采纳评定</el-radio-button>
                </el-radio-group>
              </el-form-item>
              <el-form-item label="医生结论（提交后作为本报告的医生审核意见）">
                <el-input v-model.trim="aiReviewForm.conclusion" type="textarea" :rows="3" maxlength="4000" show-word-limit
                          placeholder="请填写医生确认后的结论；认可 AI 时也需由医生确认表述" />
              </el-form-item>
              <el-form-item label="医生建议（选填）">
                <el-input v-model.trim="aiReviewForm.advice" type="textarea" :rows="2" maxlength="4000" show-word-limit />
              </el-form-item>
              <el-form-item label="审核说明（选填）">
                <el-input v-model.trim="aiReviewForm.note" type="textarea" :rows="2" maxlength="2000" show-word-limit
                          placeholder="可说明修正原因、需要补充的检查或未采纳原因" />
              </el-form-item>
              <el-button type="primary" :loading="savingAIReview" @click="submitAIReview">
                {{ selectedRecord.ai_review ? '提交新审核版本' : '提交审核意见' }}
              </el-button>
            </el-form>
          </section>

          <section v-if="!isAdmin && ['reports', 'dashboard'].includes(section)" class="card">
            <div class="staff-section-title">{{ isAdmin ? '已有医生诊断（只读）' : '医生诊断与复查意见' }}</div>
            <el-alert v-if="!isAdmin" title="此处保存的是人工填写的医生意见，不会更改原始体检指标。开发阶段账号资质未核验。"
                      type="info" :closable="false" show-icon />
            <div v-if="activeReview" class="active-review">
              <div class="flex-between"><b>解读申请 #{{ activeReview.id }}</b><el-tag size="small">{{ reviewStatusText[activeReview.status] }}</el-tag></div>
              <p><b>患者问题：</b>{{ activeReview.question }}</p>
              <p v-if="activeReview.symptoms"><b>症状或背景：</b>{{ activeReview.symptoms }}</p>
              <p v-if="activeReview.status === 'in_progress' && activeReview.doctor_username !== accountUsername" class="hint">此申请已由 {{ activeReview.doctor_username }} 接单。</p>
            </div>
            <el-form v-if="!isAdmin && section === 'dashboard'" label-position="top" class="diagnosis-form" @submit.prevent="saveDiagnosis">
              <el-form-item label="诊断标题"><el-input v-model.trim="diagnosis.title" maxlength="120" show-word-limit /></el-form-item>
              <el-form-item label="临床评估"><el-input v-model.trim="diagnosis.impression" type="textarea" :rows="3" maxlength="4000" show-word-limit /></el-form-item>
              <el-form-item label="处理及健康建议"><el-input v-model.trim="diagnosis.advice" type="textarea" :rows="3" maxlength="4000" show-word-limit /></el-form-item>
              <el-form-item label="复查建议"><el-input v-model.trim="diagnosis.follow_up" type="textarea" :rows="2" maxlength="2000" show-word-limit /></el-form-item>
              <template v-if="activeReview && activeReview.status === 'in_progress' && activeReview.doctor_username === accountUsername">
                <el-form-item label="复查项目（选填）"><el-input v-model.trim="diagnosis.followup_exam" maxlength="200" show-word-limit placeholder="例如：复测空腹血糖与血压" /></el-form-item>
                <el-form-item label="建议复查日期（选填）"><el-date-picker v-model="diagnosis.followup_date" type="date" value-format="YYYY-MM-DD" :disabled-date="isPastDate" placeholder="选择建议日期" style="width:100%" /></el-form-item>
              </template>
              <el-button type="primary" :loading="saving" :disabled="!!activeReview && (activeReview.status !== 'in_progress' || activeReview.doctor_username !== accountUsername)" @click="saveDiagnosis">{{ activeReview ? '回复申请并生成复查待办' : '提交医生意见' }}</el-button>
            </el-form>
            <el-divider />
            <div v-for="item in diagnoses" :key="item.id" class="diagnosis-item">
              <strong>{{ item.title }}</strong>
              <span>{{ item.doctor_username }} · {{ item.created_at }}</span>
              <p>{{ item.impression }}</p>
              <p><b>建议：</b>{{ item.advice }}</p>
              <p v-if="item.follow_up"><b>复查：</b>{{ item.follow_up }}</p>
            </div>
            <el-empty v-if="!diagnoses.length" description="尚未添加医生诊断" :image-size="66" />
          </section>
        </template>
      </main>
    </div>
    </template>

    <el-dialog v-model="editorVisible" title="管理员修改体检数据" width="680px" append-to-body>
      <p class="hint">只调整原始数据；保存后旧 AI 解读会失效，需要手动重新生成。</p>
      <div class="edit-scroll">
        <el-form label-position="top">
          <el-form-item label="性别">
            <el-select v-model="editSex" placeholder="未提供" clearable style="width:100%">
              <el-option value="male" label="男"/><el-option value="female" label="女"/>
            </el-select>
          </el-form-item>
          <el-form-item label="年龄"><el-input-number v-model="editAge" :min="0" :max="129" style="width:100%" /></el-form-item>
          <div class="staff-section-title">结构化数值指标</div>
          <div v-for="(field, index) in editRows" :key="index" class="edit-line">
            <el-select v-model="field.key" filterable placeholder="指标名称">
              <el-option v-for="opt in metricOptions" :key="opt.key" :value="opt.key" :label="opt.name" />
            </el-select>
            <el-input v-model="field.value" placeholder="数值" />
            <el-button type="danger" plain @click="editRows.splice(index,1)">删除</el-button>
          </div>
          <el-button plain @click="editRows.push({ key: '', value: '' })">新增指标</el-button>
          <div class="staff-section-title extra-section">自定义项目</div>
          <div v-for="(field, index) in editCustom" :key="index" class="edit-line">
            <el-input v-model="field.name" placeholder="名称" />
            <el-input v-model="field.value" placeholder="数值" />
            <el-input v-model="field.unit" placeholder="单位" />
            <el-button type="danger" plain @click="editCustom.splice(index,1)">删除</el-button>
          </div>
          <el-button plain @click="editCustom.push({name:'',value:'',unit:'',reference:''})">新增自定义项目</el-button>
          <el-form-item label="原始文本" class="extra-section">
            <el-input v-model="editRaw" type="textarea" :rows="3" />
          </el-form-item>
        </el-form>
      </div>
      <template #footer>
        <el-button @click="editorVisible=false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="saveAdminEdit">保存数据</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import * as echarts from 'echarts'
import { auth, api, staffApi } from '../api/index.js'

const route = useRoute()
const router = useRouter()
const section = computed(() => route.meta.section || 'dashboard')
const pageTitle = computed(() => route.meta.title || '工作台')
const role = ref('user')
const accountUsername = ref('')
const loadingProfile = ref(true)
const authorized = computed(() => ['doctor', 'admin'].includes(role.value) && route.path.startsWith('/' + role.value + '/'))
const isAdmin = computed(() => role.value === 'admin')
const keyword = ref('')
const patients = ref([])
const selectedUser = ref('')
const records = ref([])
const selectedRecord = ref(null)
const diagnoses = ref([])
const catalog = ref([])
const checkTypes = ref({})
const auditLogs = ref([])
const reviewRequests = ref([])
const reviewStatus = ref('pending')
const reviewsLoading = ref(false)
const activeReview = ref(null)
const reviewRows = computed(() => reviewRequests.value.filter(row => row.status === reviewStatus.value))
const reviewStatusText = { pending: '待接单', in_progress: '处理中', completed: '已回复' }
const managedUsers = ref([])
const userStats = ref({ total: 0, user: 0, doctor: 0, admin: 0 })
const userTotal = ref(0)
const userPage = ref(1)
const userPageSize = 20
const userQuery = ref('')
const userRole = ref('')
const usersLoading = ref(false)
const trendMetric = ref('fast_glucose')
const trendChartRef = ref(null)
let trendChart = null
const resizeTrend = () => trendChart?.resize()
const trendRows = computed(() => records.value.slice().reverse().filter(r => typeof r.parsed_data?.[trendMetric.value] === 'number').map(r => ({date: r.record_time, value: r.parsed_data[trendMetric.value]})))
const saving = ref(false)
const savingAIReview = ref(false)
const aiReviewForm = reactive({ decision: '', conclusion: '', advice: '', note: '' })
const aiReviewStatusText = computed(() => {
  const review = selectedRecord.value?.ai_review
  if (!review) return '待医生审核'
  return ({ accepted: '医生已认可', revised: '医生已修正并确认', rejected: '医生未采纳', stale: '审核已过期' })[review.status] || '待医生审核'
})
const aiReviewTagType = computed(() => ({ accepted: 'success', revised: 'success', rejected: 'danger', stale: 'warning' })[selectedRecord.value?.ai_review?.status] || 'warning')
const aiReviewDecisionText = { accepted: '认可评定', revised: '修正后确认', rejected: '不采纳评定' }
const editorVisible = ref(false)
const editRows = ref([])
const editCustom = ref([])
const editRaw = ref('')
const editSex = ref('')
const editAge = ref(null)
const diagnosis = reactive({ title: '', impression: '', advice: '', follow_up: '', followup_exam: '', followup_date: '' })
const isPastDate = (day) => day.getTime() < new Date().setHours(0, 0, 0, 0)
const roleText = (r) => ({ user: '用户', doctor: '医生', admin: '管理员' })[r] || r
const auditActionText = (action) => ({
  'admin.create_record': '新增体检报告', 'admin.update_record': '修正体检报告',
  'admin.delete_record': '删除体检报告', 'admin.delete_user': '删除用户',
  'admin.change_role': '调整账号角色', 'admin.generate_report': '生成 AI 解读',
  'admin.generate_local_report': '生成本地解读',
  'doctor.add_diagnosis': '提交医生意见', 'doctor.claim_review': '医生接单',
  'doctor.complete_review': '回复解读申请', 'demo.seed_review_workflow': '导入演示样例',
  'doctor.ai_review.accepted': '医生认可 AI 评定', 'doctor.ai_review.revised': '医生修正 AI 评定',
  'doctor.ai_review.rejected': '医生不采纳 AI 评定'
})[action] || action
const maskPhone = (phone) => phone ? `${phone.slice(0, 3)}****${phone.slice(-4)}` : '未绑定'
const metricOptions = computed(() => [
  { key: 'height', name: '身高（cm）' }, { key: 'weight', name: '体重（kg）' },
  ...catalog.value.map(x => ({ key: x.key, name: `${x.name}（${x.unit || '无单位'}）` }))
])
const metricName = (key) => metricOptions.value.find(x => x.key === key)?.name?.split('（')[0] || key

function drawTrendChart() {
  const el = trendChartRef.value
  if (!el) return
  if (!trendChart || trendChart.getDom() !== el) {
    trendChart?.dispose()
    trendChart = echarts.init(el)
  }
  const rows = trendRows.value
  if (!rows.length) { trendChart.clear(); return }
  const metric = catalog.value.find(x => x.key === trendMetric.value) || {}
  const low = metric.low
  const high = metric.high
  const markLine = []
  const markArea = []
  if (typeof high === 'number') {
    markLine.push({ yAxis: high, lineStyle: { color: '#b45309', type: 'dashed', width: 1.5 }, label: { formatter: `上限 ${high}`, position: 'insideEndTop', fontSize: 11, color: '#b45309' } })
  }
  if (typeof low === 'number') {
    markLine.push({ yAxis: low, lineStyle: { color: '#b45309', type: 'dashed', width: 1.5 }, label: { formatter: `下限 ${low}`, position: 'insideEndBottom', fontSize: 11, color: '#b45309' } })
  }
  if (typeof low === 'number' && typeof high === 'number') {
    markArea.push([{ yAxis: low, itemStyle: { color: 'rgba(5,150,105,.08)' } }, { yAxis: high, itemStyle: { color: 'rgba(5,150,105,.08)' } }])
  }
  trendChart.setOption({
    title: { text: `${metricName(trendMetric.value)}${metric.unit ? '（' + metric.unit + '）' : ''}`, left: 'center', textStyle: { fontSize: 14, fontWeight: 600, color: '#0f172a' } },
    tooltip: { trigger: 'axis', backgroundColor: 'rgba(255,255,255,.96)', borderColor: '#e6ebf1', textStyle: { color: '#1e293b', fontSize: 13 } },
    grid: { left: 56, right: 26, top: 56, bottom: 36 },
    xAxis: {
      type: 'category', boundaryGap: false,
      data: rows.map(r => r.date.slice(0, 10)),
      axisLine: { lineStyle: { color: '#e6ebf1' } },
      axisLabel: { color: '#64748b' },
      axisTick: { show: false }
    },
    yAxis: {
      type: 'value', scale: true, name: metric.unit || '',
      nameTextStyle: { color: '#64748b' },
      axisLine: { show: false },
      axisLabel: { color: '#64748b' },
      splitLine: { lineStyle: { color: '#f0f4f8' } }
    },
    series: [{
      type: 'line', name: metricName(trendMetric.value),
      data: rows.map(r => r.value), smooth: true,
      symbol: 'circle', symbolSize: 9,
      label: { show: true, position: 'top', color: '#0e7490', fontSize: 12, fontWeight: 600 },
      lineStyle: { color: '#0e7490', width: 3, shadowBlur: 10, shadowColor: 'rgba(14,116,144,.35)' },
      itemStyle: { color: '#0e7490', borderColor: '#fff', borderWidth: 2 },
      areaStyle: { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [{ offset: 0, color: 'rgba(20,184,166,.30)' }, { offset: 1, color: 'rgba(20,184,166,0)' }]) },
      markLine: markLine.length ? { silent: true, symbol: 'none', data: markLine } : undefined,
      markArea: markArea.length ? { silent: true, data: markArea } : undefined
    }]
  }, true)
}
const checkTypeName = (k) => checkTypes.value[k] || k || '未分类'
const metricRows = computed(() => {
  const data = selectedRecord.value?.parsed_data || {}
  const rows = Object.entries(data)
    .filter(([k,v]) => !k.startsWith('_') && !['age','sex'].includes(k) && typeof v === 'number')
    .map(([k,v]) => ({ name: metricName(k), value: v, unit: catalog.value.find(x => x.key === k)?.unit || '', reference: selectedRecord.value?.reference_ranges?.[k] || '原报告未提供参考范围' }))
  return [...rows, ...(data._custom_metrics || []).map(x => ({ name: x.name, value: x.value, unit: x.unit, reference: x.reference || '原报告未提供参考范围' }))]
})
const historyDiffRows = computed(() => {
  if (!selectedRecord.value) return []
  const current = selectedRecord.value.parsed_data || {}
  const previous = records.value.find(row => row.id !== selectedRecord.value.id && row.record_time < selectedRecord.value.record_time)
  if (!previous) return []
  return Object.entries(current)
    .filter(([key, value]) => !key.startsWith('_') && typeof value === 'number' && typeof previous.parsed_data?.[key] === 'number')
    .map(([key, value]) => ({ name: metricName(key), previous: previous.parsed_data[key], latest: value,
      change: `${value - previous.parsed_data[key] > 0 ? '+' : ''}${Math.round((value - previous.parsed_data[key]) * 100) / 100}` }))
})

async function loadReviewQueue() {
  if (isAdmin.value || !authorized.value) return
  reviewsLoading.value = true
  try {
    const result = await staffApi.reviewRequests()
    reviewRequests.value = result.requests || []
    if (activeReview.value) activeReview.value = reviewRequests.value.find(row => row.id === activeReview.value.id) || null
  } catch { /* 全局拦截器提示错误 */ }
  finally { reviewsLoading.value = false }
}
async function openReview(row) {
  await choosePatient(row.username)
  await selectRecord({ id: row.record_id })
  activeReview.value = reviewRequests.value.find(item => item.id === row.id) || row
}
async function claimReview(row) {
  try {
    await staffApi.claimReview(row.id)
    reviewStatus.value = 'in_progress'
    await loadReviewQueue()
    await loadPatients()
    const claimed = reviewRequests.value.find(item => item.id === row.id)
    if (claimed) await openReview(claimed)
    ElMessage.success('已接单，请核对报告后回复')
  } catch { /* 全局拦截器提示错误 */ }
}

async function loadAudit() {
  if (!isAdmin.value) return
  try {
    const result = await staffApi.adminAuditLogs()
    auditLogs.value = result.items || []
  } catch { /* 接口拦截器已提示错误 */ }
}
async function loadPatients() {
  if (!authorized.value) return
  try {
    const result = await staffApi.patients(keyword.value)
    patients.value = result.patients || []
  } catch { /* 接口拦截器已提示错误 */ }
}
async function loadManagedUsers() {
  if (!isAdmin.value) return
  usersLoading.value = true
  try {
    const result = await staffApi.adminUsers({ q: userQuery.value.trim(), role: userRole.value,
      page: userPage.value, page_size: userPageSize })
    managedUsers.value = result.users || []
    userTotal.value = result.total || 0
    userStats.value = result.stats || { total: 0, user: 0, doctor: 0, admin: 0 }
  } catch { /* 接口拦截器已提示错误 */ }
  finally { usersLoading.value = false }
}
function searchManagedUsers() {
  userPage.value = 1
  loadManagedUsers()
}
async function changePatientRole(person, newRole) {
  if (!isAdmin.value || newRole === person.role) return
  try {
    await ElMessageBox.confirm(`确认把 ${person.username} 设为${roleText(newRole)}吗？`, '变更账号权限', { type: 'warning' })
    await staffApi.adminChangeRole(person.username, newRole)
    await Promise.all([loadPatients(), loadManagedUsers()])
    ElMessage.success('账号角色已修改')
  } catch (error) {
    // 取消操作不修改数据库；其他错误由 HTTP 拦截器提示。
  }
}
async function openUserRecords(person) {
  await router.push({ path: '/admin/dashboard', query: { user: person.username } })
  await choosePatient(person.username)
}
async function removeUser(person) {
  if (person.username === accountUsername.value) return
  try {
    const { value } = await ElMessageBox.prompt(
      `删除 ${person.username} 将同时删除其 ${person.record_count} 份体检报告及关联医生意见。请输入账号名确认：`,
      '删除用户', { confirmButtonText: '确认删除', cancelButtonText: '取消', type: 'warning',
        inputValidator: (value) => value === person.username,
        inputErrorMessage: '请输入完整账号名' })
    if (value !== person.username) return
  } catch { return }
  try {
    const result = await staffApi.adminDeleteUser(person.username)
    if (selectedUser.value === person.username) {
      selectedUser.value = ''
      selectedRecord.value = null
      records.value = []
    }
    if (userPage.value > 1 && managedUsers.value.length === 1) userPage.value--
    await Promise.all([loadManagedUsers(), loadPatients()])
    ElMessage.success(`已删除账号及 ${result.deleted_records} 份体检报告`)
  } catch { /* 接口拦截器已提示错误 */ }
}
async function choosePatient(username) {
  selectedUser.value = username
  selectedRecord.value = null
  activeReview.value = null
  diagnoses.value = []
  records.value = []
  try {
    const result = await staffApi.records(username)
    if (selectedUser.value === username) records.value = (result.records || []).slice().reverse()
  } catch { /* 接口拦截器已提示错误 */ }
}
async function selectRecord(record) {
  try {
    const result = await staffApi.record(record.id)
    if (selectedUser.value !== result.username) return
    selectedRecord.value = result
    Object.assign(aiReviewForm, result.ai_review ? {
      decision: result.ai_review.decision,
      conclusion: result.ai_review.conclusion,
      advice: result.ai_review.advice || '',
      note: result.ai_review.note || ''
    } : { decision: '', conclusion: '', advice: '', note: '' })
    activeReview.value = null
    await loadDiagnoses()
  } catch { /* 接口拦截器已提示错误 */ }
}
async function submitAIReview() {
  if (savingAIReview.value || !selectedRecord.value || isAdmin.value) return
  if (!aiReviewForm.decision) { ElMessage.warning('请选择审核结果'); return }
  if (aiReviewForm.conclusion.trim().length < 2) { ElMessage.warning('医生结论至少填写2个字'); return }
  savingAIReview.value = true
  try {
    await staffApi.reviewAIReport(selectedRecord.value.id, {
      decision: aiReviewForm.decision,
      conclusion: aiReviewForm.conclusion.trim(),
      advice: aiReviewForm.advice.trim(),
      note: aiReviewForm.note.trim()
    })
    await selectRecord(selectedRecord.value)
    ElMessage.success('审核意见已保存，用户端可查看审核状态与医生结论')
  } catch { /* 接口拦截器已提示错误 */ }
  finally { savingAIReview.value = false }
}
async function loadDiagnoses() {
  if (!selectedRecord.value) return
  const recordId = selectedRecord.value.id
  const data = await staffApi.diagnoses(recordId)
  if (selectedRecord.value?.id === recordId) diagnoses.value = data.diagnoses || []
}
async function saveDiagnosis() {
  if (saving.value) return
  if (!selectedRecord.value) return
  const required = [
    ['诊断标题', diagnosis.title, 120],
    ['临床评估', diagnosis.impression, 4000],
    ['处理及健康建议', diagnosis.advice, 4000]
  ]
  for (const [name, value, max] of required) {
    const length = value.trim().length
    if (length < 2) { ElMessage.warning(`${name}至少填写 2 个字`); return }
    if (length > max) { ElMessage.warning(`${name}最多填写 ${max} 个字`); return }
  }
  if (diagnosis.follow_up.trim().length > 2000) {
    ElMessage.warning('复查建议最多填写 2000 个字')
    return
  }
  if (activeReview.value && (activeReview.value.status !== 'in_progress' || activeReview.value.doctor_username !== accountUsername.value)) {
    ElMessage.warning('请先接单，或选择自己负责的申请')
    return
  }
  if (activeReview.value && diagnosis.followup_date && !diagnosis.followup_exam.trim()) {
    ElMessage.warning('设置复查日期时请填写复查项目')
    return
  }
  saving.value = true
  try {
    if (activeReview.value) {
      await staffApi.completeReview(activeReview.value.id, { ...diagnosis, followup_date: diagnosis.followup_date || null })
      activeReview.value = null
      await loadReviewQueue()
    } else {
      await staffApi.diagnose(selectedRecord.value.id, {
        title: diagnosis.title, impression: diagnosis.impression, advice: diagnosis.advice, follow_up: diagnosis.follow_up
      })
    }
    Object.assign(diagnosis, { title: '', impression: '', advice: '', follow_up: '', followup_exam: '', followup_date: '' })
    await loadDiagnoses()
    ElMessage.success('医生意见已保存，用户端可查看处理结果')
  } catch { /* 接口拦截器已提示错误 */ }
  finally { saving.value = false }
}
function openEditor() {
  if (!isAdmin.value || !selectedRecord.value) return
  const parsed = selectedRecord.value.parsed_data || {}
  editRows.value = Object.entries(parsed)
    .filter(([k, v]) => typeof v === 'number' && !['age'].includes(k) && !k.startsWith('_'))
    .map(([key, value]) => ({ key, value: String(value) }))
  editCustom.value = (parsed._custom_metrics || []).map(x => ({ ...x }))
  editSex.value = parsed.sex || ''
  editAge.value = parsed.age ?? null
  editRaw.value = selectedRecord.value.raw_text || ''
  editorVisible.value = true
}
async function saveAdminEdit() {
  if (saving.value || !isAdmin.value || !selectedRecord.value) return
  const metrics = {}
  if (editSex.value) metrics.sex = editSex.value
  if (editAge.value != null) metrics.age = editAge.value
  for (const row of editRows.value) {
    if (!row.key || String(row.value).trim() === '') continue
    const n = Number(row.value)
    if (!Number.isFinite(n)) { ElMessage.warning(`${row.key} 不是有效数值`); return }
    if (Object.hasOwn(metrics, row.key)) { ElMessage.warning(`指标 ${row.key} 重复`); return }
    metrics[row.key] = n
  }
  const customRows = editCustom.value.filter(x => String(x.name || '').trim() || String(x.value ?? '').trim())
  if (customRows.some(x => !String(x.name || '').trim() || String(x.value ?? '').trim() === '' || !Number.isFinite(Number(x.value)))) {
    ElMessage.warning('请补全自定义项目名称和有效数值')
    return
  }
  const names = customRows.map(x => x.name.trim().toLowerCase())
  if (new Set(names).size !== names.length) {
    ElMessage.warning('自定义项目名称不能重复')
    return
  }
  if (!Object.keys(metrics).some(key => key !== 'sex' && key !== 'age') && !customRows.length) {
    ElMessage.warning('请至少保留一项检查指标')
    return
  }
  saving.value = true
  try {
    const origin = selectedRecord.value.parsed_data || {}
    const editedRecordId = selectedRecord.value.id
    await staffApi.adminUpdateRecord(editedRecordId, {
      metrics,
      raw_text: editRaw.value,
      check_type: origin._check_type || 'general',
      lab_system: origin._lab_system || null,
      custom_metrics: customRows.map(x => ({ name: x.name.trim(), value: Number(x.value),
        unit: String(x.unit || '').trim(), reference: String(x.reference || '').trim() }))
    })
    editorVisible.value = false
    await choosePatient(selectedUser.value)
    await selectRecord({ id: editedRecordId })
    ElMessage.success('修改成功；旧 AI 解读已清除，请按需重新生成')
  } catch { /* 接口拦截器已提示错误 */ }
  finally { saving.value = false }
}
async function regenerateReport() {
  if (saving.value || !isAdmin.value || !selectedRecord.value) return
  saving.value = true
  try {
    const result = await staffApi.adminRegenerateReport(selectedRecord.value.id)
    await selectRecord({ id: selectedRecord.value.id })
    if (result.report_error) ElMessage.warning(result.report_error)
    else ElMessage.success('已重新生成 AI 解读')
  } catch { /* 接口拦截器已提示错误 */ }
  finally { saving.value = false }
}
async function removeRecord() {
  if (!isAdmin.value || !selectedRecord.value) return
  try {
    await ElMessageBox.confirm('此操作将删除该体检记录及关联医生意见，确认继续？', '管理员删除', { type:'warning' })
  } catch { return }
  try {
    await staffApi.adminDeleteRecord(selectedRecord.value.id)
    await choosePatient(selectedUser.value)
    ElMessage.success('已删除')
  } catch { /* 接口拦截器已提示错误 */ }
}

onMounted(async () => {
  window.addEventListener('resize', resizeTrend)
  try {
    const profile = await auth.profile()
    role.value = profile?.role ?? profile?.profile?.role ?? 'user'
    accountUsername.value = profile?.username ?? profile?.profile?.username ?? ''
    if (!authorized.value) return
    const [metrics, types] = await Promise.all([api.metricCatalog(), api.checkTypes()])
    catalog.value = metrics.metrics || []
    checkTypes.value = Object.fromEntries((types.types || []).map(x => [x.key, x.name]))
    await loadPatients()
    if (!isAdmin.value) await loadReviewQueue()
    if (isAdmin.value && section.value === 'users') await loadManagedUsers()
    if (isAdmin.value && section.value === 'dashboard' && typeof route.query.user === 'string') {
      await choosePatient(route.query.user)
    }
    if (isAdmin.value && section.value === 'audit') await loadAudit()
  } catch (error) {
    ElMessage.error(error?.message || '工作台加载失败')
  } finally { loadingProfile.value = false }
})
onBeforeUnmount(() => {
  window.removeEventListener('resize', resizeTrend)
  trendChart?.dispose()
  trendChart = null
})
watch(section, async (value) => {
  selectedRecord.value = null
  activeReview.value = null
  if (value !== 'trends' && trendChart) { trendChart.dispose(); trendChart = null }
  if (isAdmin.value && value === 'audit') await loadAudit()
  if (isAdmin.value && value === 'users') await loadManagedUsers()
  if (!isAdmin.value && value === 'dashboard') await loadReviewQueue()
})

watch([trendMetric, trendRows, () => section.value, selectedUser], async () => {
  await nextTick()
  drawTrendChart()
})
</script>

<style scoped>
.staff-dashboard { display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px;margin-bottom:16px; }
.review-queue { margin-bottom:16px; }
.review-queue-tools { display:flex;align-items:center;gap:14px;margin:0 0 12px;flex-wrap:wrap; }
.active-review { border:1px solid #a5f3fc;background:#ecfeff;border-radius:10px;padding:14px;margin:14px 0;line-height:1.7; }
.active-review p { margin:6px 0 0; }
.review-comparison { margin-top:18px; }
.ai-review-card { border-color:#bfdbfe; }
.ai-review-source { padding:14px 16px; border-radius:10px; background:#f8fafc; line-height:1.75; }
.ai-review-source p { margin:6px 0; white-space:pre-wrap; }
.ai-review-source ul { margin:6px 0 0; padding-left:20px; }
.ai-review-result { margin:14px 0; padding:12px 14px; border:1px solid #bbf7d0; border-radius:10px; background:#f0fdf4; line-height:1.7; }
.ai-review-result p { margin:6px 0 0; white-space:pre-wrap; }
.ai-review-form { margin-top:16px; }
.ai-review-history { margin-top:12px; }
.ai-review-history-item { padding:10px 0; border-bottom:1px solid #e2e8f0; }
.ai-review-history-item .hint { margin-left:10px; }
.ai-review-history-item p { margin:6px 0 0; white-space:pre-wrap; }
.review-comparison > b { display:block;margin-bottom:8px; }
.review-comparison .hint { margin:8px 0 0; }
.user-management { margin:0; }
.user-management-head .staff-section-title { margin-bottom:4px; }
.user-management-head .hint { margin:0 0 16px; }
.user-stats { display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin:12px 0 18px; }
.user-stats > div { display:flex;flex-direction:column;gap:6px;padding:14px;border:1px solid #e2e8f0;border-radius:10px;background:#f8fafc; }
.user-stats span { font-size:12px;color:#64748b; }
.user-stats strong { font-size:22px;color:#0e7490; }
.user-filters { display:flex;gap:10px;margin-bottom:14px; }
.user-filters .el-input { max-width:320px; }
.user-filters .el-select { width:150px; }
.user-pagination { justify-content:flex-end;margin-top:16px; }
@media(max-width:700px){.user-stats{grid-template-columns:repeat(2,minmax(0,1fr));}.user-filters{flex-wrap:wrap;}}
.staff-summary {display:flex;flex-direction:column;gap:6px;}
.staff-summary strong {font-size:25px;color:var(--brand,#0e7490);}
.staff-summary small {color:var(--sub,#64748b);}
@media(max-width:850px){.staff-dashboard{grid-template-columns:1fr;}}
.staff-page { padding: 8px 0 30px; }
.staff-head { display:flex; justify-content:space-between; align-items:center; margin-bottom:18px; }
.staff-head h2 { margin:0; font-size:24px; }
.staff-head p { margin:4px 0 0; color:var(--sub, #64748b); }
.staff-layout { display:grid; grid-template-columns:260px minmax(0,1fr); gap:16px; }
.staff-list { margin:0; align-self:start; }
.staff-main { min-width:0; display:flex; flex-direction:column; gap:16px; }
.staff-main > .card { margin:0; }
.staff-section-title { font-weight:700; color:var(--ink,#0f172a); margin-bottom:14px; }
.patient-row { display:flex; flex-direction:column; align-items:stretch; width:100%; padding:11px;
               background:transparent; border:0; border-bottom:1px solid #eef2f6; cursor:pointer; text-align:left; border-radius:8px; }
.patient-row:hover,.patient-row.picked { background:#e6f4f6; }
.patient-name { font-size:14px; font-weight:600; }
.patient-row small { font-size:11px; color:#64748b; }
.role-change { width:100%; margin-top:8px; }
.patients-scroll { margin-top:12px; }
.flex-between { display:flex; justify-content:space-between; align-items:center; gap:8px; }
.action-group { display:flex; gap:6px; }
.report-original { margin-top:16px; padding:12px; background:#f8fafc; border-radius:10px; }
.report-original pre { white-space:pre-wrap; word-break:break-word; font-size:12px; margin-bottom:0; }
.diagnosis-form { margin-top:15px; }
.diagnosis-item { border-top:1px solid #edf1f6; padding:13px 0; }
.diagnosis-item span { display:block; font-size:12px; color:#64748b; }
.diagnosis-item p { white-space:pre-wrap; margin:6px 0; }
.hint { color:#64748b; font-size:12px; }
.edit-scroll { max-height:65vh; overflow:auto; }
.trend-chart { width:100%; height:300px; margin-top:8px; }
.edit-line { display:flex; align-items:center; gap:8px; margin-bottom:8px; }
.edit-line :deep(.el-select),.edit-line :deep(.el-input) { flex:1; min-width:0; }
.extra-section { margin-top:18px; }
@media (max-width:950px) { .staff-layout { grid-template-columns:1fr; } }
</style>
