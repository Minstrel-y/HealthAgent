"""报告生成入口：模型不可用时使用已有的确定性判读结果。"""
import logging

import llm
from refs import build_departments

logger = logging.getLogger(__name__)


def _local_report(parsed: dict) -> dict:
    groups = build_departments(parsed)
    known = [item for group in groups for item in group["items"]
             if item.get("known", True) and item["status"] != "none"]
    abnormal = [item for item in known if item["status"] in ("low", "warning", "danger")]
    if known:
        summary = (f"本次有 {len(known)} 项指标可按本地参考区间判读，"
                   f"其中 {len(abnormal)} 项提示异常。请结合原报告参考范围核对；单次结果不能作为诊断依据。")
    else:
        summary = "本次指标暂无可用的自动判读参考区间，请结合原报告咨询医生。"

    departments = []
    for group in groups:
        items = [item for item in group["items"] if item.get("known", True)]
        flagged = [item for item in items if item["status"] in ("low", "warning", "danger")]
        if flagged:
            detail = "；".join(f"{item['name']}：{item['status_label']}" for item in flagged)
            comment = f"本地参考区间提示：{detail}。"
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
        "summary": summary,
        "departments": departments,
    }


def generate_report(parsed: dict, history_text: str, extra_text: str = "") -> tuple[dict, str | None]:
    try:
        report = llm.generate_report(parsed, history_text, extra_text=extra_text)
        report["source"] = "ai"
        return report, None
    except Exception as exc:
        logger.warning("AI report generation failed; using local rules: %s", exc)
        return _local_report(parsed), "AI 服务暂不可用，已生成本地规则解读"
