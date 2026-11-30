# Experiment A: are the deployed model's errors concentrated in its low-confidence predictions?
import json, sys, collections
from common import *
rows = read_rows(TEST_CSV)
texts = [r["selected_text"] for r in rows]; gold = [r["label"] for r in rows]
tok, model = load_model()
uniq = sorted(set(texts)); probs = predict_proba(tok, model, uniq); by_text = dict(zip(uniq, probs))
conf = [float(by_text[t].max()) for t in texts]; pred = [ID2LABEL[int(by_text[t].argmax())] for t in texts]
correct = [p == g for p, g in zip(pred, gold)]
n = len(rows); acc = sum(correct) / n
same_as_stored = sum(p == r.get("predicted_label") for p, r in zip(pred, rows)) / n
train_texts = set(r["selected_text"] for r in read_rows(TRAIN_CSV))
print(f"test rows: {n} | unique spans: {len(uniq)} | accuracy: {acc:.3f} | agreement with the stored 2025 predictions: {same_as_stored:.3f}")
print(f"test rows whose span text also occurs in the training file: {sum(t in train_texts for t in texts)} ({sum(t in train_texts for t in texts)/n:.1%})")
print("\nconfidence bin      rows   share   accuracy")
bins = [(0, .5), (.5, .7), (.7, .85), (.85, .95), (.95, 1.0001)]
table = []
for lo, hi in bins:
    idx = [i for i, c in enumerate(conf) if lo <= c < hi]
    a = sum(correct[i] for i in idx) / len(idx) if idx else float("nan")
    table.append({"lo": lo, "hi": min(hi, 1.0), "rows": len(idx), "accuracy": a})
    print(f"  {lo:.2f}-{min(hi,1):.2f}       {len(idx):5d}   {len(idx)/n:5.1%}   {a:.3f}")
order = sorted(range(n), key=lambda i: conf[i]); errors = n - sum(correct)
print(f"\ntotal errors: {errors}")
print("review the least-confident X% -> share of all errors found | accuracy if those are corrected | (random review finds X% of errors)")
curve = []
for frac in (.05, .10, .15, .20, .30, .40, .50):
    k = int(round(frac * n)); found = sum(not correct[i] for i in order[:k])
    curve.append({"reviewed": frac, "errors_found": found / errors, "accuracy_after": (sum(correct) + found) / n})
    print(f"   {frac:4.0%}  -> {found/errors:6.1%} | {(sum(correct)+found)/n:.3f}")
thr = [i for i, c in enumerate(conf) if c <= 0.85]
print(f"\ntool's cutoff (confidence <= 0.85): {len(thr)} rows ({len(thr)/n:.1%}) contain {sum(not correct[i] for i in thr)/errors:.1%} of all errors; accuracy inside = {sum(correct[i] for i in thr)/len(thr):.3f}, outside = {sum(correct[i] for i in range(n) if conf[i] > 0.85)/(n-len(thr)):.3f}")
json.dump({"n": n, "accuracy": acc, "bins": table, "curve": curve, "conf": conf, "correct": correct}, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "exp_a.json"), "w"))
