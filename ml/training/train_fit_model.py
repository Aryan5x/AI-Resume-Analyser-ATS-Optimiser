"""
Job-role relevance (fit) classification.

Target: the dataset's real 3-level label (No Fit / Potential Fit / Good Fit).
This is a classification task; no continuous target exists, so no regression
model is trained, and the output is NOT a hiring probability.

Features: the shared resume-vs-JD features from app.ml.features (similarities,
skill coverage, keywords, experience, education, structure).

Candidates: Logistic Regression, Random Forest, Gradient Boosting
(HistGradientBoosting), XGBoost. Hyper-parameters via GroupKFold on train
(grouped by job description), selection on validation macro-F1, final report
on the official held-out test split.
"""
from __future__ import annotations

import time

import joblib
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, confusion_matrix, precision_recall_fscore_support
from sklearn.model_selection import GridSearchCV, GroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.utils.class_weight import compute_sample_weight

try:
    from ml.training.common import (DATA_PROCESSED, EVAL, FIGURES, FIT_LABELS, MODELS, SEED, jd_group_split,
                                    load_fit_dataset, now, save_json, seed_everything)
except ImportError:
    from common import DATA_PROCESSED, EVAL, FIGURES, FIT_LABELS, MODELS, SEED, jd_group_split, load_fit_dataset, now, save_json, seed_everything

from app.ml.features import FIT_FEATURES, compute_match_features  # noqa: E402
from app.ml.registry import ModelRegistry  # noqa: E402
from app.nlp.jd_parser import parse_job_description  # noqa: E402
from app.nlp.resume_parser import parse_resume  # noqa: E402

FEATURE_CACHE = DATA_PROCESSED / "fit_pair_features.joblib"


def _parser_version() -> str:
    """Hash of the parsing code + taxonomy: the parse cache is reused only while these are unchanged."""
    import hashlib
    from pathlib import Path
    import app.nlp as nlp_pkg
    h = hashlib.sha256()
    d = Path(nlp_pkg.__file__).parent
    for name in ("resume_parser.py", "jd_parser.py", "skills.py", "preprocess.py", "keywords.py", "skill_taxonomy.json"):
        h.update((d / name).read_bytes())
    return h.hexdigest()[:16]


def _parsed(df: pd.DataFrame, vectorizer):
    cache = DATA_PROCESSED / f"parsed_docs_{_parser_version()}.joblib"
    if cache.exists():
        return joblib.load(cache)
    pr = {t: parse_resume(t) for t in df.resume_text.unique()}
    pj = {t: parse_job_description(t, vectorizer=vectorizer) for t in df.job_description_text.unique()}
    joblib.dump((pr, pj), cache)
    return pr, pj


def build_features(force: bool = False, verbose: bool = True) -> pd.DataFrame:
    """Compute FIT_FEATURES for every labelled pair (cached per feature-code version). Requires similarity artifacts."""
    import hashlib
    from pathlib import Path
    import app.ml.features as feat_mod
    version = _parser_version() + hashlib.sha256(Path(feat_mod.__file__).read_bytes()).hexdigest()[:8]
    if FEATURE_CACHE.exists() and not force:
        cached = joblib.load(FEATURE_CACHE)
        if cached.attrs.get("version") == version:
            return cached
        if verbose:
            print("feature code changed since the cache was built: recomputing")
    reg = ModelRegistry(MODELS, verify_hashes=False).load()
    eng = reg.engine()
    eng._cache.size = 50000
    tr, te = load_fit_dataset()
    tr["official_split"], te["official_split"] = "train", "test"
    df = pd.concat([tr, te], ignore_index=True)
    t0 = time.time()
    pr, pj = _parsed(df, reg.tfidf)
    if verbose:
        print(f"parsed {len(pr)} resumes / {len(pj)} JDs in {time.time() - t0:.0f}s")
    # warm SBERT cache in large batches
    if eng.sbert is not None:
        from app.ml.features import experience_text
        texts = list(pr) + list(pj) + [experience_text(r, t) for t, r in pr.items()] + \
                [" ".join(j.responsibilities) or t for t, j in pj.items()]
        eng.embed(list(dict.fromkeys(texts)))
    rows = []
    t0 = time.time()
    for i, row in enumerate(df.itertuples()):
        f = compute_match_features(row.resume_text, row.job_description_text, eng, reg.tfidf,
                                   parsed_resume=pr[row.resume_text], parsed_jd=pj[row.job_description_text])
        rows.append({k: f[k] for k in FIT_FEATURES})
        if verbose and i and i % 2000 == 0:
            print(f"  {i}/{len(df)} pairs ({time.time() - t0:.0f}s)")
    feats = pd.DataFrame(rows)
    out = pd.concat([df[["jd_id", "resume_id", "label", "y", "official_split"]].reset_index(drop=True), feats], axis=1)
    out.attrs["version"] = version
    joblib.dump(out, FEATURE_CACHE)
    return out


def splits(feat: pd.DataFrame):
    train_full = feat[feat.official_split == "train"].reset_index(drop=True)
    test = feat[feat.official_split == "test"].reset_index(drop=True)
    train, val = jd_group_split(train_full)
    return train, val, test


def candidates() -> dict:
    from xgboost import XGBClassifier
    imp = ("impute", SimpleImputer(strategy="median", add_indicator=True))
    return {
        "Logistic Regression": (Pipeline([imp, ("scale", StandardScaler()),
                                          ("clf", LogisticRegression(max_iter=2000, class_weight="balanced", random_state=SEED))]),
                                {"clf__C": [0.1, 1.0, 10.0]}),
        "Random Forest": (Pipeline([imp, ("clf", RandomForestClassifier(n_estimators=400, class_weight="balanced_subsample",
                                                                        n_jobs=-1, random_state=SEED))]),
                          {"clf__max_depth": [6, 12, None], "clf__min_samples_leaf": [1, 5]}),
        "Gradient Boosting": (Pipeline([("clf", HistGradientBoostingClassifier(class_weight="balanced", random_state=SEED))]),
                              {"clf__learning_rate": [0.05, 0.1], "clf__max_depth": [3, 6], "clf__max_iter": [200]}),
        "XGBoost": (Pipeline([("clf", XGBClassifier(n_estimators=300, subsample=0.8, colsample_bytree=0.8, tree_method="hist",
                                                    random_state=SEED, eval_metric="mlogloss", n_jobs=-1))]),
                    {"clf__max_depth": [3, 5], "clf__learning_rate": [0.05, 0.1]}),
    }


def metrics(y, pred, proba=None) -> dict:
    p, r, f, _ = precision_recall_fscore_support(y, pred, average="macro", zero_division=0)
    out = {"accuracy": accuracy_score(y, pred), "precision_macro": p, "recall_macro": r, "f1_macro": f}
    if proba is not None:
        out["spearman_expected"] = float(spearmanr(proba @ np.arange(proba.shape[1]), y).statistic)
    return out


def run(save: bool = True, verbose: bool = True) -> dict:
    seed_everything()
    feat = build_features(verbose=verbose)
    tr, va, te = splits(feat)
    X = lambda d: d[FIT_FEATURES]  # noqa: E731
    rows, fitted = [], {}
    gkf = GroupKFold(n_splits=5)
    for name, (pipe, grid) in candidates().items():
        t0 = time.time()
        gs = GridSearchCV(pipe, grid, scoring="f1_macro", cv=gkf, n_jobs=-1 if name != "Random Forest" else 1)
        fit_kw = {}
        if name == "XGBoost":
            fit_kw["clf__sample_weight"] = compute_sample_weight("balanced", tr.y)
        gs.fit(X(tr), tr.y, groups=tr.jd_id, **fit_kw)
        m_va = metrics(va.y, gs.predict(X(va)), gs.predict_proba(X(va)))
        m_te = metrics(te.y, gs.predict(X(te)), gs.predict_proba(X(te)))
        rows.append({"model": name, "best_params": gs.best_params_, "cv_f1_macro": gs.best_score_,
                     **{f"val_{k}": v for k, v in m_va.items()}, **{f"test_{k}": v for k, v in m_te.items()},
                     "train_seconds": time.time() - t0})
        fitted[name] = gs.best_estimator_
        if verbose:
            print(f"{name:20s} cv={gs.best_score_:.4f} val_f1={m_va['f1_macro']:.4f} val_acc={m_va['accuracy']:.4f}")

    # majority-class and single-feature baselines for honest context
    maj = int(tr.y.mode()[0])
    base = {"majority_class_val_f1": metrics(va.y, np.full(len(va), maj))["f1_macro"],
            "majority_class_test_f1": metrics(te.y, np.full(len(te), maj))["f1_macro"]}

    table = pd.DataFrame(rows).sort_values("val_f1_macro", ascending=False).reset_index(drop=True)
    best = table.iloc[0]["model"]
    pipe, _ = candidates()[best]
    pipe.set_params(**table.iloc[0]["best_params"])
    trva = pd.concat([tr, va])
    fit_kw = {"clf__sample_weight": compute_sample_weight("balanced", trva.y)} if best == "XGBoost" else {}
    pipe.fit(X(trva), trva.y, **fit_kw)
    proba = pipe.predict_proba(X(te))
    final = metrics(te.y, pipe.predict(X(te)), proba)
    cm = confusion_matrix(te.y, pipe.predict(X(te)))
    pi = permutation_importance(pipe, X(va), va.y, scoring="f1_macro", n_repeats=5, random_state=SEED)
    importance = sorted(zip(FIT_FEATURES, pi.importances_mean), key=lambda t: -t[1])
    if verbose:
        print(f"\nSelected: {best} -> test macro-F1 {final['f1_macro']:.4f} (majority baseline {base['majority_class_test_f1']:.4f})")

    report = {"task": "fit_classification", "created_at": now(), "labels": FIT_LABELS, "features": FIT_FEATURES,
              "split_sizes": {"train": len(tr), "val": len(va), "test": len(te)}, "comparison": table.to_dict(orient="records"),
              "baselines": base, "selected_model": best, "final_test_metrics": final, "confusion_matrix": cm.tolist(),
              "permutation_importance_val": [{"feature": f, "importance": float(v)} for f, v in importance],
              "note": "Predicts the dataset's fit label from resume/JD features. It is not a hiring probability."}
    if save:
        joblib.dump({"pipeline": pipe, "features": FIT_FEATURES, "labels": FIT_LABELS, "model_name": best, "trained_at": now()},
                    MODELS / "fit_classifier.pkl")
        save_json(report, EVAL / "fit_model_report.json")
        table.drop(columns=["best_params"]).to_csv(EVAL / "fit_model_comparison.csv", index=False)
        _plot(table, importance, cm)
    report["_objects"] = {"pipeline": pipe, "fitted": fitted, "splits": (tr, va, te)}
    return report


def _plot(table, importance, cm):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import seaborn as sns
    fig, axes = plt.subplots(1, 3, figsize=(17, 4.5))
    table.set_index("model")[["val_f1_macro", "test_f1_macro", "test_accuracy"]].plot.barh(ax=axes[0])
    axes[0].set_title("Fit classifier comparison")
    f, v = zip(*importance[:12])
    axes[1].barh(f[::-1], v[::-1])
    axes[1].set_title("Permutation importance (validation)")
    sns.heatmap(cm, annot=True, fmt="d", xticklabels=FIT_LABELS, yticklabels=FIT_LABELS, cmap="Blues", ax=axes[2], cbar=False)
    axes[2].set_title("Selected model: confusion matrix (test)")
    fig.tight_layout()
    fig.savefig(FIGURES / "fit_model.png", dpi=130)
    plt.close(fig)


if __name__ == "__main__":
    run()
