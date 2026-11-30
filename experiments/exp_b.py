# Experiment B: simulate the feedback loop.
# The deployed model predicts a pool of unseen spans; k of them are shown to (simulated) users,
# chosen either by lowest confidence or at random; the model is fine-tuned on the answers and
# evaluated on spans it never saw. Two kinds of answers:
#   label : the user (or a reviewer) supplies the correct type
#   yesno : the user only says whether the model's guess is right, as in the tool's quiz
import copy, json, random, sys, time, collections
from common import *
import torch.nn.functional as F
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "exp_b.json")
BUDGETS = [0, 50, 100, 200]; SPLITS = [0, 1, 2]; REPLAY = 1000; EPOCHS = 3; LR = 2e-5; BATCH = 32; UPWEIGHT = 5

test_rows = read_rows(TEST_CSV); train_rows = read_rows(TRAIN_CSV)
train_pairs = [(r["selected_text"], LABEL2ID[r["label"]]) for r in train_rows if r["label"] in LABEL2ID]
by_text = collections.defaultdict(list)
for r in test_rows: by_text[r["selected_text"]].append(LABEL2ID[r["label"]])
texts = sorted(by_text)
tok, base = load_model(); base_state = copy.deepcopy(base.state_dict())

def evaluate(model, eval_texts):
    probs = predict_proba(tok, model, eval_texts); pred = probs.argmax(1).tolist()
    hit = tot = 0
    for t, p in zip(eval_texts, pred):
        hit += sum(g == p for g in by_text[t]); tot += len(by_text[t])
    # macro-F1 over row-level labels
    tp = collections.Counter(); fp = collections.Counter(); fn = collections.Counter()
    for t, p in zip(eval_texts, pred):
        for g in by_text[t]:
            if g == p: tp[g] += 1
            else: fp[p] += 1; fn[g] += 1
    f1s = [2 * tp[c] / (2 * tp[c] + fp[c] + fn[c]) for c in set(tp) | set(fn)]
    return hit / tot, sum(f1s) / len(f1s)

def finetune(examples, seed):
    """examples: list of (text, class_id, kind) with kind 'pos' (is this class) or 'neg' (is NOT this class)."""
    torch.manual_seed(seed); rng = random.Random(seed)
    model = load_state(); model.train()
    opt = torch.optim.AdamW(model.parameters(), lr=LR)
    for _ in range(EPOCHS):
        rng.shuffle(examples)
        for s in range(0, len(examples), BATCH):
            batch = examples[s:s + BATCH]
            enc = tok([b[0] for b in batch], truncation=True, max_length=64, padding=True, return_tensors="pt").to(DEVICE)
            logp = F.log_softmax(model(**enc).logits, dim=1)
            cls = torch.tensor([b[1] for b in batch], device=DEVICE)
            picked = logp.gather(1, cls[:, None]).squeeze(1)
            is_pos = torch.tensor([b[2] == "pos" for b in batch], device=DEVICE)
            # positive: usual cross-entropy; negative: push probability of the rejected class down
            loss = torch.where(is_pos, -picked, -torch.log1p(-picked.exp().clamp(max=1 - 1e-6))).mean()
            opt.zero_grad(); loss.backward(); opt.step()
    return model.eval()

def load_state():
    m = AutoModelForSequenceClassification.from_pretrained(MODEL_DIR); m.load_state_dict(base_state); return m.to(DEVICE)

results = []; t0 = time.time()
for split in SPLITS:
    rng = random.Random(1000 + split); shuffled = texts[:]; rng.shuffle(shuffled)
    pool, evalset = shuffled[:len(shuffled) // 2], shuffled[len(shuffled) // 2:]
    base.load_state_dict(base_state); base.eval()
    acc0, f0 = evaluate(base, evalset)
    results.append({"split": split, "k": 0, "strategy": "none", "mode": "none", "accuracy": acc0, "macro_f1": f0, "note": "deployed model, no fine-tuning"})
    pool_probs = predict_proba(tok, base, pool); conf = pool_probs.max(1).values.tolist(); guess = pool_probs.argmax(1).tolist()
    gold = [collections.Counter(by_text[t]).most_common(1)[0][0] for t in pool]
    by_conf = sorted(range(len(pool)), key=lambda i: conf[i]); rand = list(range(len(pool))); rng.shuffle(rand)
    replay = [(t, c, "pos") for t, c in random.Random(split).sample(train_pairs, REPLAY)]
    for k in BUDGETS:
        for strategy, order in (("uncertainty", by_conf), ("random", rand)):
            chosen = order[:k]
            wrong = sum(guess[i] != gold[i] for i in chosen)
            for mode in ("label", "yesno"):
                if k == 0 and (strategy, mode) != ("uncertainty", "label"): continue
                fb = []
                for i in chosen:
                    if mode == "label": fb.append((pool[i], gold[i], "pos"))
                    elif guess[i] == gold[i]: fb.append((pool[i], guess[i], "pos"))
                    else: fb.append((pool[i], guess[i], "neg"))
                model = finetune(replay + fb * UPWEIGHT, seed=split)
                acc, f1 = evaluate(model, evalset); del model
                results.append({"split": split, "k": k, "strategy": strategy if k else "replay-only", "mode": mode if k else "none",
                                "accuracy": acc, "macro_f1": f1, "wrong_among_chosen": wrong})
                print(f"[{time.time()-t0:5.0f}s] split {split} k={k:3d} {strategy if k else 'replay-only':11s} {mode if k else '-':5s} acc={acc:.3f} (base {acc0:.3f}) f1={f1:.3f} wrong-in-chosen={wrong}", flush=True)
                json.dump(results, open(OUT, "w"), indent=1)
print("done")
