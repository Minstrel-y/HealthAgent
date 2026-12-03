"""报告生成入口：模型不可用时使用已有的确定性判读结果。"""
import logging

import llm
from refs import build_departments

logger = logging.getLogger(__name__)


def _local_report(parsed: dict) -> dict:
    groups = build_departments(parsed)
    known = [item for group in groups for item in group["items"]
             if (item.get("known", True) or item.get("reference_based")) and item["status"] != "none"]
    abnormal = [item for item in known if item["status"] in ("low", "warning", "danger")]
    if known:
        summary = (f"本次有 {len(known)} 项指标可与可用参考范围对照，"
                   f"其中 {len(abnormal)} 项超出所用参考范围。单次结果不能作为诊断依据。")
    else:
        summary = "本次指标暂无可用的自动判读参考区间，请结合原报告咨询医生。"

    departments = []
    for group in groups:
        items = [item for item in group["items"] if item.get("known", True) or item.get("reference_based")]
        flagged = [item for item in items if item["status"] in ("low", "warning", "danger")]
        if flagged:
            detail = "；".join(f"{item['name']}：{item['status_label']}" for item in flagged)
            comment = f"参考范围对照提示：{detail}。该提示不构成疾病诊断。"
            advice = ["请核对报告原文的参考范围，按医嘱复查；如有不适请及时就医。"]
        elif items and any(item["status"] != "none" for item in items):
            comment = "本组可判读指标未见异常。"
            advice = []
        else:
            comment = "本组指标暂无可用的自动判读参考区间。"
            advice = ["请结合原报告咨询医生。"]
        departments.append({"name": group["name"], "comment": comment, "advice": advice})

    return {
        "source": "local_rules",
        "risk_level": "high" if any(item["status"] == "danger" for item in abnormal)
                      else "medium" if abnormal else "low",
        "risk_label": "有项目建议复核" if abnormal else "本次可判读项目未见明显偏离",
        "risk_basis": "单次体检筛查提示，不构成疾病诊断或临床风险分层。",
        "summary": summary,
        "departments": departments,
    }


def apply_screening_risk(report: dict | None, parsed: dict) -> dict:
    """模型不能决定风险等级；使用本地筛查状态，并统一为非诊断文案。"""
    report = dict(report or {})
    groups = build_departments(parsed)
    statuses = [item["status"] for group in groups for item in group["items"]
                if (item.get("known", True) or item.get("reference_based")) and item["status"] != "none"]
    abnormal = [status for status in statuses if status in ("low", "warning", "danger")]
    level = "high" if "danger" in abnormal else "medium" if abnormal else "low"
    report["risk_level"] = level
    report["risk_label"] = {
        "low": "本次可判读项目未见明显偏离",
        "medium": "有项目建议结合报告复核",
        "high": "有项目偏离较明显，建议及时复核",
    }[level]
    report["risk_basis"] = "仅依据本次有适用参考区间的体检项目生成筛查提示，不构成疾病诊断或临床风险分层。"
    return report


def local_report(parsed: dict) -> dict:
    """用户未同意外部 AI 处理时，仅生成本地规则解读。"""
    return _local_report(parsed)


def generate_report(parsed: dict, history_text: str, extra_text: str = "") -> tuple[dict, str | None]:
    try:
        report = llm.generate_report(parsed, history_text, extra_text=extra_text)
        report["source"] = "ai"
        return apply_screening_risk(report, parsed), None
    except Exception as exc:
        logger.warning("AI report generation failed; using local rules: %s", exc)
        return _local_report(parsed), "AI 服务暂不可用，已生成本地规则解读"
