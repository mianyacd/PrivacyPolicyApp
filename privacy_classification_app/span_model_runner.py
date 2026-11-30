from functools import lru_cache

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

BASE_REPO = settings.HF_MODEL_REPO
SUBFOLDER = "spanbert-finetuned"
HF_TOKEN = settings.HF_TOKEN

@lru_cache(maxsize=1)
def load_span_model():
    # 多个模块都会调用；缓存后整个进程只加载一份（模型约 1.3GB）。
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


def _question(attr):
    return f"What part of the text refers to {attr}?"


def run_span_model_batch(pairs, model, tokenizer, batch_size=16):
    """
    批量抽取：pairs 是 [(sentence, attribute), ...]，返回与之一一对应的片段列表
    （每项是 [span] 或 []）。

    相同的 (sentence, attribute) 只推理一次；按句子长度排序后分批，减少补齐浪费。

    模型对整个输入（提问 + 句子）打分，得分最高的起点/终点经常落在提问文本上
    （例如返回 "what part of the"），这样的片段是无效的。处理方式按属性区分：

    - STRICT_ATTRS（个人信息类型）：最高分不在句子内就视为“没有答案”，返回空。
      这决定了结果里列出哪些条目，放宽会多出不少低质量条目。
    - 其他属性：改在句子范围内取得分最高的片段（起点<=终点、长度不超过 MAX_SPAN_TOKENS）。
      尤其是 Does/Does Not：无效片段送进分类器会被一律判成 "Does"。

    返回的片段是句子原文的子串（保留大小写和空格），方便前端高亮。
    """
    unique = sorted(set(pairs), key=lambda pair: len(pair[0]))
    answers = {}
    model_device = next(model.parameters()).device

    for offset in range(0, len(unique), batch_size):
        batch = unique[offset:offset + batch_size]
        encoded = tokenizer(
            [_question(attr) for _, attr in batch],
            [sentence for sentence, _ in batch],
            return_tensors="pt",
            padding=True,
            truncation=True,
            max_length=512,
            return_offsets_mapping=True
        )
        offsets = encoded.pop("offset_mapping").tolist()
        sequence_ids = [encoded.sequence_ids(row) for row in range(len(batch))]
        attention = encoded["attention_mask"].bool()

        with torch.no_grad():
            outputs = model(**{k: v.to(model_device) for k, v in encoded.items()})

        # 补齐位置不参与选择
        all_start = outputs.start_logits.cpu().masked_fill(~attention, float("-inf"))
        all_end = outputs.end_logits.cpu().masked_fill(~attention, float("-inf"))

        for row, (sentence, attr) in enumerate(batch):
            context_idx = [i for i, seq_id in enumerate(sequence_ids[row]) if seq_id == 1]
            if not context_idx:
                answers[(sentence, attr)] = []
                continue

            if attr in STRICT_ATTRS:
                top_start = torch.argmax(all_start[row]).item()
                top_end = torch.argmax(all_end[row]).item()
                if not (context_idx[0] <= top_start <= top_end <= context_idx[-1]):
                    answers[(sentence, attr)] = []
                    continue

            start_logits = all_start[row][context_idx]
            end_logits = all_end[row][context_idx]

            # scores[i][j] = start i + end j，只保留 i <= j < i + MAX_SPAN_TOKENS
            scores = start_logits[:, None] + end_logits[None, :]
            valid = torch.ones_like(scores, dtype=torch.bool).triu().tril(MAX_SPAN_TOKENS - 1)
            scores = scores.masked_fill(~valid, float("-inf"))
            best = torch.argmax(scores).item()
            n = len(context_idx)
            start_idx = context_idx[best // n]
            end_idx = context_idx[best % n]

            span_text = sentence[offsets[row][start_idx][0]:offsets[row][end_idx][1]].strip()
            answers[(sentence, attr)] = [span_text] if span_text else []

    # 每个调用方拿到独立的列表
    return [list(answers[pair]) for pair in pairs]


def run_span_model(sentence, category_label, attribute_list, model, tokenizer):
    """
    对一个句子和它的 label 分类下要提取的属性，挨个提问，抽取 span。
    返回 {attribute: [span] 或 []}。批量版本见 run_span_model_batch。
    """
    spans = run_span_model_batch([(sentence, attr) for attr in attribute_list], model, tokenizer)
    return dict(zip(attribute_list, spans))
