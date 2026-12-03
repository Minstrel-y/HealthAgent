"""基于历次体检的成人慢性病相关指标跟踪，不作疾病诊断。"""

from datetime import datetime
import math


SOURCES = {
    "uric_acid": {"title": "国家卫健委：高尿酸血症与痛风患者膳食指导 WS/T 560—2017", "url": "https://www.nhc.gov.cn/ewebeditor/uploadfile/2018/06/20180613135747350.pdf"},
    "blood_pressure": {"title": "国家卫健委《中国公民健康素养——基本知识与技能释义》", "url": "https://www.nhc.gov.cn/xcs/c100123/202404/c30d31cb877749ce94ce23d2c55ad973/files/1733220375762_77083.pdf#page=12"},
    "glucose": {"title": "国家卫健委《糖尿病筛查和诊断》附录5", "url": "https://www.nhc.gov.cn/wjw/c100378/202301/7faed9993c9b45aea158c5335346f282/files/1732844468278_20318.pdf#page=64"},
    "lipid": {"title": "国家卫健委《成人高脂血症食养指南（2023年版）》", "url": "https://www.nhc.gov.cn/sps/c100088/202301/f01895a06c5349ef999f25da833c166d/files/1732844468018_41219.pdf#page=45"},
    "weight": {"title": "国家卫健委《肥胖症诊疗指南（2024年版）》", "url": "https://www.nhc.gov.cn/cms-search/downFiles/c171fa2416864a21b69278fd04a33f21.pdf#page=5"},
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
            "domains": domains, "disclaimer": "仅适用于成人体检报告的初步跟踪。体检结果、采血条件、测量设备和用药会影响可比性；不能据此诊断或排除慢性病，也不能替代医生评估。"}
