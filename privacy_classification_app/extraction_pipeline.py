import spacy
nlp = spacy.load("en_core_web_sm")
from .span_model_runner import run_span_model, run_span_model_batch, load_span_model

span_model, span_tokenizer = load_span_model()

FIRST_PARTY_ATTRS = ["Does/Does Not", "Personal Information Type", "Purpose"]
THIRD_PARTY_ATTRS = ["Personal Information Type", "Does/Does Not", "Third Party Entity", "Purpose"]

def split_into_sentences(text):
    doc = nlp(text)
    return [sent.text.strip() for sent in doc.sents]



def is_target_paragraph(label_list):
    return ("First Party Collection/Use" in label_list) or ("Third Party Sharing/Collection" in label_list)

def get_attributes_for_label(label):
    if label == "First Party Collection/Use":
        return FIRST_PARTY_ATTRS
    elif label == "Third Party Sharing/Collection":
        return THIRD_PARTY_ATTRS
    return []

TARGET_LABELS = ("First Party Collection/Use", "Third Party Sharing/Collection")


def extract_from_paragraphs(paragraphs_with_labels, model, tokenizer):
    """
    paragraphs_with_labels: [(paragraph_text, labels), ...]
    返回与之一一对应的列表，每项是该段的句子结果：
    [{"sentence": ..., "category": ..., "attributes": {attr: [span]}}, ...]

    所有段落的提问合在一起批量推理（同一句话在两个类别下的相同提问只算一次）。
    """
    per_paragraph = []
    for paragraph_text, labels in paragraphs_with_labels:
        target_labels = [l for l in labels if l in TARGET_LABELS]
        sentences = split_into_sentences(paragraph_text) if target_labels else []
        per_paragraph.append([
            (sentence, label, get_attributes_for_label(label))
            for sentence in sentences for label in target_labels
        ])

    pairs = [(sentence, attr) for items in per_paragraph for sentence, _, attributes in items for attr in attributes]
    spans = iter(run_span_model_batch(pairs, model, tokenizer))

    return [
        [
            {"sentence": sentence, "category": label, "attributes": {attr: next(spans) for attr in attributes}}
            for sentence, label, attributes in items
        ]
        for items in per_paragraph
    ]


def extract_from_paragraph(paragraph_text, labels, model, tokenizer):
    return extract_from_paragraphs([(paragraph_text, labels)], model, tokenizer)[0]

def highlight_spans(sentence, attributes, category, predicted_values=None):
    html = sentence
    for attr_type, spans in attributes.items():
        css_class = ""
        tooltip = ""

        if attr_type == "Personal Information Type":
            css_class = "highlight-pit"
        elif attr_type == "Purpose":
            css_class = "highlight-purpose"
            # ✅ Use real predicted Purpose value if available
            purpose_value = predicted_values.get("Purpose", "Purpose") if predicted_values else "Purpose"
            tooltip = f'data-tooltip="Purpose: {purpose_value}"'
        elif attr_type == "Does/Does Not":
            css_class = "highlight-does"

        for span in spans:
            html = html.replace(span, f'<mark class="{css_class}" {tooltip}>{span}</mark>')
    return html