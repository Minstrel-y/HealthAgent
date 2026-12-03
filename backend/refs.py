"""参考区间与状态判定：适用的成人筛查指标由本地规则计算，不经过大模型。

为什么要本地算：数值判读是确定性逻辑，交给模型会引入幻觉；
模型只负责"解读"和"建议"，不负责"判读"。
"""

import re

METRICS = {
    # --- 基础体格 ---
    "bmi":          {"name": "BMI",           "unit": "kg/m²",  "low": 18.5, "high": 23.99, "warn_high": 27.99,
                     "reference_note": "成人体重筛查界值；不适用于儿童、孕妇等特殊人群。"},
    "sbp":          {"name": "收缩压",         "unit": "mmHg",   "low": 0,   "high": 139,  "warn_high": 179,
                     "reference_note": "单次诊室测量值仅作筛查参考；高血压诊断需规范、非同日重复测量。"},
    "dbp":          {"name": "舒张压",         "unit": "mmHg",   "low": 0,   "high": 89,   "warn_high": 109,
                     "reference_note": "单次诊室测量值仅作筛查参考；高血压诊断需规范、非同日重复测量。"},
    # --- 血糖 ---
    "fast_glucose": {"name": "空腹血糖",       "unit": "mmol/L", "low": 3.9,  "high": 6.09,  "warn_high": 6.99,
                      "reference_note": "空腹血糖升高用于筛查提示，糖尿病诊断需结合症状及复查结果。"},
    "hba1c":        {"name": "糖化血红蛋白",    "unit": "%",      "low": None, "high": None,
                      "requires_lab_range": True,
                      "screening_threshold": 6.5,
                      "reference_note": "达到6.5%为糖尿病诊断标准之一；需标准化检测并结合症状、血糖及医生评估。无典型症状者需改日复查确认；低于该值也不能排除糖尿病。"},
    # --- 血脂 ---
    "tg":           {"name": "甘油三酯 TG",    "unit": "mmol/L", "low": None, "high": None, "requires_lab_range": True},
    "non_hdl":      {"name": "非高密度脂蛋白",  "unit": "mmol/L", "low": None, "high": None, "requires_lab_range": True,
                     "reference_note": "目标值需结合心血管危险分层，按报告参考范围核对。"},
    "tc":           {"name": "总胆固醇 TC",    "unit": "mmol/L", "low": None, "high": None, "requires_lab_range": True},
    "ldl":          {"name": "低密度脂蛋白 LDL", "unit": "mmol/L", "low": None, "high": None, "requires_lab_range": True,
                     "reference_note": "管理目标取决于总体心血管风险，不使用单一目标诊断异常。"},
    "hdl":          {"name": "高密度脂蛋白 HDL", "unit": "mmol/L", "low": None, "high": None, "requires_lab_range": True},
    # --- 肝功能 ---
    "alt":          {"name": "ALT 谷丙转氨酶", "unit": "U/L",    "low": None, "high": None, "requires_lab_range": True},
    "ast":          {"name": "AST 谷草转氨酶", "unit": "U/L",    "low": None, "high": None, "requires_lab_range": True},
    "ggt":          {"name": "GGT 谷氨酰转肽酶", "unit": "U/L",  "low": None, "high": None, "requires_lab_range": True},
    "tbill":        {"name": "总胆红素 TBIL",  "unit": "μmol/L", "low": None, "high": None, "requires_lab_range": True},
    # --- 肾功能 ---
    "uric_acid":    {"name": "尿酸",          "unit": "μmol/L", "low": None,
                      "reference_note": "高尿酸血症界值为通常饮食状态下非同日两次空腹检测：男性>420、女性>360 μmol/L。需结合年龄、复测和医生评估，不凭单次体检结果诊断。"},
    "creatinine":   {"name": "肌酐",          "unit": "μmol/L", "low": None},
    "bun":          {"name": "尿素氮 BUN",     "unit": "mmol/L", "low": None,  "high": None, "requires_lab_range": True},
    # --- 血常规 ---
    "hgb":          {"name": "血红蛋白 HGB",   "unit": "g/L",    "low": None, "high": None},
    "wbc":          {"name": "白细胞 WBC",     "unit": "10^9/L", "low": None,  "high": None, "requires_lab_range": True},
    "plt":          {"name": "血小板 PLT",     "unit": "10^9/L", "low": None,  "high": None, "requires_lab_range": True},
    # --- 内分泌 / 甲状腺 ---
    "tsh":          {"name": "促甲状腺激素 TSH", "unit": "μIU/mL", "low": None, "high": None, "requires_lab_range": True},
}

REFERENCE_SOURCES = [
    {"title": "国家卫健委 WS/T 461—2024《糖化血红蛋白检测指南》", "url": "https://www.nhc.gov.cn/cms-search/downFiles/916e3fa9db544fbcad10cc83f626bd40.pdf"},
    {"title": "国家卫健委糖尿病诊断标准（含 HbA1c 条件）", "url": "https://www.nhc.gov.cn/wjw/c100378/202301/7faed9993c9b45aea158c5335346f282/files/1732844468278_20318.pdf#page=64"},
    {"title": "国家卫健委：高尿酸血症与痛风患者膳食指导 WS/T 560—2017", "url": "https://www.nhc.gov.cn/ewebeditor/uploadfile/2018/06/20180613135747350.pdf"},
    {"title": "国家卫健委办公厅：高血压等慢性病营养和运动指导原则（2024年版）", "url": "https://app.www.gov.cn/govdata/gov/202407/02/516820/article.html"},
    {"title": "国家卫健委：高尿酸血症与痛风患者膳食指导 WS/T 560—2017", "url": "https://www.nhc.gov.cn/ewebeditor/uploadfile/2018/06/20180613135747350.pdf"},
    {"title": "国家卫健委：《中国居民膳食指南（2022）》相关官方解读", "url": "https://www.nhc.gov.cn/wjw/c100378/202301/7faed9993c9b45aea158c5335346f282/files/1732844468193_68545.pdf"},
    {"title": "成人体重判定 WS/T 428—2013（含修改单）", "url": "https://wsbz.nhc.gov.cn/wsbzw/article/11/2025/12/409002819addda80019ae350bf2a0026.html"},
    {"title": "国家卫健委：中国成人高血压筛查与规范测量说明", "url": "https://en.nhc.gov.cn/2020-09/28/c_81774.htm"},
    {"title": "国家卫健委：中国成人糖尿病防治指南相关表格", "url": "https://www.nhc.gov.cn/wjw/c100175/202108/df1789a9ba174678b1979bc14117b58f/files/1645425839055_46009.pdf"},
    {"title": "国家卫健委：临床常用生化检验项目参考区间 WS/T 404 系列", "url": "https://www.nhc.gov.cn/wjw/s9492/201301/8148af78e58a4a2a95ad85affa8ad967.shtml"},
]

# 《医学指标及其建议.xlsx》“补充指标”：19 行中 TBIL 已在指标库，净增 18 项。
# 说明：有些实验室项目需要检测系统/年龄/性别等条件，未满足时仅展示原始值、标记“未判读”。
# 因此“已收录”不代表“可以套一个全国统一参考区间”，也不代表已经具备疾病判读规则。
METRICS.update({
    # 甲状腺：FT3/FT4 参考区间依检测系统，不能给固定通用值
    "ft3": {"name": "游离三碘甲状腺原氨酸 FT3", "unit": "pmol/L", "low": None, "high": None,
            "requires_lab_range": True, "reference_note": "按报告的甲状腺检测系统参考区间判读，不能套用统一范围。"},
    "ft4": {"name": "游离四碘甲状腺素 FT4", "unit": "pmol/L", "low": None, "high": None,
            "requires_lab_range": True, "reference_note": "按报告的甲状腺检测系统参考区间判读；特殊人群需专用区间。"},
    # 肝功能
    "pa": {"name": "前白蛋白 PA", "unit": "mg/L", "low": None, "high": None,
           "reference_note": "18～79 岁；男性 200–430，女性 180–350 mg/L（WS/T 404.9-2026）。"},
    "tp": {"name": "总蛋白 TP", "unit": "g/L", "low": 65, "high": 85},
    "alb": {"name": "白蛋白 ALB", "unit": "g/L", "low": 40, "high": 55},
    "dbil": {"name": "直接胆红素 DBIL", "unit": "μmol/L", "low": None, "high": None,
             "requires_lab_range": True, "reference_note": "检测系统 a 上限 8.0，系统 b/c 上限 4.0 μmol/L，不能混用。"},
    "alp": {"name": "碱性磷酸酶 ALP", "unit": "U/L", "low": None, "high": None,
            "reference_note": "男 45–125；女 20～49 岁 35–100、女 50～79 岁 50–135 U/L。"},
    "tba": {"name": "总胆汁酸 TBA", "unit": "μmol/L", "low": None, "high": None,
            "requires_lab_range": True, "reference_note": "以报告实验室检测方法及空腹参考区间为准。"},
    "che": {"name": "胆碱酯酶 CHE", "unit": "U/L", "low": None, "high": None,
            "requires_lab_range": True, "reference_note": "各检测方法差异较大，以报告实验室区间为准。"},
    "ibil": {"name": "间接胆红素 I-BIL", "unit": "μmol/L", "low": None, "high": None,
             "requires_lab_range": True, "reference_note": "TBIL−DBIL 计算值，不设独立全国统一参考区间。"},
    # 肾功能：按年龄区分
    "beta2_mg": {"name": "β2-微球蛋白 β2-MG", "unit": "mg/L", "low": None, "high": None,
                 "reference_note": "18～59 岁 1.0–2.3；60～79 岁 1.3–3.0 mg/L；妊娠者不适用。"},
    # 心肌功能：LDH 非特异性；肌钙蛋白必须按具体检测系统判读
    "ldh": {"name": "乳酸脱氢酶 LDH", "unit": "U/L", "low": 120, "high": 250,
            "reference_note": "非心肌特异性指标，单次结果不能用于诊断心肌损伤。"},
    "ctnt": {"name": "心肌肌钙蛋白 cTnT", "unit": "ng/L", "low": None, "high": None,
             "requires_lab_range": True, "reference_note": "须按检测平台、性别及第 99 百分位参考上限判读；注意单位 ng/L 与 ng/mL 不同。"},
    # 血常规
    "mcv": {"name": "平均红细胞体积 MCV", "unit": "fL", "low": 82, "high": 100},
    "mchc": {"name": "平均红细胞血红蛋白浓度 MCHC", "unit": "g/L", "low": 316, "high": 354},
    "mch": {"name": "平均红细胞血红蛋白量 MCH", "unit": "pg", "low": 27, "high": 34},
    "hct": {"name": "红细胞压积 HCT", "unit": "L/L", "low": None, "high": None,
            "reference_note": "男性 0.40–0.50；女性 0.35–0.45 L/L；如果报告用 % 请先按单位换算。"},
    "rbc": {"name": "红细胞计数 RBC", "unit": "10^12/L", "low": None, "high": None,
            "reference_note": "男 4.3–5.8；女 3.8–5.1 ×10^12/L；高海拔人群需其他参考依据。"},
})
METRICS["bmi"]["unit"] = "kg/m²"
METRICS["tsh"]["unit"] = "mIU/L"  # 与原 μIU/mL 数值等价；统一沿用表格记法
METRICS["tsh"].update({"low": None, "high": None, "requires_lab_range": True,
                       "reference_note": "不同检测系统的 TSH 参考范围不同；请在录入时选择报告对应的检测系统。"})
# 不在资料中给出无条件统一区间的项目，在未具备必要信息时一律不参与评分。
TSH_SYSTEM_RANGES = {
    "罗氏": (0.75, 5.60), "贝克曼": (0.60, 4.90),
    "雅培": (0.60, 4.40), "西门子": (0.60, 4.80),
    "迈瑞": (0.75, 5.60), "安图": (0.75, 5.60),
    "迈克": (0.60, 5.40), "新产业": (0.60, 5.40),
}

# 性别相关区间。性别或年龄等条件缺失时不作自动判读。
SEX_RANGES = {
    "uric_acid":  {"male": (0, 420), "female": (0, 360)},
    "creatinine": {"male": (57, 97),   "female": (41, 73)},
    "hgb":        {"male": (130, 175), "female": (115, 150)},
    "ggt":        {"male": (10, 60),   "female": (7, 45)},
    "alt":        {"male": (9, 50),    "female": (7, 40)},
    "ast":        {"male": (15, 40),   "female": (13, 35)},
    "tbill":      {"male": (None, 26), "female": (None, 21)},
    "pa":         {"male": (200, 430), "female": (180, 350)},
    "hct":        {"male": (0.40, 0.50), "female": (0.35, 0.45)},
    "rbc":        {"male": (4.3, 5.8), "female": (3.8, 5.1)},
}
# 全国统一且适用条件已知的判读项目；其余项目必须由检验报告提供参考区间。
for _key in ("ft3", "ft4", "dbil", "tba", "che", "ibil"):
    METRICS[_key]["requires_lab_range"] = True
    METRICS[_key]["low"] = None
    METRICS[_key]["high"] = None

# 身体光点：指标 -> 部位锚点（百分比坐标，对应全息人体正面底图）
# 前端不再硬编码坐标，新增指标只要在这里登记就会出现在人体图上
BODY_POINTS = {
    "thyroid":  {"x": 49.5, "y": 17.5, "organ": "甲状腺"},
    "cardio":   {"x": 49.0, "y": 21.5, "organ": "心血管"},
    "lipid":    {"x": 56.5, "y": 24.5, "organ": "血液"},
    "liver":    {"x": 43.0, "y": 32.5, "organ": "肝脏"},
    "pancreas": {"x": 49.5, "y": 34.5, "organ": "胰腺"},
    "kidney_l": {"x": 42.5, "y": 37.5, "organ": "肾脏"},
    "kidney_r": {"x": 57.0, "y": 37.5, "organ": "肾脏"},
    "body":     {"x": 49.5, "y": 42.0, "organ": "整体"},
    "blood":    {"x": 49.5, "y": 46.0, "organ": "造血"},
}

METRIC_ANCHOR = {
    "sbp": "cardio", "dbp": "cardio", "ldh": "cardio", "ctnt": "cardio",
    "tg": "lipid", "non_hdl": "lipid", "tc": "lipid", "ldl": "lipid", "hdl": "lipid",
    "alt": "liver", "ast": "liver", "ggt": "liver", "tbill": "liver",
    "pa": "liver", "tp": "liver", "alb": "liver", "dbil": "liver", "alp": "liver",
    "tba": "liver", "che": "liver", "ibil": "liver",
    "fast_glucose": "pancreas", "hba1c": "pancreas",
    "uric_acid": "kidney_l", "creatinine": "kidney_r", "bun": "kidney_r", "beta2_mg": "kidney_r",
    "hgb": "blood", "wbc": "blood", "plt": "blood",
    "rbc": "blood", "hct": "blood", "mcv": "blood", "mch": "blood", "mchc": "blood",
    "tsh": "thyroid", "ft3": "thyroid", "ft4": "thyroid",
    "bmi": "body",
}

# 检查类型用于录入筛选，不改变原有医学科室及判读规则。
CHECK_TYPES = {
    # 综合分类与既有分类保留，标准表「补充指标」中新增的检查范围与类别在下面对应扩展。
    "general": {"name": "常规体检", "keys": ["bmi", "sbp", "dbp", "fast_glucose", "tg", "tc", "alt", "creatinine"]},
    "all": {"name": "全部已支持指标", "keys": list(METRICS)},
    "blood": {"name": "血常规", "keys": ["hgb", "wbc", "plt", "rbc", "hct", "mcv", "mch", "mchc"]},
    "liver": {"name": "肝功能", "keys": ["alt", "ast", "ggt", "tbill", "pa", "tp", "alb", "dbil", "alp", "tba", "che", "ibil"]},
    "kidney": {"name": "肾功能", "keys": ["uric_acid", "creatinine", "bun", "beta2_mg"]},
    "cardiac": {"name": "心肌功能", "keys": ["ldh", "ctnt"]},
    "lipid": {"name": "血脂检查", "keys": ["tg", "non_hdl", "tc", "ldl", "hdl"]},
    "glucose": {"name": "血糖检查", "keys": ["fast_glucose", "hba1c"]},
    "thyroid": {"name": "甲状腺检查", "keys": ["tsh", "ft3", "ft4"]},
    "endocrine": {"name": "内分泌科检查", "keys": ["fast_glucose", "hba1c", "tsh", "ft3", "ft4", "bmi"]},
    "cardio": {"name": "血压与体格", "keys": ["sbp", "dbp", "bmi"]},
    "other": {"name": "其他检查", "keys": []},
}

# 一份记录在此分组中至多出现一次，避免重复展示与重复计数。
DEPARTMENTS = [
    ("心血管内科", ["sbp", "dbp"]),
    ("心肌功能", ["ldh", "ctnt"]),
    ("内分泌科", ["bmi", "fast_glucose", "hba1c"]),
    ("血脂检查", ["tg", "non_hdl", "tc", "ldl", "hdl"]),
    ("血常规", ["hgb", "wbc", "plt", "rbc", "hct", "mcv", "mch", "mchc"]),
    ("肝功能", ["alt", "ast", "ggt", "tbill", "pa", "tp", "alb", "dbil", "alp", "tba", "che", "ibil"]),
    ("肾功能", ["creatinine", "uric_acid", "bun", "beta2_mg"]),
    ("甲状腺", ["tsh", "ft3", "ft4"]),
]


# 兜底分组：任何已解析但没被上面科室收录的指标都会落到这里，
# 保证"新增体检项目"即使没配置科室也一定会在页面上显示出来
OTHER_DEPT = "其他指标"

STATUS_LABEL = {"normal": "正常", "warning": "临界", "danger": "偏高", "low": "偏低", "none": "未判读"}


def _range_for(key: str, sex: str = "unknown", parsed: dict = None):
    """根据表格的适用条件选择参考区间；条件不足时返回 (None, None)。"""
    meta = METRICS[key]
    parsed = parsed or {}
    age = parsed.get("age")
    lab_range = _parse_lab_reference((parsed.get("_metric_references") or {}).get(key))
    if lab_range is not None:
        return lab_range
    if key == "bmi" and isinstance(age, (int, float)) and age < 18:
        return None, None
    if key == "tsh":
        system = parsed.get("_lab_system")
        return TSH_SYSTEM_RANGES.get(system, (None, None))
    if key == "uric_acid":
        if sex not in ("male", "female") or not isinstance(age, (int, float)) or age < 18:
            return None, None
        return None, SEX_RANGES[key][sex][1]
    if key == "bun":
        if sex not in ("male", "female") or not isinstance(age, (int, float)) or not 20 <= age <= 79:
            return None, None
        return ({"male": (3.1, 8.0), "female": (2.6, 7.5)} if age < 60
                else {"male": (3.6, 9.5), "female": (3.1, 8.8)})[sex]
    if key == "creatinine":
        if sex not in ("male", "female") or not isinstance(age, (int, float)) or not 20 <= age <= 79:
            return None, None
        return ({"male": (57, 97), "female": (41, 73)} if age < 60
                else {"male": (57, 111), "female": (41, 81)})[sex]
    if key == "alp":
        if sex not in ("male", "female") or not isinstance(age, (int, float)) or not 20 <= age <= 79:
            return None, None
        if sex == "male": return (45, 125)
        return (35, 100) if age < 50 else (50, 135)
    if key == "ldh" and (not isinstance(age, (int, float)) or not 20 <= age <= 79):
        return None, None
    if key == "beta2_mg":
        if not isinstance(age, (int, float)) or not 18 <= age <= 79:
            return None, None
        return (1.0, 2.3) if age < 60 else (1.3, 3.0)
    if key == "pa" and (not isinstance(age, (int, float)) or not 18 <= age <= 79):
        return None, None
    if key in SEX_RANGES:
        if sex not in ("male", "female"):
            return None, None
        return SEX_RANGES[key][sex]
    if meta.get("requires_lab_range"):
        return None, None
    return meta.get("low"), meta.get("high")


def _parse_lab_reference(reference):
    """Parse a report range (including one-sided cutoffs) as a comparison boundary."""
    text = str(reference or "").replace("，", ",").strip()
    if not text:
        return None
    numbers = re.findall(r"\d+(?:\.\d+)?", text)
    if len(numbers) >= 2 and re.search(r"(?:~|～|至|到|-|–|—)", text):
        low, high = map(float, numbers[:2])
        return (min(low, high), max(low, high))
    if len(numbers) == 1 and re.search(r"(?:<=|≤|<|不高于|小于)", text):
        return None, float(numbers[0])
    if len(numbers) == 1 and re.search(r"(?:>=|≥|>|不低于|大于)", text):
        return float(numbers[0]), None
    return None


def metric_status(key: str, value: float, sex: str = "unknown", parsed: dict = None) -> str:
    """返回 normal / warning / danger / low / none（资料不支持判读）。"""
    if key not in METRICS or not isinstance(value, (int, float)):
        return "none"
    parsed = parsed or {}
    lab_range = _parse_lab_reference((parsed.get("_metric_references") or {}).get(key))
    if lab_range is not None:
        lo, hi = lab_range
        if lo is not None and value < lo:
            return "low"
        if hi is not None and value > hi:
            return "warning"
        return "normal"
    if key == "hba1c":
        return "warning" if value >= METRICS[key]["screening_threshold"] else "none"
    lo, hi = _range_for(key, sex, parsed)
    if lo is None and hi is None:
        return "none"
    if lo is not None and value < lo:
        if key in ("sbp", "dbp") and value == 0:
            return "none"
        return "low"
    if hi is not None and value > hi:
        if key == "bmi":
            return "warning" if value < 28 else "danger"
        warn_high = METRICS[key].get("warn_high")
        if key in SEX_RANGES:
            return "warning" if value <= hi * 1.15 else "danger"
        if warn_high is not None and warn_high > hi:
            return "warning" if value <= warn_high else "danger"
        return "warning"
    return "normal"


def deviation(key: str, value: float, sex: str = "unknown", parsed: dict = None) -> float:
    """返回 [-1, 1] 的标准化偏差：0 = 正常带中点，正 = 偏高，负 = 偏低。

    前端「健康信号」曲线用：正常项在参考区间内的位置也带来自然起伏，
    避免曲线拉成一条平线；偏高/偏低则形成明显的峰与谷。
    """
    lo, hi = _range_for(key, sex, parsed)
    if lo is None and hi is None:
        return 0.0
    if lo is None or hi is None:
        # 只有单侧或无区间可参考：退回用状态给一个粗略值
        return {"normal": 0.0, "low": -0.4, "warning": 0.55, "danger": 0.85, "none": 0.0}[
            metric_status(key, value, sex, parsed)
        ]
    BAND = 0.5  # 正常带内的最大幅值：让正常项之间也有起伏，同时保持单调连续
    mid = (lo + hi) / 2.0
    half = (hi - lo) / 2.0 or 1.0
    if lo <= value <= hi:
        return round((value - mid) / half * BAND, 3)
    if value > hi:
        warn = METRICS[key].get("warn_high")
        top = warn if warn else hi * 1.3
        span = (top - hi) or hi
        return round(min(1.0, BAND + (1.0 - BAND) * (value - hi) / span), 3)
    # value < lo
    span = (lo - lo * 0.5) or lo
    return round(max(-1.0, -BAND - (1.0 - BAND) * (lo - value) / span), 3)


def anchor_of(key: str):
    """指标对应的身体光点位置，供前端人体图渲染（未登记的返回 None）。"""
    group = METRIC_ANCHOR.get(key)
    if not group:
        return None
    p = BODY_POINTS.get(group)
    if not p:
        return None
    return {"group": group, "organ": p["organ"], "x": p["x"], "y": p["y"]}


# 这些键属于体检人信息，不是指标，不参与分组/计分
NON_METRIC_KEYS = {"sex", "age", "height", "weight", "height_cm", "weight_kg"}


def _custom_reference_status(value, reference):
    """仅比较 OCR/用户录入的数值与同一份报告给出的数值区间，不赋予医学含义。"""
    text = str(reference or "").replace("，", ",").strip()
    numbers = re.findall(r"\d+(?:\.\d+)?", text)
    if len(numbers) >= 2 and re.search(r"(?:~|～|至|到|-|–|—)", text):
        low, high = map(float, numbers[:2])
        if low > high:
            low, high = high, low
        if value < low:
            return "warning", "低于报告范围"
        if value > high:
            return "warning", "高于报告范围"
        return "normal", "在报告范围内"
    if len(numbers) == 1 and re.search(r"(?:<=|≤|<|不高于|小于)", text):
        limit = float(numbers[0])
        return ("warning", "高于报告范围") if value > limit else ("normal", "在报告范围内")
    if len(numbers) == 1 and re.search(r"(?:>=|≥|>|不低于|大于)", text):
        limit = float(numbers[0])
        return ("warning", "低于报告范围") if value < limit else ("normal", "在报告范围内")
    return "none", "未判读"


def _custom_department(items):
    names = " ".join(str(item.get("name", "")) for item in items).lower()
    if any(token in names for token in ("尿", "urine", "sg", "wbcu", "rbcu", "pcast", "uncx")):
        return "尿常规"
    if any(token in names for token in ("便", "粪", "fecal", "stool", "ob")):
        return "粪便常规"
    return OTHER_DEPT


def _item(k: str, v, sex: str, parsed: dict = None) -> dict:
    """单个指标条目；指标库里没登记的项也会保留（标注"未判读"，只显示原始值）。"""
    meta = METRICS.get(k, {})
    known = k in METRICS
    st = metric_status(k, v, sex, parsed) if known else "none"
    low, high = _range_for(k, sex, parsed) if known else (None, None)
    unit = meta.get("unit", "")
    lab_reference = str(((parsed or {}).get("_metric_references") or {}).get(k) or "").strip()
    if lab_reference:
        reference = f"报告参考范围：{lab_reference}"
    elif k == "hba1c":
        reference = "筛查提示界值 ≥6.5%"
    elif k == "uric_acid" and sex in ("male", "female") and isinstance((parsed or {}).get("age"), (int, float)) and (parsed or {}).get("age") >= 18:
        reference = f"复查提示界值 >{420 if sex == 'male' else 360:g} {unit}"
    elif low is not None and high is not None:
        reference = f"{low:g}～{high:g} {unit}".strip()
    elif low is not None:
        reference = f"≥{low:g} {unit}".strip()
    elif high is not None:
        reference = f"≤{high:g} {unit}".strip()
    else:
        reference = ""
    status_label = STATUS_LABEL.get(st, "未判读")
    if k == "hba1c" and not lab_reference:
        status_label = "达到复查界值" if st == "warning" else "低于复查界值" if st == "none" else status_label
    elif k == "uric_acid" and st == "none" and not lab_reference:
        status_label = "需补充适用条件"
    urate_note = ""
    if k == "uric_acid" and st == "none" and not lab_reference:
        missing = []
        if sex not in ("male", "female"):
            missing.append("性别")
        age = (parsed or {}).get("age")
        if not isinstance(age, (int, float)):
            missing.append("年龄")
        elif age < 18:
            missing.append("成人标准不适用")
        urate_note = f"尿酸需按性别和成人标准判读；当前{'、'.join(missing) or '适用条件不足'}，并需非同日复测确认。"
    return {
        "key": k,
        "name": meta.get("name") or k,
        "value": v,
        "unit": meta.get("unit", ""),
        "reference": reference,
        "status": st,
        "status_label": status_label,
        "dev": deviation(k, v, sex, parsed) if known else 0.0,
        "reference_note": meta.get("reference_note", ""),
        "reference_based": bool(lab_reference),
        "judgement_note": ("低于6.5%复查界值；这不等同于正常诊断，也不能排除糖尿病。" if k == "hba1c" and st == "none" else urate_note),
        "auto_judgement": st != "none" or k == "hba1c",
        "anchor": anchor_of(k),
        "known": known,
    }


def build_departments(parsed: dict):
    """返回 [{"name": 科室, "items": [{"key","name","value","unit","status","status_label","anchor"}]}]

    兜底：只要是指标库里登记过、且本次有数值的项目，即使没配科室也会进「其他指标」，不会丢。
    """
    sex = parsed.get("sex", "unknown")
    groups = []
    used = set()
    for dept, keys in DEPARTMENTS:
        items = []
        for k in keys:
            if k in parsed and parsed[k] is not None:
                items.append(_item(k, parsed[k], sex, parsed))
                used.add(k)
        if items:
            groups.append({"name": dept, "items": items})

    rest = [k for k in parsed
            if k not in NON_METRIC_KEYS and k not in used
            and parsed[k] is not None and isinstance(parsed[k], (int, float))]
    other_items = []
    if rest:
        order = {"danger": 0, "warning": 1, "low": 2, "normal": 3}
        rest.sort(key=lambda k: order.get(metric_status(k, parsed[k], sex, parsed) if k in METRICS else "none", 4))
        other_items.extend(_item(k, parsed[k], sex, parsed) for k in rest)

    # 自定义项目按报告所附范围做原值比较；不代表已纳入通用医学判读规则。
    custom_items = []
    for i, custom in enumerate(parsed.get("_custom_metrics") or []):
        if not isinstance(custom, dict) or not isinstance(custom.get("value"), (int, float)):
            continue
        status, status_label = _custom_reference_status(custom["value"], custom.get("reference"))
        custom_items.append({
            "key": f"custom_{i}", "name": custom.get("name", "其他指标"),
            "value": custom["value"], "unit": custom.get("unit", ""),
            "reference": custom.get("reference", ""),
            "status": status, "status_label": status_label, "dev": 0.0,
            "anchor": None, "known": False, "reference_based": status != "none",
        })
    if custom_items:
        groups.append({"name": _custom_department(parsed.get("_custom_metrics") or []), "items": custom_items,
                       "note": "仅比较本次识别值与原报告所附参考范围；该比较不等同于临床判读。"})
    if other_items:
        groups.append({"name": OTHER_DEPT, "items": other_items})
    return groups


def count_abnormal(parsed: dict) -> int:
    sex = parsed.get("sex", "unknown")
    standard = sum(1 for k, v in parsed.items()
               if k in METRICS and isinstance(v, (int, float))
               and metric_status(k, v, sex, parsed) in ("warning", "danger"))
    custom = sum(1 for item in _custom_items(parsed)
                 if item["status"] in ("warning", "danger"))
    return standard + custom


# 本地筛查分：先在指标组内平均，再按组的相对重要性汇总。
# 这不是卫健委发布的临床评分，也不预测发病概率。组权重强调常见可干预风险因子。
SCORE_GROUPS = {
    "cardiometabolic": {"name": "血压与血糖", "weight": 35, "keys": {"sbp", "dbp", "fast_glucose", "hba1c"}},
    "lipids": {"name": "血脂", "weight": 25, "keys": {"tg", "non_hdl", "tc", "ldl", "hdl"}},
    "weight": {"name": "体重", "weight": 15, "keys": {"bmi"}},
    "liver_kidney": {"name": "肝肾功能", "weight": 15, "keys": {"alt", "ast", "ggt", "tbill", "creatinine", "bun", "uric_acid"}},
    "blood": {"name": "血常规", "weight": 10, "keys": {"hgb", "wbc", "plt", "mcv", "mch", "mchc", "hct", "rbc"}},
}
_STATUS_PENALTY = {"normal": 0.0, "low": 0.25, "warning": 0.25, "danger": 0.6}


def health_score(parsed: dict) -> int:
    """官方参考区间驱动的加权筛查参考分（0-100），不是临床诊断或官方评分。"""
    sex = parsed.get("sex", "unknown")
    group_scores = []
    for group in SCORE_GROUPS.values():
        statuses = [metric_status(k, parsed[k], sex, parsed)
                    for k in group["keys"] if k in parsed and isinstance(parsed[k], (int, float))]
        statuses = [s for s in statuses if s in _STATUS_PENALTY]
        if statuses:
            penalty = sum(_STATUS_PENALTY[s] for s in statuses) / len(statuses)
            group_scores.append((group["weight"], penalty))
    custom_statuses = [item["status"] for item in _custom_items(parsed) if item["status"] != "none"]
    if custom_statuses:
        group_scores.append((10, sum(_STATUS_PENALTY[s] for s in custom_statuses) / len(custom_statuses)))
    if not group_scores:
        return 100
    covered_weight = sum(weight for weight, _ in group_scores)
    weighted_penalty = sum(weight * penalty for weight, penalty in group_scores) / covered_weight
    return max(0, min(100, round(100 * (1 - weighted_penalty))))


def score_metadata(parsed: dict) -> dict:
    sex = parsed.get("sex", "unknown")
    covered = []
    for key, value in parsed.items():
        if key in METRICS and isinstance(value, (int, float)) and metric_status(key, value, sex, parsed) != "none":
            covered.append(key)
    custom_covered = [item for item in _custom_items(parsed) if item["status"] != "none"]
    groups = [{"name": data["name"], "weight": data["weight"],
               "included": any(key in covered for key in data["keys"])}
              for data in SCORE_GROUPS.values()]
    if custom_covered:
        groups.append({"name": "报告自带参考范围项目", "weight": 10, "included": True})
    return {"score_type": "本地加权筛查参考分", "scorable_count": len(covered) + len(custom_covered),
            "scorable_metrics": covered + [item["name"] for item in custom_covered], "score_groups": groups,
            "score_note": "仅为便于跟踪的参考性筛查分，不是卫健委发布的临床评分，不用于诊断或预测疾病概率。不同体检项目覆盖度不同，跨次比较需结合所测项目。",
            "score_sources": REFERENCE_SOURCES}


def score_label(score: int) -> str:
    if score >= 85:
        return "已判读项目总体平稳"
    if score >= 70:
        return "部分项目建议关注"
    return "多项项目建议复核"


def scorable_count(parsed: dict) -> int:
    """已有可适用参考区间的指标数量，不含“仅已收录但尚无法判读”的指标。"""
    sex = parsed.get("sex", "unknown")
    standard = sum(1 for k, v in parsed.items() if k in METRICS and isinstance(v, (int, float))
                   and metric_status(k, v, sex, parsed) != "none")
    return standard + sum(1 for item in _custom_items(parsed) if item["status"] != "none")


def _custom_items(parsed):
    result = []
    for custom in parsed.get("_custom_metrics") or []:
        if not isinstance(custom, dict) or not isinstance(custom.get("value"), (int, float)):
            continue
        status, label = _custom_reference_status(custom["value"], custom.get("reference"))
        result.append({**custom, "status": status, "status_label": label,
                       "reference_based": status != "none"})
    return result
