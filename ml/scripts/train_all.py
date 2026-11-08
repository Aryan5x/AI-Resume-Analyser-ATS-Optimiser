"""
Regenerate ALL model artifacts in models/ and the evaluation reports in ml/evaluation/.

    python ml/scripts/train_all.py            # everything
    python ml/scripts/train_all.py --only classifier similarity

Steps (in dependency order)
  skills      -> skill_extractor.pkl            (taxonomy + rules; evaluated on annotated set)
  classifier  -> resume_classifier.pkl          (5+ algorithms compared, best exported)
  similarity  -> tfidf_vectorizer.pkl, word2vec.kv, similarity_model.pkl, sbert/
  fit         -> fit_classifier.pkl             (needs similarity artifacts)
  ats         -> ats_scoring_config.pkl         (needs fit features)
  market      -> job_market_profiles.pkl

Every exported file is hashed into models/model_metadata.json; the API refuses
to unpickle files whose hash does not match.
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from ml.training.common import register_artifact  # noqa: E402

STEPS = ["skills", "classifier", "similarity", "fit", "ats", "market"]


def step_skills():
    from ml.training import evaluate_skills
    r = evaluate_skills.run()
    best = r["comparison"][-1]
    register_artifact("skill_extractor", "skill_extractor.pkl", "config", version=r["taxonomy_version"],
                      description="Skill taxonomy + matching rules (spaCy PhraseMatcher is rebuilt from it at load time)",
                      metrics={"precision": best["precision"], "recall": best["recall"], "f1": best["f1"]},
                      evaluated_on="ml/datasets/annotations/skill_gold.json")


def step_classifier():
    from ml.training import train_classifier
    r = train_classifier.run()
    register_artifact("resume_classifier", "resume_classifier.pkl", "trained", version="1.0.0",
                      algorithm=r["selected_model"], params=r["selected_params"], trained_on="Resume Atlas (MIT)",
                      labels=len(r["labels"]), metrics=r["final_test_metrics"], selection=r["selection_metric"])


def step_similarity():
    from ml.training import train_similarity
    r = train_similarity.run()
    cfg = r["_objects"]["config"]
    best = next(x for x in r["comparison"] if x["method"] == r["selected"])
    register_artifact("tfidf_vectorizer", "tfidf_vectorizer.pkl", "trained", trained_on="Resume Atlas + fit-dataset train split",
                      vocabulary=len(r["_objects"]["tfidf"].vocabulary_))
    register_artifact("word2vec", "word2vec.kv", "trained", trained_on="Resume Atlas + fit-dataset train split",
                      vocabulary=len(r["_objects"]["w2v"].key_to_index), format="gensim KeyedVectors")
    register_artifact("similarity_model", "similarity_model.pkl", "config", method=cfg["method"], selected=r["selected"],
                      metrics={k.replace("test_", ""): v for k, v in best.items() if k.startswith("test_")})
    register_artifact("sbert", "sbert", "pretrained", model=cfg["sbert_model"], format="sentence-transformers directory",
                      note="Pretrained weights, not trained on project data")


def step_fit():
    from ml.training import train_fit_model
    r = train_fit_model.run()
    register_artifact("fit_classifier", "fit_classifier.pkl", "trained", algorithm=r["selected_model"],
                      trained_on="resume-job-description-fit (train split)", metrics=r["final_test_metrics"],
                      baselines=r["baselines"], note=r["note"])


def step_ats():
    from ml.training import tune_ats
    r = tune_ats.run()
    register_artifact("ats_scoring_config", "ats_scoring_config.pkl", "config", version=r["version"], weights=r["weights"],
                      selected=r["selected"], validation_test_spearman=r["validation"][r["selected"]]["test"]["spearman"])


def step_market():
    from ml.training import build_market_profiles
    r = build_market_profiles.run()
    register_artifact("job_market_profiles", "job_market_profiles.pkl", "data", sources=r["sources"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", choices=STEPS)
    args = ap.parse_args()
    for s in args.only or STEPS:
        t0 = time.time()
        print(f"\n===== {s} =====", flush=True)
        globals()[f"step_{s}"]()
        print(f"----- {s} done in {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
