"""大模型层：DeepSeek / DashScope 调用集中在这里。"""
import json
import math
import re
import time

import dashscope
import requests
from dashscope import MultiModalConversation

from config import (AI_PROVIDER, DASHSCOPE_API_KEY, DEEPSEEK_API_KEY,
                    DEEPSEEK_BASE_URL, DEEPSEEK_MODEL, MODEL_CANDIDATES, VL_MODELS)
from refs import METRICS, STATUS_LABEL, build_departments

dashscope.api_key = DASHSCOPE_API_KEY


class LLMError(RuntimeError):
    pass


def _deepseek_completion(messages, expect_json=False):
    if not DEEPSEEK_API_KEY:
        raise LLMError("DeepSeek API Key 未配置")
    payload = {"model": DEEPSEEK_MODEL, "messages": messages, "max_tokens": 4096}
    if expect_json:
        payload["response_format"] = {"type": "json_object"}
    try:
        response = requests.post(
            f"{DEEPSEEK_BASE_URL.rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {DEEPSEEK_API_KEY}"},
            json=payload, timeout=(10, 90),
        )
        data = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise LLMError("DeepSeek 连接失败或响应无效") from exc
    if not isinstance(data, dict):
        raise LLMError("DeepSeek 响应格式无效")
    if response.status_code != 200:
        error = data.get("error") or {}
        if not isinstance(error, dict):
            error = {"message": str(error)}
        raise LLMError(f"DeepSeek 请求失败（{response.status_code}：{error.get('code') or error.get('message') or '未知错误'}）")
    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise LLMError("DeepSeek 未返回有效内容") from exc
    if not isinstance(content, str) or not content.strip():
        raise LLMError("DeepSeek 返回了空内容")
    if expect_json:
        try:
            return _extract_json(content)
        except (ValueError, TypeError) as exc:
            raise LLMError("DeepSeek 未返回有效 JSON") from exc
    return content


def _call(messages, expect_json=False):
    """多模型自动回退 + 限流退避重试。

    实测：同一 Key 下 qwen-turbo 会 429 RateQuota，qwen-plus 正常，
    所以按顺序逐个尝试；只有"限流/额度"类错误才换模型或等待重试，
    鉴权、参数错误立即抛，避免无意义等待。
    """
    if AI_PROVIDER == "deepseek":
        return _deepseek_completion(messages, expect_json)
    last_err = None
    for model in MODEL_CANDIDATES:
        for attempt, wait in enumerate([0, 15, 35], start=1):
            if wait:
                time.sleep(wait)
            try:
                resp = dashscope.Generation.call(model=model, messages=messages, result_format="message")
            except Exception as e:
                last_err = str(e)
                continue
            code = str(getattr(resp, "code", "") or "")
            if getattr(resp, "status_code", 200) == 200:
                content = resp.output.choices[0].message.content
                return _extract_json(content) if expect_json else content
            last_err = f"{getattr(resp, 'code', '')} {getattr(resp, 'message', '')}".strip()
            throttled = ("Throttl" in code or "RateQuota" in code or "rate" in last_err.lower())
            if throttled and attempt < 3:
                continue
            if throttled:
                break
            raise LLMError(last_err)
    raise LLMError("模型限流：当前 API 免费额度已用完（每分钟调用数超限），请约 1 分钟后重试。")


def _extract_json(text: str):
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(.+?)```", text, flags=re.DOTALL)
    if m:
        text = m.group(1).strip()
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise LLMError("模型未返回 JSON")
    return json.loads(text[start:end + 1])


# ---------------- 指标抽取 ----------------
# 可抽取的字段随 refs.METRICS 自动扩展：新增指标只要登记进指标库，抽取、判读、
# 身体图光点、科室分组都会自动跟上，不需要再改这里。
_EXTRA_ALIASES = {
    "beta_2_mg": "beta2_mg", "b2mg": "beta2_mg", "beta2mg": "beta2_mg",
    "indirect_bilirubin": "ibil", "i_bil": "ibil", "dbill": "dbil", "hs_ctnt": "ctnt",
    "hba1_c": "hba1c", "hb_a1c": "hba1c", "glycated_hemoglobin": "hba1c",
    "tbil": "tbill", "total_bilirubin": "tbill",
    "urea": "bun", "urea_nitrogen": "bun",
    "hemoglobin": "hgb", "hb": "hgb",
    "white_blood_cell": "wbc", "leukocyte": "wbc",
    "platelet": "plt",
    "thyroid_stimulating_hormone": "tsh",
    "cholesterol": "tc", "total_cholesterol": "tc",
    "ldl_c": "ldl", "hdl_c": "hdl",
}
_METRIC_ALIASES = {"sex": "sex", "age": "age", "height_cm": "height", "weight_kg": "weight"}
_METRIC_ALIASES.update({k: k for k in METRICS})
_METRIC_ALIASES.update(_EXTRA_ALIASES)

_JSON_FIELDS = ",".join(f'"{k}":数字' for k in METRICS)
_METRIC_HINT = "；".join(
    f'{k}={m["name"]}' + (f'（{m["unit"]}）' if m.get("unit") else "")
    for k, m in METRICS.items()
)

EXTRACT_SYSTEM_PROMPT = f"""你是体检报告信息抽取助手。只输出 JSON，不要其他文字。
JSON 示例结构：{{"sex":"男或女","age":数字,"height_cm":数字,"weight_kg":数字,{_JSON_FIELDS},"metric_references":{{"hba1c":"报告原文参考范围"}},"additional_metrics":[{{"name":"报告原文的项目名称","value":数字,"unit":"原始单位","reference":"原文参考范围"}}]}}
已知字段：{_METRIC_HINT}；height_cm 身高厘米、weight_kg 体重公斤。
规则：
1. 只抽原文确实出现的项目和数值；没有的填 null。不得推测或杜撰。
2. 已知字段必须与上述单位一致才能填入（BMI 可不注明 kg/m²）；单位不一致则放到 additional_metrics，保留报告原值、原单位，不自行换算。
3. sbp 为收缩压/高压，dbp 为舒张压/低压；不同检测方法的类似指标不可混淆。
4. 不在已知字段中的**数值类**项目只放 additional_metrics，保留中文原名、数值、单位和参考范围（没有则留空）；不要自造英文 key。
5. 定性结果、影像描述不要放 additional_metrics；不要拿参考区间数字当成检测值。
6. 已知标准字段的参考范围只放 metric_references，键用标准字段名；必须是报告明确印出的范围，不得套用或猜测。未知项目的参考范围放该项目 additional_metrics.reference。
7. 严格区分“糖化血红蛋白 HbA1c”（% 或 mmol/mol）与“血红蛋白 HGB”（g/L）；不得把同一数值同时赋给二者。HGB 数值须确认单位与报告项目行对应；无法确认时不要填入 HGB。
8. 同一项目只出现一次，输出标准 JSON。"""

OCR_PROMPT = (
    "读取这张体检报告图片，只输出 JSON，不要其他文字：\n"
    '{"sex":"男或女","age":数字,"height_cm":数字,"weight_kg":数字,' + _JSON_FIELDS + ',"metric_references":{"hba1c":"报告原文参考范围"},"additional_metrics":[{"name":"项目原名","value":数字,"unit":"原始单位","reference":"原文参考范围"}]}\n'
    "只提取确实看清的患者结果，没有填 null，不要把参考范围当成检测值。"
    "标准字段的数值必须匹配指标库给定单位，不匹配则放到 additional_metrics 保留原单位与原数值，禁止自行换算。"
    "已知字段的原报告参考范围只放 metric_references，禁止自行猜测参考范围。"
    "严格区分糖化血红蛋白HbA1c（%或mmol/mol）与血红蛋白HGB（g/L），不要把同一个数值同时填入两项；HGB单位或项目行不清晰时不填。"
    "不在字段列表中的数值类项目放 additional_metrics，保留中文项目名/单位/参考范围；定性结果、影像文本不要放数组；勿重复已知项目。"
)


def _additional_metrics(raw_items, source_text="") -> list:
    """未知数值项保留名称与单位；不尝试为其构造医学参考区间或判读。"""
    result, seen = [], set()
    known_names = {re.sub(r"\s+", "", m["name"]).lower() for m in METRICS.values()}
    known_names.update(METRICS)
    for item in raw_items if isinstance(raw_items, list) else []:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()[:100]
        val = _to_num(item.get("value"))
        if not name or val is None or not math.isfinite(val):
            continue
        if re.sub(r"\s+", "", name).lower() in known_names:
            continue
        if source_text:
            variants = {f"{val:g}", f"{val:.1f}", f"{val:.2f}"}
            if not any(v in source_text for v in variants):
                continue
        signature = (name.lower(), str(item.get("unit") or "").strip())
        if signature in seen:
            continue
        seen.add(signature)
        result.append({"name": name, "value": round(val, 4),
                       "unit": str(item.get("unit") or "").strip()[:40],
                       "reference": str(item.get("reference") or "").strip()[:100]})
    return result[:100]


def _normalize_metrics(raw: dict, source_text: str = "") -> dict:
    """归一化 + 防幻觉：数值必须在原文找得到，否则丢弃。"""
    out = {}
    suspect_metrics = []
    if raw.get("sex") in ("男", "女"):
        if not source_text or raw["sex"] in source_text:
            out["sex"] = "male" if raw["sex"] == "男" else "female"
    age = raw.get("age")
    if isinstance(age, (int, float)) and 0 < age < 130:
        if not source_text or str(int(age)) in source_text:
            out["age"] = int(age)

    for key, field in _METRIC_ALIASES.items():
        if field in ("sex", "age"):
            continue
        value = raw.get(key)
        if value is None:
            continue
        try:
            num = float(value)
        except (TypeError, ValueError):
            continue
        if source_text:
            variants = {f"{num:g}", f"{num:.1f}", f"{num:.2f}", str(int(num)) if num == int(num) else ""}
            if not any(v and v in source_text for v in variants):
                continue
        # HGB 在本系统中统一用 g/L。超出可核对的数量级时隔离保留，避免误当贫血结论。
        if field == "hgb" and not 30 <= num <= 250:
            suspect_metrics.append({"name": "血红蛋白 HGB（识别结果待核对）", "value": round(num, 4),
                                    "unit": "原单位待核对", "reference": "请核对原报告项目行和单位"})
            continue
        out[field] = round(num, 4)

    references = raw.get("metric_references")
    if isinstance(references, dict):
        clean_refs = {}
        for key, value in references.items():
            key = _METRIC_ALIASES.get(str(key), str(key))
            value = str(value or "").strip()[:100]
            if key not in METRICS or not value or not re.search(r"\d", value):
                continue
            if source_text:
                nums = re.findall(r"\d+(?:\.\d+)?", value)
                if any(n not in source_text for n in nums):
                    continue
            clean_refs[key] = value
        if clean_refs:
            out["_metric_references"] = clean_refs

    # 未收录的项目走独立结构，不当作指标库内的已判读指标。
    custom = _additional_metrics(raw.get("additional_metrics"), source_text)
    custom.extend(suspect_metrics)
    # 兼容旧模型响应：未收录的英文数值 key 仍作为「未判读」项目保留。
    extra_old = []
    for key, value in raw.items():
        if key in _METRIC_ALIASES or key in ("sex", "age", "additional_metrics", "metric_references"):
            continue
        if not re.fullmatch(r"[a-z][a-z0-9_]{1,23}", str(key)):
            continue
        num = _to_num(value)
        if num is None or not math.isfinite(num):
            continue
        extra_old.append({"name": key, "value": num, "unit": "", "reference": ""})
    custom.extend(_additional_metrics(extra_old, source_text))
    if custom:
        seen, unique = set(), []
        for item in custom:
            name = item["name"].lower()
            if name not in seen:
                seen.add(name)
                unique.append(item)
        out["_custom_metrics"] = unique[:100]
    return out


def extract_metrics_from_text(text: str) -> dict:
    messages = [
        {"role": "system", "content": EXTRACT_SYSTEM_PROMPT},
        {"role": "user", "content": text[:4000]},
    ]
    return _normalize_metrics(_call(messages, expect_json=True), source_text=text)


# ---------------- OCR（图片 / PDF） ----------------
def _to_num(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    m = re.search(r"-?\d+(?:\.\d+)?", str(v))
    return float(m.group(0)) if m else None


def _content_to_text(content) -> str:
    if isinstance(content, list):
        return "".join(c.get("text", "") for c in content if isinstance(c, dict))
    return str(content)


def ocr_image_base64(b64: str, mime: str = "image/png") -> dict:
    if AI_PROVIDER == "deepseek":
        messages = [{"role": "user", "content": [
            {"type": "text", "text": OCR_PROMPT},
            {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
        ]}]
        return _normalize_metrics(_deepseek_completion(messages, expect_json=True))
    messages = [{
        "role": "user",
        "content": [{"image": f"data:{mime};base64,{b64}"}, {"text": OCR_PROMPT}],
    }]
    last_err = None
    for model in VL_MODELS:
        try:
            resp = MultiModalConversation.call(model=model, messages=messages)
            if getattr(resp, "status_code", 200) != 200:
                last_err = f"{model}: {getattr(resp, 'code', '')} {getattr(resp, 'message', '')}"
                continue
            text = _content_to_text(resp.output.choices[0].message.content)
            m = re.search(r"\{.*\}", text, re.DOTALL)
            if not m:
                last_err = f"{model}: 未返回 JSON"
                continue
            raw = json.loads(m.group(0))
            out = _normalize_metrics(raw)
            if any(k != "_custom_metrics" for k in out) or out.get("_custom_metrics"):
                return out
            last_err = f"{model}: 未识别到任何指标"
        except Exception as e:
            last_err = f"{model}: {e}"
            continue
    raise LLMError(f"图片识别失败（{last_err}）")


def pdf_to_png_bytes(pdf_bytes: bytes, max_pages: int = 2) -> list:
    try:
        import pymupdf as fitz
    except ImportError:
        import fitz
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        return [doc[i].get_pixmap(dpi=150).tobytes("png")
                for i in range(min(len(doc), max_pages))]


def pdf_to_text(pdf_bytes: bytes, max_pages: int = 20) -> str:
    """读取文字型 PDF 的报告内容；扫描件会返回空字符串。"""
    try:
        import pymupdf as fitz
    except ImportError:
        import fitz
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        return "\n".join(doc[i].get_text(sort=True) for i in range(min(len(doc), max_pages)))[:50000]


# ---------------- 报告 / 问答 / 趋势 ----------------
def _metrics_brief(parsed: dict) -> str:
    sex = parsed.get("sex", "unknown")
    sex_txt = {"male": "男", "female": "女"}.get(sex, "未填写")
    header = f"性别：{sex_txt}"
    if "age" in parsed:
        header += f"，年龄：{parsed['age']}岁"
    lines = [header]
    for group in build_departments(parsed):
        parts = []
        for it in group["items"]:
            unit = f" {it['unit']}" if it["unit"] else ""
            parts.append(f"{it['name']}={it['value']:g}{unit}（{it['status_label']}）")
        lines.append(f"{group['name']}：" + "；".join(parts))
    return "\n".join(lines) or "未识别到结构化指标"


REPORT_SYSTEM_PROMPT = """你是健康体检AI分析助手。系统已完成指标判读（正常/临界/偏低/偏高），你只做解读和建议，不要重新判读数值，不要编造未提供的指标。

严格输出以下 JSON，不要输出任何其他文字：
{
  "risk_level": "low|medium|high",
  "summary": "综合健康总结，120字以内，口语化",
  "departments": [
    {"name": "科室名", "comment": "该科室指标解读，80字以内", "advice": ["建议1", "建议2"]}
  ]
}

要求：
1. departments 只覆盖用户实际有指标的科室，科室名必须从给定列表中选择。
2. 每项数值及括号内的本地判读标签均为唯一事实依据；不得更改数值、单位、状态或补造年龄、性别、腰围、影像、尿检等未列出的结果。
3. 已提供性别时不得说性别缺失；某项参考范围缺失时只说该项未判读，不得把它与其他项目混为一谈。
4. risk_level 由系统本地规则计算，模型可忽略该字段，服务端会覆盖；不得仅凭单项未判读抬高风险。
5. 建议具体、保守、可执行；不得擅自给药物建议、诊断或没有依据的复查期限。
6. 标为「未判读」的项目没有经过参考区间核验：不得给它判定偏高、偏低、正常或由此推断疾病，只能建议结合原报告咨询医生。
7. 你输出的内容仅为健康科普参考，不能替代执业医师诊断。"""


def generate_report(parsed: dict, history_text: str, extra_text: str = "") -> dict:
    present_departments = [group["name"] for group in build_departments(parsed)]
    extra_block = (f"\n用户补充的其他检查项目/描述（同样只解读提到过的，不要编造数值）：\n{extra_text[:1500]}\n"
                   if extra_text else "")
    messages = [
        {"role": "system", "content": REPORT_SYSTEM_PROMPT},
        {"role": "user", "content": f"""本次体检指标（已判读）：
{_metrics_brief(parsed)}
departments 中的 name 只能使用以下本次实际科室名称，并逐一覆盖：{', '.join(present_departments)}。
{extra_block}
历史体检记录：
{history_text}"""},
    ]
    data = _call(messages, expect_json=True)
    data.setdefault("risk_level", "medium")
    data.setdefault("summary", "")
    data.setdefault("departments", [])
    data["departments"] = [d for d in data["departments"]
                           if isinstance(d, dict) and d.get("name") in present_departments]
    return data


QA_SYSTEM_PROMPT = """你是康鉴智航健康咨询AI助手。
用户已提交体检报告就结合报告内容回答；没有报告就做通用健康科普。
回答通俗易懂、条理清晰。
⚠️ 你的回答仅为健康科普参考，不能替代执业医师诊断，如有明显异常请及时就医。"""


def ask_question(question: str, report_context: str, history_text: str) -> str:
    messages = [
        {"role": "system", "content": QA_SYSTEM_PROMPT},
        {"role": "user", "content": f"""本次体检报告摘要：{(report_context or '（暂无）')[:4000]}
历史体检记录：{history_text}
用户提问：{question[:1000]}"""},
    ]
    return _call(messages)


TREND_SYSTEM_PROMPT = (
    "你是健康数据分析助手。只输出 JSON，不要其他文字："
    '{"trend":"整体健康趋势总结，150字以内，描述各指标变化方向与风险走向",'
    '"impact":"综合影响分析，150字以内，只描述已提供指标之间可支持的关联；不得生成运动、饮食或作息建议"}'
)


def trend_summary(history_text: str) -> dict:
    messages = [
        {"role": "system", "content": TREND_SYSTEM_PROMPT},
        {"role": "user", "content": f"基于以下历次体检数据，生成趋势三段分析：{history_text}"},
    ]
    return _call(messages, expect_json=True)


def _unused_keep_refs():  # 保持 import 有意义（给未来扩展用）
    return METRICS, STATUS_LABEL
