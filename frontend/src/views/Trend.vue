<template>
  <div>
    <div class="page-title">长期指标趋势跟踪</div>
    <p class="muted">筛查分、慢性病跟踪和生活建议基于本地规则；趋势总结由 AI 辅助生成。每条运动与作息建议均展示对应指标依据。</p>

    <div v-if="loading" class="card"><el-skeleton :rows="8" animated /></div>

    <template v-else-if="points.length">
      <div class="stat-grid">
        <div class="stat">
          <div class="label">当前加权筛查参考分</div>
          <div class="value">{{ current.score }} <span class="unit">/ 100</span></div>
          <div class="delta muted">{{ scoreLabel }}</div>
        </div>
        <div class="stat">
          <div class="label">距上次变化</div>
          <div class="value" :style="{ color: scoreDeltaColor }">{{ scoreDeltaText }}</div>
        </div>
        <div class="stat">
          <div class="label">记录次数</div>
          <div class="value">{{ points.length }}</div>
        </div>
        <div class="stat">
          <div class="label">最近体检</div>
          <div class="value" style="font-size:20px;">{{ current.record_time }}</div>
        </div>
      </div>

      <div class="card" style="margin-top:16px;">
        <div ref="scoreRef" class="chart"></div>
      </div>

      <div class="grid-2" style="margin-top:16px;align-items:start;">
        <div class="card">
          <div class="card-title">整体健康趋势总结</div>
          <div v-if="analysisError" class="muted">{{ analysisError }}</div>
          <div v-else-if="!analysis" class="muted">生成中…</div>
          <div v-else style="line-height:1.8;">{{ analysis.trend }}</div>
        </div>
        <div class="card">
          <div class="card-title">综合影响</div>
          <div v-if="analysisError" class="muted">{{ analysisError }}</div>
          <div v-else-if="!analysis" class="muted">生成中…</div>
          <div v-else style="line-height:1.8;">{{ analysis.impact }}</div>
        </div>
      </div>

      <div class="card" style="margin-top:16px;">
        <div class="card-title">基于体检数据的运动与作息建议</div>
        <p class="muted lifestyle-intro">每条建议都附有对应指标依据。未记录的运动和睡眠习惯不会被系统猜测。</p>
        <div v-if="chronic?.lifestyle" class="lifestyle-grid">
          <section v-for="group in lifestyleGroups" :key="group.key" class="lifestyle-group">
            <h3>{{ group.title }}</h3>
            <article v-for="(item, i) in chronic.lifestyle[group.key] || []" :key="i" class="lifestyle-item">
              <b>{{ item.title }}</b>
              <p>{{ item.text }}</p>
              <small>数据依据：{{ item.reason }}</small>
              <a v-if="item.source?.url" :href="item.source.url" target="_blank" rel="noopener noreferrer">{{ item.source.title }}</a>
            </article>
          </section>
        </div>
        <p v-if="chronic?.lifestyle?.limitations" class="lifestyle-limit">{{ chronic.lifestyle.limitations }}</p>
        <p v-if="chronic?.lifestyle?.basis" class="muted lifestyle-basis">{{ chronic.lifestyle.basis }}</p>
        <div v-if="!chronic?.lifestyle && !chronicLoading" class="muted">{{ chronic?.summary || '当前没有足够的体检数据生成个体化建议。' }}</div>
      </div>

      <section class="card chronic-section" aria-labelledby="chronic-title">
        <div class="chronic-heading">
          <div>
            <div id="chronic-title" class="card-title">慢性病跟踪</div>
            <p class="muted chronic-intro">依据多次报告跟踪血压、血糖、血脂和 BMI；由本地规则生成，来源见各项卡片。</p>
          </div>
          <span v-if="chronic" class="chronic-count">{{ chronic.record_days }} 个体检日期</span>
        </div>
        <el-skeleton v-if="chronicLoading" :rows="4" animated />
        <p v-else-if="chronicError" class="muted">{{ chronicError }}</p>
        <template v-else-if="chronic">
          <p class="chronic-summary">{{ chronic.summary }}</p>
          <p v-if="chronic.unknown_exam_dates" class="chronic-date-note">{{ chronic.unknown_exam_dates }} 份报告未填写实际体检日期，暂按录入日期排序。可在「历史健康档案」中编辑日期后重新查看。</p>
          <div v-if="chronic.supported" class="chronic-grid">
            <article v-for="item in chronic.domains" :key="item.key" class="chronic-card">
              <div class="chronic-card-head">
                <strong>{{ item.name }}</strong>
                <span class="chronic-status" :class="`chronic-status--${item.status}`">{{ statusText[item.status] }}</span>
              </div>
              <p class="chronic-message">{{ item.message }}</p>
              <div v-if="item.metrics.length" class="chronic-metrics">
                <div v-for="metric in item.metrics" :key="metric.key" class="chronic-metric">
                  <div><span>{{ metric.name }}</span><strong>{{ metric.latest }} <small>{{ metric.unit }}</small></strong></div>
                  <small>{{ metric.latest_date }} · {{ metric.count }} 次不同日期 · 较上次{{ metric.direction }}{{ metric.delta === null ? '' : ` ${Math.abs(metric.delta)} ${metric.unit}` }}</small>
                  <small>{{ metric.reference }}</small>
                </div>
              </div>
              <div class="chronic-outlook"><b>趋势预判：</b>{{ item.outlook }}</div>
              <p v-if="item.advice" class="chronic-advice"><b>建议：</b>{{ item.advice }}</p>
              <p class="chronic-note">{{ item.note }}</p>
              <a :href="item.source.url" target="_blank" rel="noopener noreferrer" class="chronic-source">查看依据：{{ item.source.title }} ↗</a>
            </article>
          </div>
          <p v-if="chronic.disclaimer" class="muted chronic-disclaimer">{{ chronic.disclaimer }}</p>
        </template>
      </section>

      <div class="card" style="margin-top:16px;">
        <div class="card-title">各项指标走势</div>
        <div class="grid-2">
          <div v-for="key in seriesKeys" :key="key" style="height:260px;">
            <div :ref="(el) => setChartRef(key, el)" style="width:100%;height:260px;"></div>
          </div>
        </div>
        <div v-if="!seriesKeys.length" class="muted">暂无可用于绘制趋势的结构化指标</div>
      </div>

      <p class="muted" style="margin-top:12px;">趋势总结由 AI 辅助生成；慢性病跟踪和个体建议依据本地规则及已录入数据。所有内容仅作健康科普参考，不能替代执业医师诊断。</p>
    </template>

    <div v-else class="card" style="text-align:center;padding:40px;">
      <p class="muted">暂无体检记录，请先录入体检数据</p>
      <el-button type="primary" @click="$router.push('/entry')">去录入体检</el-button>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import * as echarts from 'echarts'
import { api, auth } from '@/api'

const loading = ref(true)
const points = ref([])
const series = ref({})
const analysis = ref(null)
const analysisError = ref('')
const chronic = ref(null)
const chronicLoading = ref(true)
const chronicError = ref('')
const statusText = { attention: '建议复查', watch: '持续关注', stable: '目前平稳', insufficient: '数据不足' }
const lifestyleGroups = [
  { key: 'activity', title: '运动安排' },
  { key: 'routine', title: '饮食与作息' }
]

const scoreRef = ref(null)
const chartRefs = {}
let scoreChart = null
const metricCharts = {}
const resizeCharts = () => {
  scoreChart?.resize()
  Object.values(metricCharts).forEach((chart) => chart.resize())
}

// 标签也来自后端指标库：新增指标在趋势图上会显示中文名而不是原始 key
const METRIC_LABEL = ref({
  bmi: 'BMI', sbp: '收缩压 mmHg', dbp: '舒张压 mmHg',
  fast_glucose: '空腹血糖 mmol/L', tg: '甘油三酯 mmol/L', non_hdl: '非高密度脂蛋白 mmol/L',
  alt: 'ALT U/L', uric_acid: '尿酸 μmol/L', creatinine: '肌酐 μmol/L'
})

const current = computed(() => points.value[points.value.length - 1] || { score: 0, record_time: '—' })
const prev = computed(() => points.value[points.value.length - 2] || null)
const seriesKeys = computed(() => Object.keys(series.value))

const scoreLabel = computed(() => {
  const s = current.value.score
  if (s >= 85) return '已判读项目总体平稳'
  if (s >= 70) return '部分项目建议关注'
  return '多项项目建议复核'
})
const scoreDeltaText = computed(() => {
  if (!prev.value) return '—'
  const d = current.value.score - prev.value.score
  return d > 0 ? `+${d} 分` : `${d} 分`
})
const scoreDeltaColor = computed(() => {
  if (!prev.value) return '#8a8f98'
  const d = current.value.score - prev.value.score
  return d > 0 ? '#1e7e34' : d < 0 ? '#c0392b' : '#8a8f98'
})

const setChartRef = (key, el) => {
  if (el) chartRefs[key] = el
}

const drawScore = () => {
  if (!scoreRef.value) return
  scoreChart = echarts.init(scoreRef.value)
  scoreChart.setOption({
    title: { text: '加权筛查参考分趋势（满分 100）', textStyle: { fontSize: 15, fontWeight: 600, color: '#0f172a' } },
    tooltip: {
      trigger: 'axis',
      backgroundColor: 'rgba(255,255,255,.96)',
      borderColor: '#e6ebf1',
      textStyle: { color: '#1e293b', fontSize: 13 }
    },
    grid: { left: 46, right: 24, top: 56, bottom: 34 },
    xAxis: {
      type: 'category',
      data: points.value.map((p) => p.record_time),
      axisLine: { lineStyle: { color: '#e6ebf1' } },
      axisLabel: { color: '#64748b' },
      axisTick: { show: false }
    },
    yAxis: {
      type: 'value',
      min: 0,
      max: 108,
      axisLine: { show: false },
      axisLabel: { color: '#64748b' },
      splitLine: { lineStyle: { color: '#f0f4f8' } }
    },
    series: [{
      type: 'line',
      data: points.value.map((p) => p.score),
      smooth: true,
      symbolSize: 9,
      label: { show: true, position: 'top', color: '#0e7490', fontWeight: 600 },
      lineStyle: { color: '#0e7490', width: 3, shadowBlur: 8, shadowColor: 'rgba(14,116,144,.35)' },
      itemStyle: { color: '#0e7490', borderColor: '#fff', borderWidth: 2 },
      areaStyle: {
        color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
          { offset: 0, color: 'rgba(45,212,191,.34)' },
          { offset: 1, color: 'rgba(45,212,191,0)' }
        ])
      },
      markLine: {
        silent: true,
        symbol: 'none',
        label: { fontSize: 11, color: '#64748b' },
        data: [
          { yAxis: 85, lineStyle: { color: '#059669', type: 'dashed' }, label: { formatter: '总体平稳 85' } },
          { yAxis: 70, lineStyle: { color: '#b45309', type: 'dashed' }, label: { formatter: '建议关注 70' } }
        ]
      }
    }]
  })
}

const drawMetrics = () => {
  for (const key of seriesKeys.value) {
    const el = chartRefs[key]
    if (!el) continue
    const chart = echarts.init(el)
    chart.setOption({
      title: { text: METRIC_LABEL.value[key] || key, textStyle: { fontSize: 13, fontWeight: 600, color: '#0f172a' } },
      tooltip: { trigger: 'axis', backgroundColor: 'rgba(255,255,255,.96)', borderColor: '#e6ebf1' },
      grid: { left: 48, right: 18, top: 42, bottom: 28 },
      xAxis: {
        type: 'category',
        data: series.value[key].map((p) => p.t),
        axisLine: { lineStyle: { color: '#e6ebf1' } },
        axisLabel: { color: '#64748b' },
        axisTick: { show: false }
      },
      yAxis: {
        type: 'value',
        scale: true,
        axisLine: { show: false },
        axisLabel: { color: '#64748b' },
        splitLine: { lineStyle: { color: '#f0f4f8' } }
      },
      series: [{
        type: 'line',
        data: series.value[key].map((p) => p.v),
        smooth: true,
        symbolSize: 7,
        itemStyle: { color: '#14b8a6', borderColor: '#fff', borderWidth: 2 },
        lineStyle: { color: '#14b8a6', width: 2 }
      }]
    })
    metricCharts[key] = chart
  }
}

const loadAnalysis = async () => {
  try {
    const res = await api.trendAnalysis()
    analysis.value = res.data
  } catch (e) {
    analysisError.value = 'AI 趋势分析暂不可用；上方得分和下方指标走势图仍可查看。'
  }
}

onMounted(async () => {
  const [catalogResult, trendResult, chronicResult, profileResult] = await Promise.allSettled([
    api.metricCatalog(), api.trend(), api.chronicTrend(), auth.profile()
  ])
  if (catalogResult.status === 'fulfilled') {
    for (const m of catalogResult.value?.metrics || []) {
      METRIC_LABEL.value[m.key] = m.unit ? `${m.name} ${m.unit}` : m.name
    }
  }
  if (trendResult.status === 'fulfilled') {
    points.value = trendResult.value.points || []
    series.value = trendResult.value.series || {}
  }
  if (chronicResult.status === 'fulfilled') chronic.value = chronicResult.value
  else chronicError.value = '慢性病跟踪暂不可用，请稍后刷新重试。'
  chronicLoading.value = false
  loading.value = false
  if (!points.value.length) return
  await nextTick()
  drawScore()
  drawMetrics()
  if (profileResult.status === 'fulfilled' && profileResult.value.ai_consent_at) loadAnalysis()
  else analysisError.value = '如需 AI 趋势分析，请先在个人设置中单独同意外部 AI 处理。'
  window.addEventListener('resize', resizeCharts)
})
onBeforeUnmount(() => {
  window.removeEventListener('resize', resizeCharts)
  scoreChart?.dispose()
  Object.values(metricCharts).forEach((chart) => chart.dispose())
})
</script>

<style scoped>
.chronic-section { margin-top: 16px; }
.chronic-heading, .chronic-card-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; }
.chronic-intro { margin: 4px 0 0; line-height: 1.6; }
.chronic-count { flex: none; color: #0e7490; background: #ecfeff; padding: 5px 10px; border-radius: 16px; font-size: 12px; }
.chronic-summary { margin: 14px 0 18px; line-height: 1.7; color: #334155; }
.chronic-date-note { margin: -8px 0 16px; color: #9a6700; background: #fffbeb; border-radius: 8px; padding: 9px 12px; font-size: 12px; line-height: 1.6; }
.chronic-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }
.chronic-card { border: 1px solid #e2e8f0; border-radius: 12px; padding: 18px; background: #fff; min-width: 0; }
.chronic-card-head strong { font-size: 16px; color: #0f172a; }
.chronic-status { white-space: nowrap; border-radius: 12px; padding: 3px 9px; font-size: 12px; background: #f1f5f9; color: #475569; }
.chronic-status--attention { background: #fef2f2; color: #b91c1c; }
.chronic-status--watch { background: #fffbeb; color: #b45309; }
.chronic-status--stable { background: #ecfdf5; color: #047857; }
.chronic-message { margin: 10px 0; color: #334155; line-height: 1.6; }
.chronic-metrics { display: grid; gap: 8px; margin: 12px 0; }
.chronic-metric { border-radius: 8px; background: #f8fafc; padding: 10px 12px; }
.chronic-metric > div { display: flex; justify-content: space-between; gap: 8px; color: #334155; }
.chronic-metric strong { color: #0f172a; white-space: nowrap; }
.chronic-metric small { font-size: 12px; font-weight: 400; }
.chronic-metric > small { display: block; color: #64748b; line-height: 1.5; margin-top: 4px; }
.chronic-outlook, .chronic-advice { color: #334155; line-height: 1.7; font-size: 13px; margin: 10px 0; }
.chronic-note { font-size: 12px; color: #64748b; line-height: 1.6; margin: 10px 0; }
.chronic-source { color: #0e7490; font-size: 12px; line-height: 1.5; overflow-wrap: anywhere; }
.chronic-disclaimer { font-size: 12px; line-height: 1.7; margin: 14px 0 0; }
.lifestyle-intro, .lifestyle-basis { line-height: 1.6; margin: 5px 0 14px; }
.lifestyle-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }
.lifestyle-group { min-width: 0; }
.lifestyle-group h3 { font-size: 14px; color: #334155; margin: 2px 0 8px; }
.lifestyle-item { border: 1px solid #e2e8f0; background: #fbfdff; border-radius: 10px; padding: 12px 14px; margin-bottom: 9px; }
.lifestyle-item b { color: #0f172a; font-size: 13px; }
.lifestyle-item p { margin: 6px 0; line-height: 1.7; color: #334155; font-size: 13px; }
.lifestyle-item small { display: block; color: #64748b; line-height: 1.6; }
.lifestyle-item a { display: inline-block; margin-top: 6px; color: #0e7490; font-size: 12px; line-height: 1.5; }
.lifestyle-limit { padding: 10px 12px; margin: 8px 0; border-radius: 8px; background: #f8fafc; color: #64748b; font-size: 12px; line-height: 1.7; }
@media (max-width: 760px) { .chronic-grid { grid-template-columns: 1fr; } .chronic-heading { flex-wrap: wrap; } }
@media (max-width: 760px) { .lifestyle-grid { grid-template-columns: 1fr; } }
</style>
