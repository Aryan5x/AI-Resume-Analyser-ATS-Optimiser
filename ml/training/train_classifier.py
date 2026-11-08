"""
Resume domain classification: compare 5 algorithms on Resume Atlas (MIT).

Protocol
  * exact + normalised duplicate removal, label-conflict removal, short-text removal
  * stratified 70/15/15 train/validation/test split (seed 42)
  * TF-IDF (1-2 grams) fitted on TRAIN only
  * per-model hyper-parameter search: 3-fold stratified CV on train
  * model selection on VALIDATION macro-F1
  * winner refitted on train+validation, reported once on TEST
  * export: models/resume_classifier.pkl  (raw text -> label pipeline)
"""
from __future__ import annotations

import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.feature_selection import SelectKBest, chi2
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, confusion_matrix, precision_recall_fscore_support
from sklearn.model_selection import GridSearchCV, StratifiedKFold, train_test_split
from sklearn.naive_bayes import ComplementNB, MultinomialNB
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, LabelEncoder
from sklearn.svm import LinearSVC

try:
    from ml.training.common import DATA_PROCESSED, FIGURES, MODELS, SEED, EVAL, load_resume_atlas, save_json, seed_everything, now
except ImportError:  # executed as a script from ml/training
    from common import DATA_PROCESSED, FIGURES, MODELS, SEED, EVAL, load_resume_atlas, save_json, seed_everything, now

from app.ml.utils import to_dense_float32  # noqa: E402
from app.nlp.preprocess import PREPROCESS_VERSION, normalize_batch, normalize_for_model  # noqa: E402

TFIDF_PARAMS = dict(ngram_range=(1, 2), min_df=2, max_df=0.9, sublinear_tf=True, max_features=60000)


def load_and_clean(min_chars: int = 200) -> tuple[pd.DataFrame, dict]:
    df = load_resume_atlas()
    rep = {"rows_raw": len(df), "categories": int(df.category.nunique()), "missing_values": int(df.isna().sum().sum())}
    df = df.dropna(subset=["text", "category"])
    df["text"] = df["text"].astype(str)
    df["norm_key"] = df["text"].str.lower().str.replace(r"\s+", " ", regex=True).str.strip()
    conflicts = df.groupby("norm_key")["category"].nunique()
    conflict_keys = set(conflicts[conflicts > 1].index)
    rep["label_conflicts_removed"] = int(df["norm_key"].isin(conflict_keys).sum())
    df = df[~df["norm_key"].isin(conflict_keys)]
    before = len(df)
    df = df.drop_duplicates("norm_key")
    rep["duplicates_removed"] = before - len(df)
    before = len(df)
    df = df[df["text"].str.len() >= min_chars]
    rep["short_removed"] = before - len(df)
    rep["rows_clean"] = len(df)
    return df.drop(columns="norm_key").reset_index(drop=True), rep


def normalized_texts(df: pd.DataFrame) -> pd.Series:
    """Cache of normalize_for_model(text), keyed by preprocessing version."""
    cache = DATA_PROCESSED / f"atlas_normalized_v{PREPROCESS_VERSION}.joblib"
    if cache.exists():
        stored = joblib.load(cache)
        if len(stored) == len(df) and stored.index.equals(df.index):
            return stored
    s = pd.Series([normalize_for_model(t) for t in df["text"]], index=df.index)
    joblib.dump(s, cache)
    return s


def split(df: pd.DataFrame):
    tr, tmp = train_test_split(df, test_size=0.30, stratify=df["category"], random_state=SEED)
    va, te = train_test_split(tmp, test_size=0.50, stratify=tmp["category"], random_state=SEED)
    return tr, va, te


def candidates(use_gpu: bool = False) -> dict:
    """name -> (estimator, param_grid, needs_feature_selection, needs_dense_input)"""
    from xgboost import XGBClassifier
    return {
        "Logistic Regression": (LogisticRegression(max_iter=3000, class_weight="balanced", random_state=SEED),
                                {"C": [3.0, 10.0, 30.0]}, False, False),
        "Multinomial Naive Bayes": (MultinomialNB(), {"alpha": [0.01, 0.05, 0.2]}, False, False),
        "Complement Naive Bayes": (ComplementNB(), {"alpha": [0.05, 0.2, 0.5]}, False, False),
        "Linear SVM": (LinearSVC(class_weight="balanced", random_state=SEED), {"C": [0.1, 0.5, 1.0]}, False, False),
        "Random Forest": (RandomForestClassifier(n_estimators=400, class_weight="balanced_subsample", n_jobs=-1,
                                                 random_state=SEED), {"max_features": ["sqrt", 0.05]}, True, False),
        # GPU 'hist' mis-handles sparse CSR in this xgboost build (validated: 30% vs 84% acc on CPU), so feed dense float32
        "XGBoost": (XGBClassifier(n_estimators=250, learning_rate=0.15, max_depth=6, subsample=0.8, colsample_bytree=0.5,
                                  tree_method="hist", device="cuda" if use_gpu else "cpu", random_state=SEED,
                                  eval_metric="mlogloss", n_jobs=-1), {"max_depth": [6]}, True, True),
    }


def _steps(est, select: bool, dense: bool, k: int = 8000) -> list:
    steps = [("select", SelectKBest(chi2, k=k))] if select else []
    if dense:
        steps.append(("dense", FunctionTransformer(to_dense_float32)))
    return steps + [("clf", est)]


def metrics(y_true, y_pred) -> dict:
    p, r, f, _ = precision_recall_fscore_support(y_true, y_pred, average="macro", zero_division=0)
    _, _, fw, _ = precision_recall_fscore_support(y_true, y_pred, average="weighted", zero_division=0)
    return {"accuracy": accuracy_score(y_true, y_pred), "precision_macro": p, "recall_macro": r, "f1_macro": f, "f1_weighted": fw}


def run(save: bool = True, verbose: bool = True) -> dict:
    seed_everything()
    df, clean_report = load_and_clean()
    df["norm"] = normalized_texts(df)
    tr, va, te = split(df)
    le = LabelEncoder().fit(df["category"])
    ytr, yva, yte = le.transform(tr.category), le.transform(va.category), le.transform(te.category)

    vec = TfidfVectorizer(**TFIDF_PARAMS)
    Xtr = vec.fit_transform(tr["norm"])
    Xva, Xte = vec.transform(va["norm"]), vec.transform(te["norm"])
    try:
        import torch
        gpu = torch.cuda.is_available()
    except ImportError:
        gpu = False

    results, fitted = [], {}
    cv = StratifiedKFold(n_splits=3, shuffle=True, random_state=SEED)
    for name, (est, grid, select, dense) in candidates(gpu).items():
        t0 = time.time()
        pipe = Pipeline(_steps(est, select, dense))
        gs = GridSearchCV(pipe, {f"clf__{k}": v for k, v in grid.items()}, scoring="f1_macro", cv=cv,
                          n_jobs=1 if name in ("Random Forest", "XGBoost") else -1, refit=True)
        gs.fit(Xtr, ytr)
        train_s = time.time() - t0
        t1 = time.time()
        pva = gs.predict(Xva)
        infer_ms = 1000 * (time.time() - t1) / Xva.shape[0]
        m_va, m_te = metrics(yva, pva), metrics(yte, gs.predict(Xte))
        results.append({"model": name, "best_params": {k.replace("clf__", ""): v for k, v in gs.best_params_.items()},
                        "cv_f1_macro": gs.best_score_, **{f"val_{k}": v for k, v in m_va.items()},
                        **{f"test_{k}": v for k, v in m_te.items()}, "train_seconds": train_s, "infer_ms_per_doc": infer_ms})
        fitted[name] = gs.best_estimator_
        if verbose:
            print(f"{name:26s} cv={gs.best_score_:.4f} val_f1={m_va['f1_macro']:.4f} val_acc={m_va['accuracy']:.4f} ({train_s:.0f}s)")

    table = pd.DataFrame(results).sort_values("val_f1_macro", ascending=False).reset_index(drop=True)
    best_name = table.iloc[0]["model"]
    best_params = table.iloc[0]["best_params"]

    # refit the winner on train+validation, evaluate ONCE on test
    trva = pd.concat([tr, va])
    vec_final = TfidfVectorizer(**TFIDF_PARAMS)
    X_trva = vec_final.fit_transform(trva["norm"])
    est, _, select, dense = candidates(gpu)[best_name]
    est.set_params(**best_params)
    y_trva = le.transform(trva.category)
    head = Pipeline([("normalize", FunctionTransformer(normalize_batch)), ("tfidf", vec_final)])
    tail = Pipeline(_steps(est, select, dense))
    calibrated = not hasattr(est, "predict_proba")
    if calibrated:  # LinearSVC has no probabilities: Platt-scale it (3-fold) so the app can show confidences
        from sklearn.calibration import CalibratedClassifierCV
        tail = CalibratedClassifierCV(tail, cv=3, method="sigmoid")
    tail.fit(X_trva, y_trva)
    if hasattr(est, "device"):  # trained on GPU, served on CPU
        for e in ([c.estimator for c in tail.calibrated_classifiers_] if calibrated else [tail]):
            e.named_steps["clf"].set_params(device="cpu")
    final = Pipeline(head.steps + [("model", tail)])

    raw_pred = final.predict(te["text"].tolist())
    final_test = metrics(yte, raw_pred)
    cm = confusion_matrix(yte, raw_pred)
    if verbose:
        print(f"\nSelected: {best_name} -> test macro-F1 {final_test['f1_macro']:.4f}, accuracy {final_test['accuracy']:.4f}")

    out = {
        "task": "resume_classification", "created_at": now(), "dataset": "resume_atlas", "cleaning": clean_report,
        "split_sizes": {"train": len(tr), "val": len(va), "test": len(te)}, "labels": le.classes_.tolist(),
        "class_distribution": df["category"].value_counts().to_dict(), "tfidf_params": {**TFIDF_PARAMS, "ngram_range": [1, 2]},
        "comparison": table.to_dict(orient="records"), "selected_model": best_name, "selected_params": best_params,
        "probability_calibration": "sigmoid (Platt), 3-fold" if calibrated else "native predict_proba",
        "selection_metric": "validation macro-F1", "final_test_metrics": final_test,
        "confusion_matrix": cm.tolist(), "seed": SEED,
    }
    if save:
        joblib.dump({"pipeline": final, "labels": le.classes_.tolist(), "model_name": best_name,
                     "preprocess_version": PREPROCESS_VERSION, "trained_at": now()}, MODELS / "resume_classifier.pkl")
        save_json(out, EVAL / "classification_report.json")
        table.drop(columns=["best_params"]).to_csv(EVAL / "classification_comparison.csv", index=False)
        _plot(table, cm, le.classes_)
    out["_objects"] = {"pipeline": final, "fitted": fitted, "vectorizer": vec, "splits": (tr, va, te), "label_encoder": le}
    return out


def _plot(table: pd.DataFrame, cm: np.ndarray, labels) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import seaborn as sns
    fig, ax = plt.subplots(figsize=(8, 4))
    t = table.set_index("model")[["val_accuracy", "val_f1_macro", "test_f1_macro"]]
    t.plot.barh(ax=ax)
    ax.set_xlim(0.5, 1.0)
    ax.set_title("Resume classification: model comparison")
    fig.tight_layout()
    fig.savefig(FIGURES / "classification_comparison.png", dpi=130)
    plt.close(fig)
    cmn = cm / cm.sum(axis=1, keepdims=True)
    fig, ax = plt.subplots(figsize=(14, 12))
    sns.heatmap(cmn, xticklabels=labels, yticklabels=labels, cmap="Blues", ax=ax, cbar=False)
    ax.set_title("Selected model: normalised confusion matrix (test)")
    fig.tight_layout()
    fig.savefig(FIGURES / "classification_confusion_matrix.png", dpi=110)
    plt.close(fig)


if __name__ == "__main__":
    run()
