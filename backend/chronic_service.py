"""基于历次体检的成人慢性病相关指标跟踪，不作疾病诊断。"""

from datetime import datetime
import math

import refs


SOURCES = {
    "uric_acid": {"title": "国家卫健委：高尿酸血症与痛风患者膳食指导 WS/T 560—2017", "url": "https://www.nhc.gov.cn/ewebeditor/uploadfile/2018/06/20180613135747350.pdf"},
    "blood_pressure": {"title": "国家卫健委《中国公民健康素养——基本知识与技能释义》", "url": "https://www.nhc.gov.cn/xcs/c100123/202404/c30d31cb877749ce94ce23d2c55ad973/files/1733220375762_77083.pdf#page=12"},
    "glucose": {"title": "国家卫健委《糖尿病筛查和诊断》附录5", "url": "https://www.nhc.gov.cn/wjw/c100378/202301/7faed9993c9b45aea158c5335346f282/files/1732844468278_20318.pdf#page=64"},
    "lipid": {"title": "国家卫健委《成人高脂血症食养指南（2023年版）》", "url": "https://www.nhc.gov.cn/sps/c100088/202301/f01895a06c5349ef999f25da833c166d/files/1732844468018_41219.pdf#page=45"},
    "weight": {"title": "国家卫健委《肥胖症诊疗指南（2024年版）》", "url": "https://www.nhc.gov.cn/cms-search/downFiles/c171fa2416864a21b69278fd04a33f21.pdf#page=5"},
}

LIFESTYLE_SOURCES = [
    {"title": "国家卫健委：高血压等慢性病营养和运动指导原则（2024年版）", "url": "https://app.www.gov.cn/govdata/gov/202407/02/516820/article.html"},
    {"title": "国家卫健委：《中国公民健康素养——基本知识与技能释义》（2024）", "url": "https://www.nhc.gov.cn/xcs/c100123/202404/c30d31cb877749ce94ce23d2c55ad973/files/1733220375762_77083.pdf"},
]
DISEASE_GUIDES = {
    "blood_pressure": {"title": "国家卫健委《高血压营养和运动指导原则（2024年版）》", "url": "https://www.nhc.gov.cn/cms-search/downFiles/35d02ddbd7194c7dba3d2830a9c6843e.pdf"},
    "glucose": {"title": "国家卫健委《高血糖症营养和运动指导原则（2024年版）》", "url": "https://www.gov.cn/zhengce/zhengceku/202407/P020240701700334584645.pdf"},
    "lipid": {"title": "国家卫健委《高脂血症营养和运动指导原则（2024年版）》", "url": "https://www.gov.cn/zhengce/zhengceku/202407/P020240701700335300797.pdf"},
    "weight": {"title": "国家卫健委《成人肥胖食养指南（2024年版）》", "url": "https://www.nhc.gov.cn/cms-search/downFiles/c171fa2416864a21b69278fd04a33f21.pdf"},
}

DOMAINS = (
    {"key": "blood_pressure", "name": "血压跟踪", "metrics": (
        ("sbp", "收缩压", "mmHg", 120, 140, False, 5),
        ("dbp", "舒张压", "mmHg", 80, 90, False, 3)),
     "advice": "按规范在安静状态下复测血压并记录；若多次偏高，请到全科或心内科评估。日常减少高盐食品，成人食盐摄入以每日不超过5克为健康教育目标，并逐步保持规律活动。",
     "note": "高血压诊断需规范测量；未服药者通常需在不同日测量3次。"},
    {"key": "glucose", "name": "血糖跟踪", "metrics": (
        ("fast_glucose", "空腹血糖", "mmol/L", 6.1, 7.0, False, .3),),
     "advice": "确认采血前至少空腹8小时；建议到全科或内分泌科复查静脉空腹血糖，必要时由医生安排进一步检查。",
     "note": "仅将明确标注的空腹血糖用于界值比较；无典型症状时，达到诊断界值仍需改日复查确认。"},
    {"key": "lipid", "name": "血脂跟踪", "metrics": (
        ("ldl", "低密度脂蛋白", "mmol/L", 3.4, 4.1, False, .2),
        ("tc", "总胆固醇", "mmol/L", 5.2, 6.2, False, .2),
        ("tg", "甘油三酯", "mmol/L", 1.7, 2.3, False, .2),
        ("hdl", "高密度脂蛋白", "mmol/L", 1.0, 1.0, True, .1)),
     "advice": "减少含糖饮料、油炸食品和高饱和脂肪食物，增加蔬菜、豆类及全谷物并保持规律活动；持续异常时到全科或心内科评估个体化血脂目标。",
     "note": "表中界值用于一般人群初步观察，已有心血管病等人群的 LDL 目标需个体化。"},
    {"key": "weight", "name": "体重与 BMI 跟踪", "metrics": (
        ("bmi", "BMI", "kg/m²", 24, 28, False, .5),),
     "advice": "结合腰围、饮食和活动情况管理体重；如果 BMI 持续升高，可向医生或营养师咨询。",
     "note": "BMI 只用于成人体重分层，不能单独评价体脂或全部健康风险。"},
    {"key": "uric_acid", "name": "尿酸跟踪", "metrics": (
        ("uric_acid", "尿酸", "μmol/L", 0, 0, False, 15, {"male": 420, "female": 360}),),
     "advice": "减少酒精和含糖饮料，限制动物内脏及浓肉汤；避免快速减重。饮水量需结合心肾功能和医生建议调整。",
     "note": "WS/T 560—2017 高尿酸血症界值为通常饮食状态下非同日2次空腹检测：男性>420、女性>360 μmol/L；跟踪值仅作复测提示，不据单次值诊断。"},
)


def _date(value):
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).date()
    except (TypeError, ValueError):
        return None


def _record_day(record):
    return _date((record.get("parsed_data") or {}).get("_exam_date")) or _date(record.get("record_time"))


def build_personalized_lifestyle(records):
    """Generate evidence-linked lifestyle guidance from the user's latest valid measurements.

    Exercise/sleep routines are not inferred from lab values; the response explicitly identifies
    when the record lacks those self-reported data.
    """
    ordered = sorted(records, key=lambda r: (_record_day(r) or datetime.min.date(), r.get("record_time") or ""))
    if not ordered:
        return {"activity": [], "routine": [], "limitations": "暂无体检数据，无法生成个体建议。", "sources": LIFESTYLE_SOURCES}

    def latest(key):
        for record in reversed(ordered):
            parsed = record.get("parsed_data") or {}
            value = parsed.get(key)
            if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
                return value, parsed, _record_day(record)
        return None, {}, None

    def change_note(key, current):
        observations = _observations(ordered, key)
        if len(observations) < 2:
            return ""
        previous_day, previous_value = observations[-2]
        delta = round(float(current) - previous_value, 2)
        if delta == 0:
            return f"不同日期的最近两次结果均为{current:g}。"
        direction = "上升" if delta > 0 else "下降"
        return f"较上一体检日期（{previous_day.isoformat()}，{previous_value:g}）{direction}{abs(delta):g}。"

    activity, routine, evidence = [], [], []
    bmi, bmi_data, _ = latest("bmi")
    sbp, bp_data, _ = latest("sbp")
    dbp, _, _ = latest("dbp")
    glucose, glucose_data, _ = latest("fast_glucose")
    tg, tg_data, _ = latest("tg")
    urate, urate_data, _ = latest("uric_acid")
    hgb, hgb_data, _ = latest("hgb")
    hba1c, _, _ = latest("hba1c")

    def add(target, title, text, reason, source=LIFESTYLE_SOURCES[0]):
        target.append({"title": title, "text": text, "reason": reason, "source": source})
        evidence.append(reason)

    # An implausible value or a substantially low HGB should be verified before exercise advice.
    if hgb is not None and (hgb < 30 or hgb > 250):
        add(activity, "先核对血红蛋白结果",
            "本次记录的 HGB 数值与常见 g/L 记录量级不符，可能是识别、录入或单位问题。核对原报告前，不根据此值制定运动强度；若原报告确认明显偏低或伴乏力、心慌、气促，应先咨询医生。",
            f"最近一次 HGB={hgb:g} g/L，属于需要核对的数值。", source=None)
        add(routine, "先确认单位和项目行",
            "请对照原报告确认这是 HGB 而非 HbA1c、并核实单位后再分析贫血相关生活方式；不要仅凭识别值自行补铁。",
            f"系统记录 HGB={hgb:g} g/L；数值尚未核实。", source=None)
    elif hgb is not None and refs.metric_status("hgb", hgb, hgb_data.get("sex", "unknown"), hgb_data) in ("low", "danger"):
        add(activity, "运动强度先以症状和复核为准",
            "血红蛋白低于当前适用参考范围时，先核对原报告并咨询医生是否适合增加运动；如有明显乏力、心慌或气促，暂停加量并及时就医。",
            f"最近一次 HGB={hgb:g} g/L，系统参考范围对照为偏低。")

    if bmi is not None:
        if bmi >= 28:
            add(activity, "循序增加低冲击有氧活动",
                "若无胸痛、明显气促或运动禁忌，可从快走、骑行等低冲击活动开始，逐步增加时长；先以稳定可坚持为目标，不突然上高强度。",
                f"最近 BMI={bmi:g} kg/m²，达到成人肥胖筛查界值（≥28）。",
                DISEASE_GUIDES["weight"])
            add(routine, "以体重趋势而非短期减重为目标",
                "每月在相近时间记录体重和腰围；饮食先减少含糖饮料、油炸食品及过量零食，不采用极端节食。",
                f"BMI={bmi:g} kg/m²，提示体重管理值得优先关注。",
                DISEASE_GUIDES["weight"])
        elif bmi >= 24:
            trend = change_note("bmi", bmi)
            add(activity, "把体重管理纳入每周活动安排",
                "如目前活动量较少，可从每次10–15分钟快走开始，逐步增加到每周累计至少150分钟中等强度活动；以微喘但仍能交谈为宜。",
                f"最近 BMI={bmi:g} kg/m²，达到成人超重筛查界值（≥24）。{trend}")
            add(routine, "减少额外能量摄入",
                "先记录一周含糖饮料、夜宵和外卖频率，优先减少其中出现最多的一项；无需自行完全不吃主食。",
                f"最近 BMI={bmi:g} kg/m²，达到成人超重筛查界值。",
                DISEASE_GUIDES["weight"])
        elif 23 <= bmi < 24:
            trend = change_note("bmi", bmi)
            add(activity, "以维持体重为目标",
                "BMI仍在成人正常范围内，接近24的超重界值；不需要仅凭这一项开始减重。维持现有日常活动，每月在相近条件下记录体重，观察是否持续上升。",
                f"最近 BMI={bmi:g} kg/m²；成人正常范围上限为24。{trend}")
            add(routine, "避免不必要的减重饮食",
                "目前没有因 BMI 达到超重界值而需要节食的依据；保持规律三餐，留意体重是否连续上升，再决定是否调整份量。",
                f"最近 BMI={bmi:g} kg/m²，低于24但接近界值。",
                {"title": "国家卫健委《成人体重判定 WS/T 428—2013》", "url": "https://wsbz.nhc.gov.cn/wsbzw/article/11/2025/12/409002819addda80019ae350bf2a0026.html"})
        elif bmi < 18.5:
            trend = change_note("bmi", bmi)
            add(routine, "不以减重为目标",
                "BMI低于成人正常范围下限；如果近期体重非主动下降或食欲变差，建议咨询医生/营养师评估，不自行限制饮食。",
                f"最近 BMI={bmi:g} kg/m²，低于成人正常范围下限18.5。{trend}",
                {"title": "国家卫健委《成人体重判定 WS/T 428—2013》", "url": "https://wsbz.nhc.gov.cn/wsbzw/article/11/2025/12/409002819addda80019ae350bf2a0026.html"})

    if glucose is not None and glucose >= 6.1:
        trend = change_note("fast_glucose", glucose)
        add(activity, "把活动安排在可坚持的时段",
            "可从饭后轻松步行10–15分钟开始，逐步建立规律中等强度活动；如正在使用胰岛素或降糖药，先向医生确认运动时低血糖预防。",
            f"最近空腹血糖={glucose:g} mmol/L，达到空腹血糖受损筛查提示界值6.1。{trend}",
            DISEASE_GUIDES["glucose"])
        add(routine, "先调整含糖饮料，不极端控主食",
            "如果日常饮用含糖饮料，优先换成白水/无糖饮品；主食保持定量、粗细搭配，不要自行完全停主食。",
            f"最近空腹血糖={glucose:g} mmol/L，处于需要复核的范围。{trend}",
            DISEASE_GUIDES["glucose"])
    elif glucose is not None and hba1c is not None and glucose < 6.1 and hba1c < 6.5:
        add(routine, "目前无需针对血糖限制饮食",
            "这两项当前值未达到本系统的复查提示界值；维持均衡饮食即可，不需要因为本次结果自行减少主食或开始控糖饮食。",
            f"最近空腹血糖={glucose:g} mmol/L、HbA1c={hba1c:g}%，均低于各自复查提示界值。",
            {"title": "国家卫健委糖尿病诊断标准与 WS/T 461—2024", "url": "https://www.nhc.gov.cn/wjw/c100378/202301/7faed9993c9b45aea158c5335346f282/files/1732844468278_20318.pdf#page=64"})

    if tg is not None and tg >= 1.7:
        add(activity, "优先规律有氧活动",
            "在身体状况允许时逐步增加快走、骑行等中等强度活动；先设定每周固定时段，避免短时间突然加量。",
            f"最近甘油三酯={tg:g} mmol/L，达到常用筛查关注界值1.7。",
            DISEASE_GUIDES["lipid"])
        add(routine, "先减少酒精和含糖饮料",
            "若有饮酒或含糖饮料习惯，先减少这两项并记录复查前后的变化；不根据单次甘油三酯自行用药。",
            f"最近甘油三酯={tg:g} mmol/L，达到常用筛查关注界值。",
            DISEASE_GUIDES["lipid"])

    sex = urate_data.get("sex", "unknown")
    urate_limit = {"male": 420, "female": 360}.get(sex)
    if urate is not None and urate_limit is not None and urate > urate_limit:
        add(routine, "减少尿酸相关饮食诱因",
            "如有饮酒、含糖饮料、动物内脏或浓肉汤摄入，先记录并减少这些来源；避免快速减重。饮水量需结合心肾功能和医生建议，不套用固定升数。",
            f"最近尿酸={urate:g} μmol/L，高于{('男性' if sex == 'male' else '女性')}复测提示界值{urate_limit}；单次结果需复核。",
            {"title": "国家卫健委 WS/T 560—2017《高尿酸血症与痛风患者膳食指导》", "url": "https://www.nhc.gov.cn/ewebeditor/uploadfile/2018/06/20180613135747350.pdf"})
        add(activity, "避免突然增加高强度训练",
            "保持循序渐进的中等强度活动，避免快速减重或脱水状态下剧烈训练；如近期有急性关节红肿热痛，应先就医而不是继续锻炼。",
            f"尿酸={urate:g} μmol/L，高于性别相关复测提示界值；单次结果不能诊断痛风。",
            {"title": "国家卫健委 WS/T 560—2017《高尿酸血症与痛风患者膳食指导》", "url": "https://www.nhc.gov.cn/ewebeditor/uploadfile/2018/06/20180613135747350.pdf"})

    if sbp is not None and dbp is not None and (sbp >= 140 or dbp >= 90):
        add(activity, "先复测血压，再决定运动强度",
            "这次读数达到需要复测的诊室血压界值。先安静休息后按规范重复测量并记录；若多次偏高，先咨询医生后再增加高强度运动。",
            f"最近血压={sbp:g}/{dbp:g} mmHg，至少一项达到140/90 mmHg复测界值。",
            DISEASE_GUIDES["blood_pressure"])
        add(routine, "记录血压并留意高盐来源",
            "连续记录规范测量的血压，同时检查腌制品、加工肉和酱料等高盐来源；不要只凭单次读数自行调整药物。",
            f"最近血压={sbp:g}/{dbp:g} mmHg，需规范复测确认。",
            DISEASE_GUIDES["blood_pressure"])

    # No assumptions about behavior that the health report does not measure.
    if not activity:
        reasons = []
        if bmi is not None:
            reasons.append(f"BMI {bmi:g} kg/m²")
        if sbp is not None and dbp is not None:
            reasons.append(f"血压 {sbp:g}/{dbp:g} mmHg")
        if glucose is not None:
            reasons.append(f"空腹血糖 {glucose:g} mmol/L")
        basis = "、".join(reasons) or "当前记录没有足够的可判读运动相关指标"
        add(activity, "当前体检指标未提示专项运动调整",
            "现有体检结果没有显示需要因某一指标改变运动方式或强度。报告也没有每周运动量、运动种类和运动耐受数据，因此不能推断你运动不足或替你设定个体训练量；补充这些信息后才能进一步细化。",
            f"依据：{basis}；本次未触发专项运动调整条件。")
    if not routine:
        reasons = []
        if bmi is not None:
            reasons.append(f"BMI {bmi:g} kg/m²")
        if glucose is not None:
            reasons.append(f"空腹血糖 {glucose:g} mmol/L")
        if tg is not None:
            reasons.append(f"甘油三酯 {tg:g} mmol/L")
        add(routine, "暂不建议因体检值自行采用特殊饮食",
            "当前可判读指标没有触发专项饮食调整条件；报告也未记录你平时的饮食结构，因此不建议仅凭这份报告限盐、控糖或减重。补充饮食习惯、腰围和体重变化后，才能进一步细化。",
            "依据：" + ("、".join(reasons) if reasons else "本次没有可用于饮食个体化的判读指标") + "。")

    limitations = "报告未记录每日睡眠时长、入睡/起床时间、每周运动量及运动耐受，因此系统不推断你存在熬夜、睡眠不足或缺乏运动；这些信息需由用户补充后才能进一步个体化。"
    return {"activity": activity, "routine": routine, "limitations": limitations,
            "sources": LIFESTYLE_SOURCES, "basis": "建议依据最近一次可用检查结果生成；异常值仅作为复核提示，不构成诊断。"}


def _observations(records, metric):
    by_day = {}
    for record in records:
        day = _record_day(record)
        value = (record.get("parsed_data") or {}).get(metric)
        if day and isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value > 0:
            by_day[day] = round(float(value), 2)  # 同日多份报告只算一个时间点
    return sorted(by_day.items())


def _level(value, watch, high, inverse):
    if inverse:
        return 2 if value < high else 0
    return 2 if value >= high else 1 if value >= watch else 0


def _metric_result(records, spec):
    key, name, unit, watch, high, inverse, min_change, *extra = spec
    sex_limits = extra[0] if extra else None
    if sex_limits:
        latest_sex = next(((r.get("parsed_data") or {}).get("sex") for r in reversed(records)
                           if (r.get("parsed_data") or {}).get(key) is not None), None)
        if latest_sex not in sex_limits:
            return None
        watch = high = sex_limits[latest_sex]
    observations = _observations(records, key)
    if not observations:
        return None
    date, latest = observations[-1]
    previous = observations[-2][1] if len(observations) > 1 else None
    delta = round(latest - previous, 2) if previous is not None else None
    if delta is None or abs(delta) < min_change:
        direction = "变化不明显" if delta is not None else "暂无对比"
    else:
        direction = "上升" if delta > 0 else "下降"
    level = _level(latest, watch, high, inverse)
    abnormal_count = sum(_level(v, watch, high, inverse) > 0 for _, v in observations)
    if inverse:
        reference = f"低于 {watch:g} {unit} 需关注"
    else:
        reference = f"{watch:g} 起需关注；{high:g} 及以上建议复查" if watch != high else f"{watch:g} 及以上需关注"
    known_dates = {_date((record.get("parsed_data") or {}).get("_exam_date")) for record in records
                   if (record.get("parsed_data") or {}).get(key) is not None}
    return {"key": key, "name": name, "unit": unit, "latest": latest,
            "latest_date": date.isoformat(), "previous": previous, "delta": delta,
            "direction": direction, "count": len(observations), "level": level,
            "abnormal_count": abnormal_count, "reference": reference,
            "_observations": observations, "_min_change": min_change, "_inverse": inverse,
            "_known_dates": known_dates}


def _outlook(metric):
    if not metric or metric["count"] < 3:
        return "同一指标不足3个不同日期的结果，暂不作趋势预判。"
    recent = metric["_observations"][-3:]
    if any(day not in metric["_known_dates"] for day, _ in recent):
        return "最近3次结果缺少实际体检日期，暂不作趋势预判；请先在历史健康档案中补全日期。"
    if (recent[-1][0] - recent[0][0]).days < 30:
        return "最近3次结果跨度不足30天，暂不作趋势预判。"
    changes = [recent[i + 1][1] - recent[i][1] for i in (0, 1)]
    threshold = metric["_min_change"]
    if all(d >= threshold for d in changes):
        tendency = "持续上升"
    elif all(d <= -threshold for d in changes):
        tendency = "持续下降"
    else:
        tendency = "未呈持续单向变化"
    if tendency == "未呈持续单向变化":
        return f"最近3次{tendency}；下一次结果难以推断，建议按计划复查。"
    improving = (tendency == "持续上升") if metric["_inverse"] else (tendency == "持续下降")
    impact = "改善" if improving else "需关注"
    return f"最近3次{metric['name']}{tendency}，方向{impact}；若生活方式和治疗情况不变，下一次仍可能沿此方向变化。实际结果需复测确认。"


def build_chronic_tracking(records):
    records = sorted(records, key=lambda record: (_record_day(record) or datetime.min.date(), record.get("record_time") or ""))
    dates = sorted({day for record in records if (day := _record_day(record))})
    latest_data = (records[-1].get("parsed_data") or {}) if records else {}
    if isinstance(latest_data.get("age"), (int, float)) and latest_data["age"] < 18:
        return {"supported": False, "summary": "本板块采用成人参考标准，未对未成年人进行判读。", "record_days": len(dates), "domains": []}

    domains = []
    for domain in DOMAINS:
        metrics = [m for spec in domain["metrics"] if (m := _metric_result(records, spec))]
        if not metrics:
            status, message, outlook = "insufficient", "尚无可用的该类指标。", "上传包含该指标的报告后可跟踪。"
        else:
            # 优先展示当前异常程度最高的指标，避免旧的异常遮盖近期改善。
            signal = max(metrics, key=lambda m: (m["level"], m["abnormal_count"], m["count"]))
            current_level = max(m["level"] for m in metrics)
            repeated = any(m["level"] and m["abnormal_count"] >= 2 for m in metrics)
            if current_level == 2:
                status, message = "attention", "多次出现需关注的结果，建议就医评估。" if repeated else "最近一次达到需复查界值，建议规范复测。"
            elif current_level == 1:
                status, message = "watch", "多次出现临界结果，建议持续跟踪。" if repeated else "最近一次处于临界范围，建议持续跟踪。"
            else:
                status, message = "stable", "最近一次所测指标未触及本板块的关注界值。"
            outlook = _outlook(signal)
        for metric in metrics:
            metric.pop("_observations")
            metric.pop("_min_change")
            metric.pop("_inverse")
            metric.pop("_known_dates")
            metric.pop("level")
            metric.pop("abnormal_count")
        domains.append({"key": domain["key"], "name": domain["name"], "status": status,
                        "message": message, "outlook": outlook, "advice": domain["advice"] if metrics else "",
                        "note": domain["note"], "metrics": metrics, "source": SOURCES[domain["key"]]})
    usable = sum(bool(d["metrics"]) for d in domains)
    attention = sum(d["status"] == "attention" for d in domains)
    summary = (f"已综合 {len(dates)} 个体检日期的数据，覆盖 {usable} 类指标。"
               f"{'其中 ' + str(attention) + ' 类有需复查信号。' if attention else '当前未发现达到复查界值的信号。'}"
               "趋势预判只反映已有数值方向，不能预测患病概率。") if dates else "暂无体检记录；上传报告后可开始跟踪。"
    unknown_dates = sum(not (record.get("parsed_data") or {}).get("_exam_date") for record in records)
    return {"supported": True, "summary": summary, "record_days": len(dates), "unknown_exam_dates": unknown_dates,
            "domains": domains, "lifestyle": build_personalized_lifestyle(records),
            "disclaimer": "仅适用于成人体检报告的初步跟踪。体检结果、采血条件、测量设备和用药会影响可比性；不能据此诊断或排除慢性病，也不能替代医生评估。"}
