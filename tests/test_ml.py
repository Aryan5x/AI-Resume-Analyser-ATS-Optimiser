"""Model artifacts: loading, integrity checks, predictions, similarity, ATS scoring, rewriting guard."""
from __future__ import annotations

import json
import math
import shutil

import pytest
from conftest import JD_BACKEND, ROOT, SYNTH

from app.ml.ats import ATSScorer, DEFAULT_WEIGHTS, ats_score_from_components
from app.ml.features import FIT_FEATURES, compute_match_features
from app.ml.predict import predict_domain, predict_fit
from app.ml.registry import ModelRegistry
from app.services.rewriter import guard, rule_rewrite

MODELS = ROOT / "models"


@pytest.fixture(scope="module")
def reg():
    r = ModelRegistry(MODELS).load()
    assert r.status()["ready"], r.status()
    return r


def text(name):
    return (SYNTH / f"{name}.txt").read_text(encoding="utf-8")


def test_all_artifacts_load_and_hashes_verify(reg):
    st = {a["name"]: a for a in reg.status()["artifacts"]}
    for name in ("resume_classifier", "tfidf_vectorizer", "similarity_model", "word2vec", "sbert",
                 "fit_classifier", "ats_scoring_config", "skill_extractor", "job_market_profiles"):
        assert st[name]["loaded"], (name, st[name]["error"])


def test_tampered_or_untracked_pickle_is_refused(tmp_path):
    shutil.copy(MODELS / "tfidf_vectorizer.pkl", tmp_path / "tfidf_vectorizer.pkl")
    meta = json.loads((MODELS / "model_metadata.json").read_text())
    meta["artifacts"]["tfidf_vectorizer"]["sha256"] = "0" * 64
    (tmp_path / "model_metadata.json").write_text(json.dumps(meta))
    (tmp_path / "resume_classifier.pkl").write_bytes(b"not tracked")  # present but hash differs
    r = ModelRegistry(tmp_path, load_sbert=False).load()
    st = {a["name"]: a for a in r.status()["artifacts"]}
    assert not st["tfidf_vectorizer"]["loaded"] and "SHA-256 mismatch" in st["tfidf_vectorizer"]["error"]
    assert not st["resume_classifier"]["loaded"]
    assert not st["fit_classifier"]["loaded"] and "not found" in st["fit_classifier"]["error"]
    assert r.status()["ready"] is False  # missing artifacts are reported, not fatal


def test_classifier_predicts_a_sensible_domain(reg):
    out = predict_domain(reg.get("resume_classifier"), text("C_tailored_backend_java_engineer"))
    assert out["label"] in reg.get("resume_classifier")["labels"]
    assert abs(sum(t["probability"] for t in out["top"]) - 1) < 0.5 and out["confidence"] > 0
    tech = {"Java Developer", "Python Developer", "Data Science", "Information Technology", "DevOps", "Testing",
            "React Developer", "Web Designing", "Network Security Engineer", "DotNet Developer", "SQL Developer", "Database", "ETL Developer", "Blockchain", "SAP Developer"}
    assert out["top"][0]["label"] in tech or out["top"][1]["label"] in tech


def test_similarity_ranks_relevant_job_higher(reg):
    eng = reg.engine()
    resume = text("A_tailored_backend_engineer")
    good = eng.score(resume, JD_BACKEND)
    bad = eng.score(resume, "Registered nurse for hospital ward. Patient care, medication administration, clinical documentation, CPR certification.")
    assert 0 <= bad["score"] <= 1 and 0 <= good["score"] <= 1
    assert good["score"] > bad["score"] and good["raw"]["tfidf"] > bad["raw"]["tfidf"]


def test_features_and_fit_prediction(reg):
    f = compute_match_features(text("A_tailored_backend_engineer"), JD_BACKEND, reg.engine(), reg.tfidf)
    for k in FIT_FEATURES:
        assert k in f
    assert 0 <= f["required_coverage"] <= 1 and "Python" in f["_detail"]["required"]["matched"]
    fit = predict_fit(reg.get("fit_classifier"), f)
    assert fit["label"] in ("No Fit", "Potential Fit", "Good Fit")
    assert abs(sum(fit["probabilities"].values()) - 1) < 1e-6


def test_ats_score_in_range_and_ranks_tailored_above_degraded(reg):
    scorer = ATSScorer(reg.ats_config)
    eng = reg.engine()
    s = {v: scorer.score(compute_match_features(text(v), JD_BACKEND, eng, reg.tfidf))["overall"]
         for v in ("A_tailored_backend_engineer", "A_baseline", "A_sparse", "A_unstructured")}
    assert all(0 <= x <= 100 for x in s.values())
    assert s["A_tailored_backend_engineer"] > s["A_sparse"] and s["A_tailored_backend_engineer"] > s["A_unstructured"]


def test_ats_renormalises_weights_for_missing_components():
    full = {k: 0.5 for k in DEFAULT_WEIGHTS}
    assert ats_score_from_components(full, DEFAULT_WEIGHTS) == pytest.approx(50)
    partial = dict(full, education=math.nan, preferred_skills=math.nan)
    assert ats_score_from_components(partial, DEFAULT_WEIGHTS) == pytest.approx(50)
    assert ats_score_from_components({k: 1.0 for k in DEFAULT_WEIGHTS}, DEFAULT_WEIGHTS) == pytest.approx(100)


def test_fabrication_guard_blocks_invented_numbers_and_skills():
    resume = "Built a REST API in Python with FastAPI and PostgreSQL."
    original = "Worked on the backend APIs."
    assert guard(original, "Developed backend APIs in Python and FastAPI.", resume) == []
    issues = guard(original, "Developed backend APIs serving 10,000 users with 40% lower latency.", resume)
    assert any("numbers" in i for i in issues)
    issues = guard(original, "Developed backend APIs on Kubernetes with Kafka.", resume)
    assert any("Kubernetes" in i for i in issues)


def test_rule_rewrite_strengthens_verbs_without_new_facts():
    alts = rule_rewrite("responsible for building the REST APIs using various tools", jd_skills=["REST APIs"])
    assert alts and alts[0]["text"].startswith("Owned")
    for a in alts:
        assert guard("responsible for building the REST APIs using various tools", a["text"], "REST APIs Python") == []
