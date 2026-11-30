from transformers import AutoModelForQuestionAnswering, AutoTokenizer, AutoModelForTokenClassification
import torch
'''
following code for local deployment:


def load_span_model(model_path):
    tokenizer = AutoTokenizer.from_pretrained(model_path)
    model = AutoModelForQuestionAnswering.from_pretrained(model_path)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model.to(device)
    model.eval()
    return model, tokenizer
'''
from django.conf import settings
device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')

BASE_REPO = "mianyangacd/privacy-policy-spanbert"
SUBFOLDER = "spanbert-finetuned"
HF_TOKEN = settings.HF_TOKEN

def load_span_model():
    tokenizer = AutoTokenizer.from_pretrained(
        BASE_REPO,
        subfolder=SUBFOLDER,
        token=HF_TOKEN
    )
    model = AutoModelForQuestionAnswering.from_pretrained(
        BASE_REPO,
        subfolder=SUBFOLDER,
        token=HF_TOKEN
    )
    model.to(device)
    model.eval()
    return model, tokenizer


# 答案片段的最大长度（token 数）
MAX_SPAN_TOKENS = 64

# 这些属性只在模型的最高分答案本身落在句子内时才采用
STRICT_ATTRS = {"Personal Information Type"}


def run_span_model(sentence, category_label, attribute_list, model, tokenizer):
    """
    对一个句子和它的 label 分类下要提取的属性，挨个提问，抽取 span。

    模型对整个输入（提问 + 句子）打分，得分最高的起点/终点经常落在提问文本上
    （例如返回 "what part of the"），这样的片段是无效的。处理方式按属性区分：

    - STRICT_ATTRS（个人信息类型）：最高分不在句子内就视为“没有答案”，返回空。
      这决定了结果里列出哪些条目，放宽会多出不少低质量条目。
    - 其他属性：改在句子范围内取得分最高的片段（起点<=终点、长度不超过 MAX_SPAN_TOKENS）。
      尤其是 Does/Does Not：无效片段送进分类器会被一律判成 "Does"。

    返回的片段是句子原文的子串（保留大小写和空格），方便前端高亮。
    """
    results = {}

    for attr in attribute_list:
        question = f"What part of the text refers to {attr}?"

        # Tokenize with offset mapping for answer span
        encoded = tokenizer(
            question, sentence,
            return_tensors="pt",
            truncation=True,
            max_length=512,
            return_offsets_mapping=True
        )

        offset_mapping = encoded.pop("offset_mapping")[0].tolist()
        context_idx = [i for i, seq_id in enumerate(encoded.sequence_ids(0)) if seq_id == 1]
        if not context_idx:
            results[attr] = []
            continue

        with torch.no_grad():
            outputs = model(**encoded)

        if attr in STRICT_ATTRS:
            top_start = torch.argmax(outputs.start_logits[0]).item()
            top_end = torch.argmax(outputs.end_logits[0]).item()
            in_sentence = context_idx[0] <= top_start <= top_end <= context_idx[-1]
            if not in_sentence:
                results[attr] = []
                continue

        start_logits = outputs.start_logits[0][context_idx]
        end_logits = outputs.end_logits[0][context_idx]

        # scores[i][j] = start i + end j，只保留 i <= j < i + MAX_SPAN_TOKENS
        scores = start_logits[:, None] + end_logits[None, :]
        valid = torch.ones_like(scores, dtype=torch.bool).triu().tril(MAX_SPAN_TOKENS - 1)
        scores = scores.masked_fill(~valid, float("-inf"))
        best = torch.argmax(scores).item()
        n = len(context_idx)
        start_idx = context_idx[best // n]
        end_idx = context_idx[best % n]

        char_start = offset_mapping[start_idx][0]
        char_end = offset_mapping[end_idx][1]
        span_text = sentence[char_start:char_end].strip()

        results[attr] = [span_text] if span_text else []

    return results
