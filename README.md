# 康鉴智航 HealthAgent｜Vue3 + FastAPI 版

面向个人的体检报告 AI 智能体：上传体检报告 / 粘贴原文 / 手动填写，自动解析指标、本地判读、生成健康得分与 AI 解读，并提供趋势跟踪、诱因与关联疾病分析、健康问答。

**核心原则：数值判读全部本地计算，大模型只负责"解读与建议"。** 参考区间、异常判定、健康得分、诱因/关联疾病推断都由确定性规则本地得出，模型不参与判读，杜绝编造数值。

## 技术栈

| 层 | 技术 |
|---|---|
| 前端 | Vue 3 + Vite + Element Plus + ECharts + Pinia + vue-router + axios |
| 后端 | FastAPI + Uvicorn + SQLite + PyJWT |
| 大模型 | 阿里云百炼 DashScope（`qwen-plus → qwen-turbo → qwen-max` 回退；视觉 `qwen3-vl-plus` 等） |

## 目录结构

```
HealthAgent/
├── start_dev.sh              一键启动（后端 8000 + 前端 5173）
├── docs/                     截图与测试产物
├── backend/
│   ├── main.py               FastAPI 入口（同时托管前端构建产物）
│   ├── config.py             配置：密钥、模型候选、路径
│   ├── db.py                 SQLite 数据层（用户 / 记录 / 手机验证码）
│   ├── auth.py               JWT 签发与校验
│   ├── schemas.py            Pydantic 请求 / 响应模型
│   ├── refs.py               参考区间 + 健康得分（本地算）
│   ├── rules.py              诱因 / 关联疾病规则库（本地算）
│   ├── parser.py             体检文本本地解析（降级用）
│   ├── llm.py                大模型层（DeepSeek / DashScope 调用）
│   ├── routers/
│   │   ├── auth_router.py        注册 / 登录 / 手机验证码 / 个人资料 / 头像
│   │   ├── records_router.py     解析 / 记录读写 / 总览 / 趋势
│   │   ├── analysis_router.py    趋势三段分析 / 健康问答
│   │   └── insight_router.py     规则库查询 / 诱因推断
│   ├── requirements.txt
│   ├── .env                 DEEPSEEK_API_KEY / JWT_SECRET（勿提交）
│   ├── health.db            SQLite 数据库（运行后自动生成）
│   └── uploads/avatars/     用户头像（通过 /uploads 访问）
└── frontend/
    ├── index.html
    ├── vite.config.js       /api 代理、构建策略（详见文件注释）
    ├── package.json
    ├── public/models/       2D 人体图 body_render.png、3D 模型 xbot.glb
    └── src/
        ├── main.js  App.vue        应用入口 + 全局外壳（侧栏 / 头像 / 字号）
        ├── api/index.js            axios 封装 + 拦截器（自动带 token）
        ├── router/index.js         路由 + 登录守卫
        ├── styles/main.css         设计系统（CSS 变量、深色主题）
        ├── components/
        │   ├── BodyMap2D.vue       2D 全息人体图（百分比坐标光点）
        │   ├── BodyModel.vue       3D 人体模型（THREE.js，可选）
        │   ├── ChatBox.vue         AI 问答对话组件
        │   └── InsightPanel.vue    诱因 / 关联疾病分析面板
        └── views/
            ├── Login.vue           登录（账号密码 + 手机验证码）
            ├── Overview.vue        报告总览（人体图 + 指标 + AI 报告）
            ├── Entry.vue           录入体检（上传 / 粘贴 / 手动）
            ├── Trend.vue           指标趋势 + 三段分析
            ├── History.vue         历史档案（列表 + 详情）
            ├── Chat.vue            AI 问答页
            └── Settings.vue        个人设置（头像 / 字号 / 性别生日）
```

## 本地演示账号

本地开发库中预置了三个角色的演示账号（密码为开发用弱口令，仅限本地使用，上线前请删除或改密）：

| 角色 | 用户名 | 密码 |
|---|---|---|
| 管理员 | `admin` | `admin123` |
| 医生 | `doctor` | `doctor123` |

普通用户（患者）账号无需预置，直接在登录页注册即可（用户名任意、密码 ≥6 位）。

> 医生 / 管理员默认不开放自主注册。首次需要特权账号时，可在 `backend/.env` 设 `ALLOW_PRIVILEGED_SELF_REGISTER=1` 后通过注册接口创建，再用管理员 `PUT /api/admin/users/{username}/role` 调整角色；演示账号若丢失，可用管理员账号在「用户管理」里改角色，或直接按上述接口重建。

管理员「用户管理」支持按账号、姓名或手机号搜索，按角色筛选，查看账号数量、体检报告数量和最近报告时间。`DELETE /api/admin/users/{username}` 删除账号及其体检记录和关联医生意见；不能删除当前管理员账号，删除操作会写入审计日志。

用户可在「医生解读」或历史档案中针对体检报告提交解读申请，填写症状背景与问题；医生首页的待处理队列支持接单、查看报告及历史指标对比、回复意见和设置复查项目与日期。回复及复查待办会回到用户端，用户可标记待办完成。申请状态由 `review_requests` 表维护，接单和回复写入审计日志。

## 设计原则

- **判读与规则本地算，模型只解读。** `refs.py`（34 项指标参考区间、健康得分、异常统计）与 `rules.py`（21 项指标的诱因、关联疾病、复查建议、生活干预）全部是静态确定性逻辑，响应毫秒级、结果可复现，不烧 token。
- **三源平级录入。** 上传文件 / 粘贴原文 / 手动填写产出同一套 `metrics`，命中任一即可出报告，没做的项目不强填。
- **模型降级兜底。** 文本抽取走模型失败时自动降级本地正则（`parser.py`）；报告生成失败仍保留记录，可事后补生成。
- **指标库驱动。** 录入表单、解析、判读链路跟随 `refs.METRICS` / `rules.RULES` 自动扩展，新增指标无需改前端表单结构。

## 快速开始

### 一键启动（推荐）

```bash
./start_dev.sh                 # 后端 127.0.0.1:8000 + 前端 127.0.0.1:5173
BACKEND_PORT=8123 ./start_dev.sh   # 8000 被占用时换端口，前端代理自动跟随
```

脚本会优先使用项目自带 `backend/.venv`，自动处理 Vite 依赖缓存（本机安全策略会拦截删除操作，改为改名移走）。

### 手动启动后端

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```

接口文档：http://127.0.0.1:8000/docs

`backend/.env` 需配置：

```env
AI_PROVIDER = "deepseek"
DEEPSEEK_API_KEY = "你的 DeepSeek API Key"
JWT_SECRET = "随便一串随机字符串"
```

文字生成与图片识别均使用 DeepSeek `deepseek-flash`。如需恢复原有百炼接入，可将 `AI_PROVIDER` 设为 `dashscope` 并配置 `DASHSCOPE_API_KEY`。

### 手动启动前端（开发模式）

```bash
cd frontend
npm install
npm run dev          # http://127.0.0.1:5173
```

Vite 已把 `/api` 代理到 `http://127.0.0.1:8000`，前后端分开跑时无需处理跨域。

### 构建预览（单端口）

```bash
cd frontend && npm run build        # 产出 frontend/dist
cd ../backend && uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}
```

构建产物存在时 FastAPI 直接托管 SPA。上述命令仅用于构建预览，不代表已经具备公网发布条件。正式部署前请执行 [上线验收清单](docs/PRODUCTION_READINESS.md)。

## 手机号验证码登录

手机号登录当前为本地演示：点击“获取验证码”后，验证码只输出到运行后端的终端，不调用短信平台。验证码 5 分钟有效，60 秒内不能重复发送；验证成功后首次创建普通用户账号。

`APP_ENV=production` 时该功能自动关闭，直到接入正式短信服务并完成端到端验证。

## 接口一览

### 认证 / 用户（`/api/auth`）

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/auth/register` | 注册并返回 token |
| POST | `/auth/login` | 登录并返回 token |
| POST | `/auth/phone/send-code` | 生成验证码并输出到后端终端 |
| POST | `/auth/phone/login` | 验证手机号与验证码并返回 token |
| GET | `/auth/me` | 当前用户（含资料） |
| GET | `/auth/profile` | 个人资料 |
| PUT | `/auth/profile` | 更新资料（昵称 / 性别 / 生日 / 字号） |
| POST | `/auth/avatar` | 上传头像（≤3MB 图片） |

### 记录 / 解析 / 总览（`/api`）

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/parse/text` | 粘贴体检原文 → 指标（模型优先，降级本地正则） |
| POST | `/parse/file` | 上传图片 / PDF → 指标（视觉模型 OCR） |
| POST | `/records` | 保存记录并生成 AI 报告 |
| GET | `/records` | 记录列表（含得分 / 风险等级） |
| GET | `/records/{id}` | 单条记录详情 |
| POST | `/records/{id}/report` | 补生成 AI 解读 |
| PUT | `/records/{id}` | 修改指标并重新生成解读 |
| DELETE | `/records/{id}` | 删除记录 |
| GET | `/overview` | 总览：指标 + 判读 + 得分 + 报告 + 对比上次 |
| GET | `/trend` | 得分与各指标序列（纯本地） |
| GET | `/trend/chronic` | 成人慢性病相关指标跟踪：血压、空腹血糖、血脂、BMI（纯本地，含卫健委来源） |

录入或编辑记录时可填写 `exam_date`（`YYYY-MM-DD`），慢性病跟踪优先按实际体检日期排序。未填写时使用录入日期，并在页面提示；缺少实际体检日期时不生成趋势预判。预判仅在同一指标至少有 3 个不同体检日期且跨度不少于 30 天时显示方向，不计算患病概率，也不作为疾病诊断。

### 分析 / 规则（`/api`）

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/trend/analysis` | 趋势三段分析（走模型） |
| POST | `/chat` | 健康问答（结合最近报告，可指定记录） |
| GET | `/rules/metrics` | 指标库清单（名称 / 单位 / 参考区间） |
| GET | `/rules/{key}` | 某指标完整规则（诱因 / 关联疾病 / 复查 / 干预） |
| GET | `/rules/insights/latest` | 最近记录的诱因推断与交叉结论（纯本地） |

### 系统

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 健康检查（返回 key 配置 / 前端构建状态） |

## 常见启动问题

| 现象 | 原因 | 处理 |
|---|---|---|
| 前端页面打不开 / 502 | Vite 依赖缓存损坏 | 重启 `npm run dev`（`start_dev.sh` 已自动改名移走旧缓存） |
| 页面空白，控制台报 three 加载失败 | `three` 预构建异常 | `vite.config.js` 已 `optimizeDeps.exclude: ['three']` 走原生 ESM |
| 后端启动报 `disk I/O error` | 数据库目录不可写 | 确认 `backend/` 有写权限 |
| `npm run build` 报 `operation not permitted` | 本机安全策略拦截 esbuild 临时文件 | `vite.config.js` 已关 minify、`emptyOutDir: false` 兜底 |
| 8000 端口被占用 | 已有服务 | `BACKEND_PORT=8123 ./start_dev.sh` |
| 手机登录收不到短信 | 当前为本地演示，尚未接入短信平台 | 在运行后端的终端查看验证码 |

> ⚠️ 部署上线时 `.env` 会随包上传，公开前请确认 Key 已替换为专用子账号密钥。
