from ..views_api import extract_paragraphs_from_url, predict_paragraph_category
from ..views_api import span_model, span_tokenizer
from ..extraction_pipeline import extract_from_paragraphs
from ..attribute_predictor import (
    predict_purpose_value, predict_does_not_label, predict_pit_with_confidence, predict_tpe_value
)
from ..utils import is_real_span

FIRST_PARTY = "First Party Collection/Use"
THIRD_PARTY = "Third Party Sharing/Collection"

# Bump when the shape of the cached result or the stored rows changes,
# so older PolicyCache entries are re-analyzed instead of reused.
SCHEMA_VERSION = 7


def analyze_paragraphs(paragraphs):
    """
    对段落逐句分析，返回扁平的记录列表：每个 (句子, 类别, 个人信息片段) 一条。
    包含 Does 和 Does Not 两种陈述，以及第三方实体，供存库和问答使用。

    返回 (records, paragraph_labels)；paragraph_labels[i] 是第 i 段的类别列表
    （数据保留、数据安全、用户选择等全部 10 类），用于展示政策覆盖了哪些主题。
    """
    records = []
    seen = set()

    paragraph_labels = [list(predict_paragraph_category(para)) for para in paragraphs]
    # 整份政策的抽取提问一次性批量推理
    extracted = extract_from_paragraphs(list(zip(paragraphs, paragraph_labels)), span_model, span_tokenizer)

    for paragraph_index, sentence_items in enumerate(extracted):
        for sentence_item in sentence_items:
            category = sentence_item.get("category")
            attributes = sentence_item.get("attributes", {})
            sentence = sentence_item.get("sentence", "")

            does_spans = attributes.get("Does/Does Not", [])
            does_span = does_spans[0] if does_spans else None
            does_value = predict_does_not_label(", ".join(does_spans)) if does_spans else "Unknown"

            purpose_spans = attributes.get("Purpose", [])
            purpose_span = purpose_spans[0] if purpose_spans else None
            purpose_value = predict_purpose_value(purpose_span) if purpose_span else "Unknown"

            tpe_span = tpe_value = None
            if category == THIRD_PARTY:
                tpe_spans = [s for s in attributes.get("Third Party Entity", []) if is_real_span(s, sentence)]
                if tpe_spans:
                    tpe_span = tpe_spans[0]
                    tpe_value = predict_tpe_value(tpe_span)

            for pit_span in attributes.get("Personal Information Type", []):
                if not is_real_span(pit_span, sentence):
                    continue
                key = (category, sentence, pit_span)
                if key in seen:
                    continue
                seen.add(key)
                pit_value, pit_confidence = predict_pit_with_confidence(pit_span)
                records.append({
                    "paragraph_index": paragraph_index,
                    "category": category,
                    "sentence": sentence,
                    "pit_span": pit_span,
                    "pit_value": pit_value,
                    "pit_confidence": round(pit_confidence, 4),
                    "does_value": does_value,
                    "does_span": does_span,
                    "purpose_value": purpose_value,
                    "purpose_span": purpose_span,
                    "third_party_entity_value": tpe_value,
                    "third_party_entity_span": tpe_span,
                })

    return records, paragraph_labels


def build_result(url, records, paragraphs, paragraph_labels):
    """
    把记录整理成前端使用的 JSON：只保留 "Does" 的陈述，按个人信息类型分组。
    同时返回政策全文段落（paragraphs），每条明细用 paragraph_index 指向所在段落，
    前端可以展示全文并跳到对应句子。
    """
    def group(category):
        grouped = {}
        for r in records:
            if r["category"] == category and r["does_value"] == "Does":
                grouped.setdefault(r["pit_value"], []).append(r)
        def detail(r):
            d = {
                "span": r["pit_span"],
                "confidence": r["pit_confidence"],
                "sentence": r["sentence"],
                "paragraph_index": r["paragraph_index"],
                "does_or_not": {"value": r["does_value"], "span": r["does_span"]},
                "purpose": {"value": r["purpose_value"], "span": r["purpose_span"]},
            }
            if category == THIRD_PARTY:
                # 信息共享给谁（没识别出来时 value 为 None）
                d["third_party"] = {
                    "value": r["third_party_entity_value"],
                    "span": r["third_party_entity_span"],
                }
            return d

        return [
            {
                "attribute": attr,
                "details": [
                    detail(r)
                    for r in sorted(items, key=lambda r: (r["paragraph_index"], r["sentence"], r["pit_span"]))
                ],
            }
            for attr, items in grouped.items()
        ]

    return {
        "url": url,
        "schema": SCHEMA_VERSION,
        "first_party_collected": group(FIRST_PARTY),
        "third_party_shared": group(THIRD_PARTY),
        "paragraphs": list(paragraphs),
        "paragraph_labels": paragraph_labels,
    }


def run_privacy_pipeline(url, html=None):
    """
    执行完整的隐私策略分析，返回带详细信息的 JSON。
    """
    paragraphs = extract_paragraphs_from_url(url, html=html)
    records, paragraph_labels = analyze_paragraphs(paragraphs)
    return build_result(url, records, paragraphs, paragraph_labels)
