import csv, json, os, collections, torch
from transformers import AutoTokenizer, AutoModelForSequenceClassification
csv.field_size_limit(10**9)
# Where the data and the model are (nothing is hard-coded):
#   PIT_TRAIN_CSV  training file of the information-type classifier
#   PIT_TEST_CSV   held-out test file
#   PIT_MODEL_DIR  directory of the deployed classifier (config, weights, label_mapping.json)
# Both CSV files need the columns "selected_text" (the span) and "label" (its type).
TRAIN_CSV = os.environ["PIT_TRAIN_CSV"]
TEST_CSV = os.environ["PIT_TEST_CSV"]
MODEL_DIR = os.environ["PIT_MODEL_DIR"]
LABEL2ID = json.load(open(f"{MODEL_DIR}/label_mapping.json")); ID2LABEL = {v: k for k, v in LABEL2ID.items()}
DEVICE = torch.device("mps" if torch.backends.mps.is_available() else "cpu")

def read_rows(path):
    return list(csv.DictReader(open(path, newline="", encoding="utf-8", errors="replace")))

def load_model():
    tok = AutoTokenizer.from_pretrained(MODEL_DIR)
    model = AutoModelForSequenceClassification.from_pretrained(MODEL_DIR).to(DEVICE).eval()
    return tok, model

@torch.no_grad()
def predict_proba(tok, model, texts, batch_size=64):
    out = []
    order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
    for s in range(0, len(order), batch_size):
        idx = order[s:s + batch_size]
        enc = tok([texts[i] for i in idx], truncation=True, max_length=256, padding=True, return_tensors="pt").to(DEVICE)
        probs = torch.softmax(model(**enc).logits, dim=1).cpu()
        out.extend(zip(idx, probs))
    out.sort(key=lambda p: p[0])
    return torch.stack([p for _, p in out])
