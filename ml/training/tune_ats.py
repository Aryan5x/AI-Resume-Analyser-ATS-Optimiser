"""
ATS scoring engine: empirical validation of the component weights.

1. Score every labelled pair with the DEFAULT weights (30/15/20/15/10/5/5).
2. Local search: sample weight vectors from a Dirichlet centred on the defaults
   (concentration 40 keeps them interpretable) and keep the one with the best
   VALIDATION Spearman vs. the fit label.
3. Adopt the tuned weights only if they beat the defaults on validation by
   >= 0.01 Spearman; report both on the held-out test split.
4. Robustness check on the synthetic resume variants: tailored versions should
   outscore degraded ones for the same job description.

Exports models/ats_scoring_config.pkl.
"""
from __future__ import annotations

import joblib
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.metrics import roc_auc_score

try:
    from ml.training.common import DATA_SYNTH, EVAL, FIGURES, MODELS, SEED, now, save_json, seed_everything
    from ml.training.train_fit_model import build_features, splits
    from ml.training.train_similarity import precision_at_k
except ImportError:
    from common import DATA_SYNTH, EVAL, FIGURES, MODELS, SEED, now, save_json, seed_everything
    from train_fit_model import build_features, splits
    from train_similarity import precision_at_k

from app.ml.ats import COMPONENT_SOURCE, DEFAULT_WEIGHTS, ats_score_from_components  # noqa: E402

KEYS = list(DEFAULT_WEIGHTS)


def scores_for(df: pd.DataFrame, weights: dict) -> np.ndarray:
    comps = df[[COMPONENT_SOURCE[k] for k in KEYS]].to_numpy(dtype=float)
    w = np.array([weights[k] for k in KEYS])
    mask = ~np.isnan(comps)
    num = np.nansum(comps * w, axis=1)
    den = (mask * w).sum(axis=1)
    return 100 * num / np.where(den == 0, 1, den)


def evaluate(df: pd.DataFrame, s: np.ndarray) -> dict:
    y = df.y.values
    gm = y != 1
    return {"spearman": float(spearmanr(s, y).statistic), "auc_good_vs_no": float(roc_auc_score(y[gm] == 2, s[gm])),
            "p_at_5": precision_at_k(df, s, 5), "mean_score_by_label": {int(k): float(v) for k, v in pd.Series(s).groupby(y).mean().items()}}
t

def search(train_val: pd.DataFrame, n: int = 4000, concentration: float = 40.0, seed: int = SEED) -> tuple[dict, float, list]:
    rng = np.random.default_rng(seed)
    base = np.array([DEFAULT_WEIGHTS[k] for k in KEYS])
    best_w, best_rho, trace = base, spearmanr(scores_for(train_val, dict(zip(KEYS, base))), train_val.y).statistic, []
    for _ in range(n):
        w = rng.dirichlet(base * concentration)
        rho = spearmanr(scores_for(train_val, dict(zip(KEYS, w))), train_val.y).statistic
        trace.append(rho)
        if rho > best_rho:
            best_w, best_rho = w, rho
    return {k: round(float(v), 4) for k, v in zip(KEYS, best_w)}, float(best_rho), trace


def synthetic_robustness(engine, vectorizer, weights: dict, stuffing_penalty: float = 0.12) -> pd.DataFrame:
    """Score every synthetic variant against JDs written for its profile's target roles."""
    from app.ml.ats import ATSScorer
    from app.ml.features import compute_match_features
    jds = {
        "backend_engineer": "Backend Software Engineer. Requirements: Python, FastAPI or Django, PostgreSQL, REST APIs, Git, Docker. Build and maintain backend services and databases. Bachelor's degree in Computer Science.",
        "ml_engineer": "Machine Learning Engineer. Requirements: Python, machine learning, NLP, scikit-learn, Pandas, NumPy, LLMs. Build and deploy ML models and AI tools. Nice to have: PyTorch, FastAPI.",
        "security_engineer": "Software Engineer, Security. Requirements: Java, cryptography, network security, TCP/IP, secure protocols. Design end-to-end encrypted systems. Bachelor's degree.",
        "frontend_engineer": "Frontend Engineer. Requirements: React, Next.js, TypeScript, JavaScript, HTML, CSS, Tailwind CSS. Build performant user interfaces. Nice to have: Figma, SEO.",
        "security_analyst": "Application Security Analyst. Requirements: application security, OWASP, Burp Suite, Wireshark, security testing, penetration testing. Nice to have: JWT, OAuth.",
        "fullstack_developer": "Full-Stack Developer. Requirements: React, Node.js, Express.js, MongoDB, MySQL, REST APIs, Docker. Nice to have: GitHub Actions, Nginx, AWS.",
        "ml_cv_engineer": "Computer Vision Engineer. Requirements: Python, OpenCV, computer vision, machine learning, NumPy, MediaPipe, real-time inference. Bachelor's degree in Computer Science.",
        "backend_java_engineer": "Backend Engineer (Java). Requirements: Java, REST APIs, Apache Kafka, SQL, Git, event-driven architecture. Nice to have: Spring Boot, Docker.",
        "android_developer": "Android Developer. Requirements: Java, Android development, Android Studio, REST APIs, Firebase. Build mobile app UIs. Nice to have: Kotlin.",
    }
    man = pd.read_csv(DATA_SYNTH / "manifest.csv")
    targets = man[man.variant == "tailored"][["profile", "target_role"]].drop_duplicates()
    scorer = ATSScorer({"weights": weights, "stuffing_penalty": stuffing_penalty})
    rows = []
    for _, t in targets.iterrows():
        jd = jds[t.target_role]
        for _, v in man[man.profile == t.profile].iterrows():
            if v.variant == "tailored" and v.target_role != t.target_role:
                continue  # only the version tailored to THIS role
            text = (DATA_SYNTH / "resumes" / f"{v.id}.txt").read_text(encoding="utf-8")
            f = compute_match_features(text, jd, engine, vectorizer)
            s = scorer.score(f)
            rows.append({"profile": t.profile, "job": t.target_role, "variant": v.variant, "tier": v.expected_tier,
                         "ats": s["overall"], "ats_without_penalty": s["overall"] + sum(p["points"] for p in s["penalties"])})
    return pd.DataFrame(rows)


def run(save: bool = True, verbose: bool = True, robustness: bool = True) -> dict:
    seed_everything()
    feat = build_features(verbose=verbose)
    tr, va, te = splits(feat)
    default = {"val": evaluate(va, scores_for(va, DEFAULT_WEIGHTS)), "test": evaluate(te, scores_for(te, DEFAULT_WEIGHTS))}
    tuned_w, _, trace = search(tr)
    tuned = {"val": evaluate(va, scores_for(va, tuned_w)), "test": evaluate(te, scores_for(te, tuned_w))}
    adopt = tuned["val"]["spearman"] - default["val"]["spearman"] >= 0.01
    weights = tuned_w if adopt else dict(DEFAULT_WEIGHTS)
    # per-component Spearman (how informative each component is on its own)
    single = {k: float(spearmanr(va[COMPONENT_SOURCE[k]], va.y, nan_policy="omit").statistic) for k in KEYS}
    if verbose:
        print("default val/test Spearman:", round(default["val"]["spearman"], 4), round(default["test"]["spearman"], 4))
        print("tuned   val/test Spearman:", round(tuned["val"]["spearman"], 4), round(tuned["test"]["spearman"], 4))
        print("adopted:", "tuned" if adopt else "default", weights)
        print("component Spearman (val):", {k: round(v, 3) for k, v in single.items()})

    rob = None
    if robustness:
        from app.ml.registry import ModelRegistry
        reg = ModelRegistry(MODELS, verify_hashes=False).load()
        rob = synthetic_robustness(reg.engine(), reg.tfidf, weights)
        if verbose:
            print(rob.groupby("variant").ats.mean().sort_values(ascending=False).round(1).to_string())

    config = {"version": "1.1.0" if adopt else "1.0.0", "created_at": now(), "weights": weights,
              "default_weights": dict(DEFAULT_WEIGHTS), "selected": "tuned" if adopt else "default",
              "stuffing_penalty": 0.12,
              "rating_bands": {"Excellent": 80, "Good": 65, "Fair": 50},
              "validation": {"default": default, "tuned": tuned, "component_spearman_val": single,
                             "method": "Dirichlet local search around defaults (n=4000, concentration=40) on train; adopted if val Spearman +0.01"}}
    report = {**config, "task": "ats_weight_validation"}
    if rob is not None:
        report["synthetic_robustness"] = {"mean_by_variant": rob.groupby("variant").ats.mean().round(2).to_dict(),
                                          "mean_by_variant_without_stuffing_penalty": rob.groupby("variant").ats_without_penalty.mean().round(2).to_dict(),
                                          "spearman_tier_vs_score": float(spearmanr(rob.tier, rob.ats).statistic),
                                          "rows": rob.to_dict(orient="records")}
    if save:
        joblib.dump(config, MODELS / "ats_scoring_config.pkl")
        save_json(report, EVAL / "ats_validation_report.json")
        _plot(va, weights, trace, rob)
    report["_objects"] = {"splits": (tr, va, te), "robustness": rob}
    return report


def _plot(va, weights, trace, rob):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import seaborn as sns
    fig, axes = plt.subplots(1, 3, figsize=(17, 4.5))
    s = scores_for(va, weights)
    sns.boxplot(x=va.label, y=s, order=["No Fit", "Potential Fit", "Good Fit"], ax=axes[0])
    axes[0].set_title("ATS score by human fit label (validation)")
    axes[0].set_ylabel("ATS score")
    axes[1].hist(trace, bins=40)
    axes[1].set_title("Weight search: train Spearman of sampled weight vectors")
    if rob is not None:
        order = rob.groupby("variant").ats.mean().sort_values(ascending=False).index
        sns.barplot(data=rob, x="ats", y="variant", order=order, ax=axes[2], errorbar=None)
        axes[2].set_title("Synthetic variants: mean ATS score")
    fig.tight_layout()
    fig.savefig(FIGURES / "ats_validation.png", dpi=130)
    plt.close(fig)


if __name__ == "__main__":
    run()
//yeha
