"""
Resume <-> JD similarity: compare lexical, trained and pretrained approaches.

Labelled data: resume-job-description-fit (No Fit / Potential Fit / Good Fit).
  * official test split holds out unseen job descriptions -> kept as TEST
  * train split -> train / validation, grouped by job description (no JD in both)

Candidates
  1. Skill-overlap Jaccard (taxonomy baseline)
  2. TF-IDF (1-2 grams) + cosine          [fitted on project corpus]
  3. Word2Vec skip-gram, IDF-weighted mean [trained on project corpus]
  4. Sentence-Transformers (pretrained): all-MiniLM-L6-v2, all-mpnet-base-v2, BAAI/bge-small-en-v1.5
  5. Hybrid = a * TF-IDF + (1-a) * best SBERT (calibrated), a tuned on validation

Metrics: Spearman rho vs ordinal label, ROC-AUC (Good vs No Fit), mean per-JD
Precision@5 for Good Fit, and P/R/F1 for fit-vs-no-fit at a threshold chosen on
validation. Selection: validation Spearman (ties -> simpler model).
"""
from __future__ import annotations

import shutil
import time

import joblib
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import precision_recall_fscore_support, roc_auc_score

try:
    from ml.training.common import (DATA_PROCESSED, EVAL, FIGURES, MODELS, SEED, jd_group_split, load_fit_dataset,
                                    now, save_json, seed_everything)
    from ml.training.train_classifier import load_and_clean, normalized_texts
except ImportError:
    from common import DATA_PROCESSED, EVAL, FIGURES, MODELS, SEED, jd_group_split, load_fit_dataset, now, save_json, seed_everything
    from train_classifier import load_and_clean, normalized_texts

from app.ml.similarity import SimilarityEngine  # noqa: E402
from app.nlp.preprocess import PREPROCESS_VERSION, normalize_for_model  # noqa: E402
from app.nlp.skills import get_skill_extractor  # noqa: E402

SBERT_MODELS = ["sentence-transformers/all-MiniLM-L6-v2", "sentence-transformers/all-mpnet-base-v2", "BAAI/bge-small-en-v1.5"]
SBERT_DIR = MODELS / "sbert"
W2V_PARAMS = dict(vector_size=150, window=6, min_count=3, sg=1, epochs=8, workers=4, seed=SEED)
TFIDF_PARAMS = dict(ngram_range=(1, 2), min_df=3, max_df=0.85, sublinear_tf=True, max_features=80000)


# ---------------------------------------------------------------------------- metrics
def precision_at_k(df: pd.DataFrame, scores: np.ndarray, k: int = 5, relevant: int = 2) -> float:
    d = df.assign(s=scores)
    vals = []
    for _, g in d.groupby("jd_id"):
        if len(g) >= k and (g.y >= relevant).any():
            vals.append((g.nlargest(k, "s").y >= relevant).mean())
    return float(np.mean(vals)) if vals else float("nan")


def per_jd_spearman(df: pd.DataFrame, scores: np.ndarray) -> float:
    d = df.assign(s=scores)
    vals = [spearmanr(g.s, g.y).statistic for _, g in d.groupby("jd_id") if g.y.nunique() > 1 and len(g) >= 5]
    return float(np.nanmean(vals)) if vals else float("nan")


def evaluate(df: pd.DataFrame, scores: np.ndarray, threshold: float | None = None) -> dict:
    y = df.y.values
    gm = y != 1
    out = {
        "spearman": float(spearmanr(scores, y).statistic),
        "per_jd_spearman": per_jd_spearman(df, scores),
        "auc_good_vs_no": float(roc_auc_score(y[gm] == 2, scores[gm])),
        "auc_fit_vs_no": float(roc_auc_score(y >= 1, scores)),
        "p_at_5": precision_at_k(df, scores, 5),
    }
    if threshold is None:  # choose on this split (validation only)
        cands = np.quantile(scores, np.linspace(0.05, 0.95, 91))
        f1s = [precision_recall_fscore_support(y >= 1, scores >= t, average="binary", zero_division=0)[2] for t in cands]
        threshold = float(cands[int(np.argmax(f1s))])
    p, r, f, _ = precision_recall_fscore_support(y >= 1, scores >= threshold, average="binary", zero_division=0)
    out.update({"threshold": threshold, "precision": float(p), "recall": float(r), "f1": float(f)})
    return out


# ---------------------------------------------------------------------------- corpus + models
def unique_norm(texts: pd.Series) -> dict[str, str]:
    cache = DATA_PROCESSED / f"fit_texts_normalized_v{PREPROCESS_VERSION}.joblib"
    store = joblib.load(cache) if cache.exists() else {}
    missing = [t for t in set(texts) if t not in store]
    for t in missing:
        store[t] = normalize_for_model(t)
    if missing:
        joblib.dump(store, cache)
    return store


def fit_tfidf(corpus: list[str]) -> TfidfVectorizer:
    return TfidfVectorizer(**TFIDF_PARAMS).fit(corpus)


def train_word2vec(corpus: list[str]):
    from gensim.models import Word2Vec
    model = Word2Vec(sentences=[d.split() for d in corpus], **W2V_PARAMS)
    return model.wv


def load_sbert(name: str):
    import torch
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(name, device="cuda" if torch.cuda.is_available() else "cpu")


def pair_scores_from_vectors(df, vec_by_text: dict) -> np.ndarray:
    return np.array([float(np.dot(vec_by_text[r], vec_by_text[j]) /
                           ((np.linalg.norm(vec_by_text[r]) * np.linalg.norm(vec_by_text[j])) or 1.0))
                     for r, j in zip(df.resume_text, df.job_description_text)])


def calibration(raw: np.ndarray) -> dict:
    return {"lo": float(np.quantile(raw, 0.05)), "hi": float(np.quantile(raw, 0.95))}


def cal(x, c):
    return np.clip((x - c["lo"]) / (c["hi"] - c["lo"] + 1e-9), 0, 1)


# ---------------------------------------------------------------------------- run
def run(save: bool = True, verbose: bool = True, sbert_models=SBERT_MODELS) -> dict:
    seed_everything()
    train_full, test = load_fit_dataset()
    train, val = jd_group_split(train_full)
    splits = {"train": train, "val": val, "test": test}
    all_texts = pd.concat([d.resume_text for d in splits.values()] + [d.job_description_text for d in splits.values()])
    norm = unique_norm(all_texts)

    # corpus for unsupervised fitting: Resume Atlas + TRAIN-split texts only (no validation/test JDs)
    atlas, _ = load_and_clean()
    atlas_norm = normalized_texts(atlas).tolist()
    corpus = atlas_norm + [norm[t] for t in pd.concat([train.resume_text, train.job_description_text]).unique()]
    t0 = time.time()
    tfidf = fit_tfidf(corpus)
    if verbose:
        print(f"TF-IDF vocab {len(tfidf.vocabulary_)} ({time.time() - t0:.0f}s)")
    t0 = time.time()
    w2v = train_word2vec(corpus)
    if verbose:
        print(f"Word2Vec vocab {len(w2v.key_to_index)} ({time.time() - t0:.0f}s)")

    uniq = list(dict.fromkeys(all_texts))
    raw = {name: {} for name in splits}
    # TF-IDF
    M = tfidf.transform([norm[t] for t in uniq])
    idx = {t: i for i, t in enumerate(uniq)}
    for name, d in splits.items():
        ri, ji = d.resume_text.map(idx).values, d.job_description_text.map(idx).values
        raw[name]["TF-IDF"] = np.asarray(M[ri].multiply(M[ji]).sum(axis=1)).ravel()
    # Word2Vec
    eng = SimilarityEngine(tfidf=tfidf, w2v=w2v)
    wv = {t: eng.w2v_vector(norm[t], normalized=True) for t in uniq}
    for name, d in splits.items():
        raw[name]["Word2Vec"] = pair_scores_from_vectors(d, wv)
    # skill Jaccard baseline
    ex = get_skill_extractor()
    sk = {t: ex.extract_names(t) for t in uniq}
    for name, d in splits.items():
        raw[name]["Skill Jaccard"] = np.array([len(sk[r] & sk[j]) / (len(sk[r] | sk[j]) or 1)
                                               for r, j in zip(d.resume_text, d.job_description_text)])
    # Sentence-Transformers
    sbert_objs, timings = {}, {}
    for mname in sbert_models:
        short = mname.split("/")[-1]
        model = load_sbert(mname)
        e = SimilarityEngine(sbert=model)
        t0 = time.time()
        E = e.embed(uniq)
        timings[short] = (time.time() - t0) / len(uniq) * 1000
        ev = {t: E[i] for i, t in enumerate(uniq)}
        for name, d in splits.items():
            raw[name][f"SBERT {short}"] = pair_scores_from_vectors(d, ev)
        sbert_objs[short] = (mname, model)
        if verbose:
            print(f"{short}: {timings[short]:.1f} ms/doc")

    methods = list(raw["train"])
    rows, thresholds = [], {}
    for m in methods:
        v = evaluate(val, raw["val"][m])
        t = evaluate(test, raw["test"][m], threshold=v["threshold"])
        thresholds[m] = v["threshold"]
        rows.append({"method": m, **{f"val_{k}": x for k, x in v.items()}, **{f"test_{k}": x for k, x in t.items()}})

    # Hybrid: TF-IDF + best SBERT (by validation Spearman), calibrated on TRAIN distribution
    sb_rows = [r for r in rows if r["method"].startswith("SBERT")]
    best_sb = max(sb_rows, key=lambda r: r["val_spearman"])["method"]
    c_tf, c_sb = calibration(raw["train"]["TF-IDF"]), calibration(raw["train"][best_sb])
    alphas = np.round(np.linspace(0, 1, 21), 2)
    val_rho = [spearmanr(a * cal(raw["val"]["TF-IDF"], c_tf) + (1 - a) * cal(raw["val"][best_sb], c_sb), val.y).statistic for a in alphas]
    alpha = float(alphas[int(np.argmax(val_rho))])
    hyb = {n: alpha * cal(raw[n]["TF-IDF"], c_tf) + (1 - alpha) * cal(raw[n][best_sb], c_sb) for n in splits}
    v = evaluate(val, hyb["val"])
    t = evaluate(test, hyb["test"], threshold=v["threshold"])
    rows.append({"method": f"Hybrid (a={alpha:.2f} TF-IDF + {best_sb.replace('SBERT ', '')})",
                 **{f"val_{k}": x for k, x in v.items()}, **{f"test_{k}": x for k, x in t.items()}})

    table = pd.DataFrame(rows).sort_values("val_spearman", ascending=False).reset_index(drop=True)
    complexity = {"Skill Jaccard": 0, "TF-IDF": 1, "Word2Vec": 2}
    top = table.iloc[0]
    # tie-break: prefer simpler method if within 0.005 Spearman of the best
    near = table[table.val_spearman >= top.val_spearman - 0.005].copy()
    near["cx"] = near.method.map(lambda m: complexity.get(m, 4 if m.startswith("Hybrid") else 3))
    winner = near.sort_values(["cx", "val_spearman"], ascending=[True, False]).iloc[0]["method"]

    if winner.startswith("Hybrid"):
        method_key = "hybrid"
    elif winner.startswith("SBERT"):
        method_key = "sbert"
    elif winner == "TF-IDF":
        method_key = "tfidf"
    elif winner == "Word2Vec":
        method_key = "word2vec"
    else:
        method_key = "tfidf"  # skill Jaccard is a baseline; the engine falls back to TF-IDF

    sb_short = best_sb.replace("SBERT ", "")
    sb_name, sb_model = sbert_objs[sb_short]
    config = {
        "version": "1.0.0", "created_at": now(), "method": method_key, "selected_label": winner, "alpha": alpha,
        "sbert_model": sb_name, "sbert_dir": "sbert", "preprocess_version": PREPROCESS_VERSION,
        "calibration": {"tfidf": c_tf, "sbert": c_sb, "word2vec": calibration(raw["train"]["Word2Vec"])},
        "thresholds": thresholds, "chunking": {"words": 180, "stride": 150},
    }
    if verbose:
        print(table[["method", "val_spearman", "val_auc_good_vs_no", "val_p_at_5", "test_spearman", "test_auc_good_vs_no", "test_p_at_5", "test_f1"]].round(4).to_string())
        print(f"\nSelected: {winner}  (engine method='{method_key}', SBERT for semantic features: {sb_name})")

    report = {"task": "resume_jd_similarity", "created_at": now(), "split_sizes": {k: len(v) for k, v in splits.items()},
              "unique_jds": {k: int(v.jd_id.nunique()) for k, v in splits.items()}, "comparison": table.to_dict(orient="records"),
              "selected": winner, "selection_metric": "validation Spearman (ties within 0.005 -> simpler)",
              "sbert_ms_per_doc": timings, "hybrid_alpha_curve": dict(zip(map(float, alphas), map(float, val_rho)))}
    if save:
        joblib.dump(tfidf, MODELS / "tfidf_vectorizer.pkl")
        w2v.save(str(MODELS / "word2vec.kv"))
        joblib.dump(config, MODELS / "similarity_model.pkl")
        if SBERT_DIR.exists():
            shutil.rmtree(SBERT_DIR)
        sb_model.save(str(SBERT_DIR))
        save_json(report, EVAL / "similarity_report.json")
        table.to_csv(EVAL / "similarity_comparison.csv", index=False)
        _plot(table, alphas, val_rho)
    report["_objects"] = {"tfidf": tfidf, "w2v": w2v, "sbert": sb_model, "config": config, "raw": raw, "splits": splits}
    return report


def _plot(table, alphas, rho):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.5))
    t = table.set_index("method")[["val_spearman", "test_spearman", "test_auc_good_vs_no", "test_p_at_5"]]
    t.plot.barh(ax=axes[0])
    axes[0].set_title("Similarity methods vs. human fit labels")
    axes[1].plot(alphas, rho, marker="o")
    axes[1].set_xlabel("alpha (weight on TF-IDF)")
    axes[1].set_ylabel("validation Spearman")
    axes[1].set_title("Hybrid weight search")
    fig.tight_layout()
    fig.savefig(FIGURES / "similarity_comparison.png", dpi=130)
    plt.close(fig)


if __name__ == "__main__":
    run()
