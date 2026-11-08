"""
Builds the six project notebooks (code + explanations). Execute them afterwards with:

    python ml/notebooks/build_notebooks.py
    python -m nbconvert --to notebook --execute --inplace ml/notebooks/0*.ipynb

(or `python ml/notebooks/build_notebooks.py --execute`, which does both)
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import nbformat as nbf

HERE = Path(__file__).resolve().parent

SETUP = """import os, sys, warnings
from pathlib import Path
warnings.filterwarnings("ignore")
ROOT = Path.cwd().resolve().parents[1] if Path.cwd().name == "notebooks" else Path.cwd().resolve()
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "backend"))
import app  # sets USE_TF=0 so transformers uses PyTorch only
import numpy as np, pandas as pd, matplotlib.pyplot as plt, seaborn as sns
pd.set_option("display.max_colwidth", 120); pd.set_option("display.width", 160)
sns.set_theme(style="whitegrid", palette="deep")
%matplotlib inline
print("project root:", ROOT)"""


def md(s):
    return nbf.v4.new_markdown_cell(s.strip())


def code(s):
    return nbf.v4.new_code_cell(s.strip())


def save(name, cells):
    nb = nbf.v4.new_notebook()
    nb["cells"] = cells
    nb["metadata"] = {"kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"},
                      "language_info": {"name": "python"}}
    nbf.write(nb, HERE / name)
    print("wrote", name)


# =========================================================================== 01
save("01_resume_dataset_analysis.ipynb", [
    md("""# 01 · Resume dataset analysis
Exploratory data analysis of every dataset used by the project.

| Dataset | Source | Licence | Used for |
|---|---|---|---|
| **Resume Atlas** | [ahmedheakl/resume-atlas](https://huggingface.co/datasets/ahmedheakl/resume-atlas), Heakl et al. 2024 (arXiv:2406.18125) | MIT | Resume domain classification (43 categories), TF-IDF / Word2Vec corpus |
| **Resume-JD fit** | [cnamuangtoun/resume-job-description-fit](https://huggingface.co/datasets/cnamuangtoun/resume-job-description-fit) | not stated on card: academic, non-commercial use | Relevance labels for similarity evaluation, fit classifier, ATS weight validation |
| **data_jobs** | [lukebarousse/data_jobs](https://huggingface.co/datasets/lukebarousse/data_jobs) | Apache-2.0 | Real 2023 job postings: role / company skill frequencies (Pro features) |
| **Synthetic variants** | generated from 4 real resumes supplied by the project owner (pseudonymised) | project | Demo files, parser tests, ATS robustness check. **Never used for training.** |

Download everything with `python ml/scripts/download_datasets.py`."""),
    code(SETUP),
    md("## 1. Resume Atlas: loading and first look"),
    code("""from ml.training.common import load_resume_atlas
atlas = load_resume_atlas()
print(atlas.shape)
atlas.head(3)"""),
    md("## 2. Missing values, duplicates and label conflicts"),
    code("""print("missing values per column:\\n", atlas.isna().sum())
norm_key = atlas.text.str.lower().str.replace(r"\\s+", " ", regex=True).str.strip()
dups = norm_key.duplicated(keep=False)
conflicts = atlas.assign(k=norm_key).groupby("k").category.nunique()
print(f"exact duplicate texts: {atlas.text.duplicated().sum()}")
print(f"rows involved in duplicate groups: {dups.sum()}")
print(f"texts that appear with DIFFERENT labels (label conflicts): {(conflicts > 1).sum()}")"""),
    md("""**Cleaning decisions** (implemented in `ml/training/train_classifier.load_and_clean`):
* drop texts that occur with more than one label: they would teach contradictory targets;
* keep one copy of each duplicate: otherwise copies leak between train and test and inflate accuracy;
* drop near-empty texts (< 200 characters)."""),
    code("""from ml.training.train_classifier import load_and_clean
clean, report = load_and_clean()
pd.Series(report)"""),
    md("## 3. Class distribution"),
    code("""counts = clean.category.value_counts()
fig, ax = plt.subplots(figsize=(13, 8))
counts.sort_values().plot.barh(ax=ax, color="#4f46e5")
ax.set_title(f"Resume Atlas after cleaning: {len(clean):,} resumes, {counts.size} categories")
ax.set_xlabel("resumes"); plt.tight_layout(); plt.show()
print(f"largest/smallest class ratio: {counts.max() / counts.min():.1f}  (imbalance handled with class weights)")"""),
    md("## 4. Text length and vocabulary"),
    code("""clean["n_words"] = clean.text.str.split().str.len()
fig, axes = plt.subplots(1, 2, figsize=(14, 4))
clean.n_words.clip(upper=2500).hist(bins=60, ax=axes[0], color="#0ea5e9"); axes[0].set_title("Words per resume (clipped at 2,500)")
clean.groupby("category").n_words.median().sort_values().tail(15).plot.barh(ax=axes[1], color="#4f46e5"); axes[1].set_title("Median length, longest 15 categories")
plt.tight_layout(); plt.show()
clean.n_words.describe()"""),
    md("""**Observation.** Resume Atlas text is already lower-cased with punctuation and stop-words removed by the dataset authors
(e.g. `c++` appears as `c c`). Our own normaliser (`app.nlp.preprocess.normalize_for_model`) is applied to both training
text and live resumes, so the classifier sees the same representation either way."""),
    code("""from app.nlp.preprocess import normalize_for_model
sample = clean.sample(1, random_state=1).iloc[0]
print(sample.category, "\\nRAW:", sample.text[:300], "\\nNORMALISED:", normalize_for_model(sample.text)[:300])"""),
    md("## 5. Most distinctive terms per category (chi-squared on TF-IDF)"),
    code("""from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.feature_selection import chi2
sub = clean[clean.category.isin(["Data Science", "Java Developer", "React Developer", "Network Security Engineer", "Accountant", "DevOps"])]
vec = TfidfVectorizer(max_features=20000, stop_words="english", min_df=3)
X = vec.fit_transform(sub.text); terms = np.array(vec.get_feature_names_out())
rows = {}
for cat in sub.category.unique():
    scores, _ = chi2(X, (sub.category == cat).values)
    rows[cat] = ", ".join(terms[np.argsort(-np.nan_to_num(scores))[:10]])
pd.Series(rows, name="top terms").to_frame()"""),
    md("## 6. Resume-JD fit dataset: the relevance labels"),
    code("""from ml.training.common import load_fit_dataset
fit_tr, fit_te = load_fit_dataset()
print("train", fit_tr.shape, " test", fit_te.shape)
pd.concat([fit_tr.label.value_counts().rename("train"), fit_te.label.value_counts().rename("test")], axis=1)"""),
    code("""print("unique resumes train/test:", fit_tr.resume_id.nunique(), fit_te.resume_id.nunique())
print("unique JDs     train/test:", fit_tr.jd_id.nunique(), fit_te.jd_id.nunique())
print("JDs shared between train and test:", len(set(fit_tr.jd_id) & set(fit_te.jd_id)))
print("resumes shared between train and test:", len(set(fit_tr.resume_id) & set(fit_te.resume_id)))"""),
    md("""The official test split holds out **job descriptions** (0 shared) while resumes repeat. We therefore create the
validation split **grouped by job description** as well (`jd_group_split`), so validation also measures generalisation to unseen jobs."""),
    code("""per_jd = fit_tr.groupby("jd_id").size()
fig, axes = plt.subplots(1, 2, figsize=(13, 4))
per_jd.hist(bins=30, ax=axes[0], color="#0ea5e9"); axes[0].set_title("Labelled resumes per job description")
sns.boxplot(x=fit_tr.label, y=fit_tr.resume_text.str.split().str.len().clip(upper=2000), order=["No Fit", "Potential Fit", "Good Fit"], ax=axes[1])
axes[1].set_title("Resume length by label"); axes[1].set_ylabel("words"); plt.tight_layout(); plt.show()"""),
    md("## 7. data_jobs: real 2023 job postings"),
    code("""import ast
jobs = pd.read_csv(ROOT / "ml/datasets/raw/data_jobs.csv", usecols=["job_title_short", "company_name", "job_skills", "job_country"])
print(jobs.shape, "| missing skills:", f"{jobs.job_skills.isna().mean():.1%}")
fig, axes = plt.subplots(1, 2, figsize=(15, 4.5))
jobs.job_title_short.value_counts().plot.barh(ax=axes[0], color="#4f46e5"); axes[0].set_title("Postings per role")
from collections import Counter
c = Counter(s for lst in jobs.job_skills.dropna().sample(100000, random_state=0) for s in ast.literal_eval(lst))
pd.Series(dict(c.most_common(20))).sort_values().plot.barh(ax=axes[1], color="#0ea5e9"); axes[1].set_title("Most requested skills (100k sample)")
plt.tight_layout(); plt.show()"""),
    md("## 8. Synthetic resume variants (clearly labelled synthetic data)"),
    code("""man = pd.read_csv(ROOT / "ml/datasets/synthetic/manifest.csv")
print((ROOT / "ml/datasets/synthetic/README.md").read_text()[:900])
man.pivot_table(index="variant", columns="profile", values="n_chars")"""),
    md("""## Summary
* Resume Atlas: **11,903** clean resumes in 43 categories after removing duplicates and label conflicts. Moderate class imbalance, handled with class weights.
* Fit dataset: 8,000 labelled pairs. Test split holds out JDs, so validation is grouped by JD too.
* data_jobs: 785k real postings that power the market-signal features in Pro.
* Synthetic variants are used only for demos, tests and robustness checks, never for training."""),
])

# =========================================================================== 02
save("02_resume_classification.ipynb", [
    md("""# 02 · Resume domain classification
Train and compare **Logistic Regression, Multinomial Naive Bayes, Complement Naive Bayes, Linear SVM, Random Forest and XGBoost**
on TF-IDF features, select the best on the validation set, and export it as `models/resume_classifier.pkl`.

Protocol (no leakage): stratified 70/15/15 split → TF-IDF fitted on train only → hyper-parameters by 3-fold stratified CV on
train → selection on validation macro-F1 → winner refitted on train+validation → reported once on test."""),
    code(SETUP),
    md("## 1. Data, cleaning and preprocessing"),
    code("""from ml.training.train_classifier import load_and_clean, normalized_texts, split, TFIDF_PARAMS, candidates, metrics, _steps
from ml.training.common import SEED, seed_everything
seed_everything()
df, rep = load_and_clean()
df["norm"] = normalized_texts(df)        # clean -> tokenize -> stop-words -> WordNet lemmatisation
tr, va, te = split(df)
print({k: len(v) for k, v in dict(train=tr, val=va, test=te).items()}, "| seed", SEED)
tr[["category", "norm"]].head(3)"""),
    md("## 2. TF-IDF feature extraction (fit on the training split only)"),
    code("""from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import LabelEncoder
le = LabelEncoder().fit(df.category)
ytr, yva, yte = le.transform(tr.category), le.transform(va.category), le.transform(te.category)
vec = TfidfVectorizer(**TFIDF_PARAMS)
Xtr = vec.fit_transform(tr.norm); Xva, Xte = vec.transform(va.norm), vec.transform(te.norm)
print("TF-IDF matrix:", Xtr.shape, "| params:", TFIDF_PARAMS)"""),
    md("""## 3. Candidate models and hyper-parameter search
`candidates()` defines every model and its grid. Class imbalance: `class_weight="balanced"` where supported.
Random Forest and XGBoost use the 8,000 best chi-squared features. XGBoost gets dense float32 input on the GPU,
because this xgboost build mis-handles sparse CSR input on CUDA (we verified 30% vs 84% accuracy; see the project log)."""),
    code("""import time, torch
from sklearn.model_selection import GridSearchCV, StratifiedKFold
from sklearn.pipeline import Pipeline
cv = StratifiedKFold(n_splits=3, shuffle=True, random_state=SEED)
results, fitted = [], {}
for name, (est, grid, select, dense) in candidates(torch.cuda.is_available()).items():
    t0 = time.time()
    gs = GridSearchCV(Pipeline(_steps(est, select, dense)), {f"clf__{k}": v for k, v in grid.items()},
                      scoring="f1_macro", cv=cv, n_jobs=1 if name in ("Random Forest", "XGBoost") else -1)
    gs.fit(Xtr, ytr)
    m_va = metrics(yva, gs.predict(Xva)); m_te = metrics(yte, gs.predict(Xte))
    results.append({"model": name, "best_params": gs.best_params_, "cv_f1": gs.best_score_,
                    **{f"val_{k}": v for k, v in m_va.items()}, **{f"test_{k}": v for k, v in m_te.items()}, "seconds": time.time() - t0})
    fitted[name] = gs.best_estimator_
    print(f"{name:25s} cv={gs.best_score_:.4f}  val_f1={m_va['f1_macro']:.4f}  ({time.time()-t0:.0f}s)")"""),
    md("## 4. Model comparison"),
    code("""table = pd.DataFrame(results).sort_values("val_f1_macro", ascending=False).reset_index(drop=True)
display(table[["model", "cv_f1", "val_accuracy", "val_precision_macro", "val_recall_macro", "val_f1_macro", "test_f1_macro", "seconds"]].round(4))
ax = table.set_index("model")[["val_accuracy", "val_f1_macro", "test_f1_macro"]].plot.barh(figsize=(9, 4.5))
ax.set_xlim(0.5, 0.95); ax.set_title("Validation / test performance"); plt.tight_layout(); plt.show()"""),
    md("## 5. Confusion matrix and per-class report of the best model (validation)"),
    code("""from sklearn.metrics import classification_report, confusion_matrix
best_name = table.iloc[0].model
pred = fitted[best_name].predict(Xva)
cm = confusion_matrix(yva, pred, normalize="true")
fig, ax = plt.subplots(figsize=(15, 13))
sns.heatmap(cm, xticklabels=le.classes_, yticklabels=le.classes_, cmap="Blues", ax=ax, cbar=False)
ax.set_title(f"{best_name}: normalised confusion matrix (validation)"); plt.tight_layout(); plt.show()
print(classification_report(yva, pred, target_names=le.classes_, digits=3))"""),
    md("""**Reading the confusion matrix.** Most confusion is between semantically close categories
(e.g. *Information Technology* vs *DevOps* vs *Network Security Engineer*, *Designing* vs *Digital Media*), which share skills."""),
    md("## 6. Best-model selection, final refit and export\nThe selected model is refitted on train+validation and wrapped in a single pipeline `raw text → label` that includes our normaliser, so the backend calls `predict_proba([resume_text])` directly."),
    code("""from ml.training import train_classifier
from ml.training.common import register_artifact
EXPORT = True   # writes models/resume_classifier.pkl and records its SHA-256 in models/model_metadata.json
out = train_classifier.run(save=EXPORT, verbose=False)
print("selected:", out["selected_model"], out["selected_params"], "| calibration:", out["probability_calibration"])
print("final TEST metrics:", {k: round(v, 4) for k, v in out["final_test_metrics"].items()})
if EXPORT:
    register_artifact("resume_classifier", "resume_classifier.pkl", "trained", algorithm=out["selected_model"],
                      params=out["selected_params"], trained_on="Resume Atlas (MIT)", labels=len(out["labels"]),
                      metrics=out["final_test_metrics"], selection=out["selection_metric"])"""),
    md("## 7. Reload the exported artifact and run inference"),
    code("""import joblib
bundle = joblib.load(ROOT / "models/resume_classifier.pkl")
resume = (ROOT / "ml/datasets/synthetic/resumes/C_tailored_ml_cv_engineer.txt").read_text()
proba = bundle["pipeline"].predict_proba([resume])[0]
top = np.argsort(-proba)[:5]
pd.DataFrame({"category": np.array(bundle["labels"])[top], "probability": proba[top].round(3)})"""),
])

# =========================================================================== 03
save("03_nlp_skill_extraction.ipynb", [
    md("""# 03 · NLP skill extraction and keyword analysis
Pipeline: text cleaning → tokenisation → lemmatisation → NER → taxonomy phrase matching with context rules → evidence typing → TF-IDF keywords.
Evaluated on a manually annotated set (`ml/datasets/annotations/skill_gold.json`)."""),
    code(SETUP),
    md("## 1. Text cleaning"),
    code("""from app.nlp.preprocess import normalize_unicode, clean_text, tokenize, lemmatize_tokens, normalize_for_model
raw = (ROOT / "ml/datasets/synthetic/resumes/B_improved.txt").read_text()[:700]
print("RAW:\\n", raw[:400]); print("\\nCLEAN:\\n", clean_text(raw)[:400])"""),
    md("## 2. Tokenisation and lemmatisation (NLTK) vs spaCy tokens"),
    code("""from app.nlp.skills import get_nlp
sent = "Built REST APIs with Node.js and deployed containers using Docker; designing databases in PostgreSQL."
toks = tokenize(clean_text(sent))
print("NLTK-style tokens :", toks)
print("lemmatised        :", lemmatize_tokens(toks))
nlp = get_nlp()
print("spaCy tokens      :", [t.text for t in nlp.make_doc(sent)])"""),
    md("## 3. Named Entity Recognition (spaCy `en_core_web_sm`)\nNER finds names, organisations, places and dates. It's useful for parsing, but on its own it's a poor skill detector (see the evaluation below)."),
    code("""doc = nlp((ROOT / "ml/datasets/synthetic/resumes/C_improved.txt").read_text()[:1200])
pd.DataFrame([(e.text, e.label_) for e in doc.ents], columns=["entity", "label"]).drop_duplicates().head(20)"""),
    md("## 4. Taxonomy + PhraseMatcher with context rules"),
    code("""from app.nlp.skills import get_skill_extractor, load_taxonomy
tax = load_taxonomy(); ex = get_skill_extractor()
print(f"taxonomy v{tax['version']}: {len(ex.skills)} skills, {len(ex.alias_to_skill)} surface forms, "
      f"{len(tax['ambiguous']) + len(tax['ambiguous_aliases'])} ambiguity rules")
pd.Series({c["label"]: len(c["skills"]) for c in tax["categories"].values()}).sort_values().plot.barh(figsize=(8, 5), color="#4f46e5", title="Skills per category"); plt.show()"""),
    code("""examples = ["Built microservices in Go and Python", "Let's go over the plan and go the extra mile",
            "You will excel at building React Native apps", "Advanced Excel and SQL reporting",
            "No experience with Docker is required", "SkillsQuickBooks Data WarehousingSQL Reporting (PDF-merged words)",
            "Statistical modeling in R and ggplot", "Implemented CNN models with PyTorch on AWS SageMaker"]
pd.DataFrame({"text": examples, "skills": [sorted(ex.extract_names(t)) for t in examples]})"""),
    md("## 5. Evidence typing: *applied* (in a sentence) vs *listed* (skills list)"),
    code("""resume = (ROOT / "ml/datasets/synthetic/resumes/A_improved.txt").read_text()
from app.nlp.resume_parser import split_sections
_, spans, _ = split_sections(resume)
pd.DataFrame([m.to_dict() for m in ex.extract(resume, spans)])[["name", "category_label", "evidence", "count", "sections", "confidence"]].head(20)"""),
    md("## 6. TF-IDF keyword extraction from a job description"),
    code("""import joblib
from app.nlp.keywords import extract_keywords
vec = joblib.load(ROOT / "models/tfidf_vectorizer.pkl")
jd = pd.read_csv(ROOT / "ml/datasets/raw/jd_fit_test.csv").job_description_text.iloc[5]
print(jd[:500], "...")
pd.DataFrame(extract_keywords(jd, vec, top_n=15))"""),
    md("## 7. Evaluation of extraction quality\n34 snippets: 14 real job-ad sentences, 14 real resume skill lines, and 6 synthetic ambiguity tests. Gold labels were written by hand; skills outside the taxonomy are recorded separately as out-of-vocabulary."),
    code("""from ml.training import evaluate_skills
r = evaluate_skills.run(save=False, verbose=False)
tab = r["_table"].set_index("method")
display(tab.round(3))
tab[["precision", "recall", "f1"]].plot.bar(figsize=(9, 4), rot=10, title="Skill extraction methods"); plt.ylim(0, 1); plt.tight_layout(); plt.show()
print(f"taxonomy coverage of annotated mentions: {r['taxonomy_coverage']:.1%}")
print("first run before error analysis:", r["initial_run_before_error_analysis"])"""),
    md("## 8. Error analysis (remaining mistakes of the full extractor)"),
    code("""pd.DataFrame([e for e in r["errors_full_extractor"] if e["fp"] or e["fn"]])[["id", "source", "fp", "fn"]]"""),
    md("""**Conclusions**
* Naive substring matching has high recall but terrible precision ("excel" the verb, "C" inside words).
* spaCy NER alone is precise but misses most skills, because generic NER isn't trained on technical skills.
* The full extractor (phrase matching + longest span + context rules + negation + de-gluing) gives the best F1.
* Caveat: the set is small, single-annotator, and was also used to find 3 bugs, so treat the scores as optimistic."""),
])

# =========================================================================== 04
save("04_resume_job_similarity.ipynb", [
    md("""# 04 · Resume ↔ job similarity
Compare **skill Jaccard, TF-IDF, Word2Vec (trained here), three pretrained Sentence-Transformers and a hybrid** against
human fit labels (No / Potential / Good Fit). Metrics: Spearman ρ, ROC-AUC (Good vs No), mean per-JD Precision@5, and
P/R/F1 at a validation-tuned threshold. Selection: validation Spearman, preferring the simpler method on near-ties."""),
    code(SETUP),
    code("""from ml.training.common import load_fit_dataset, jd_group_split, seed_everything
from ml.training.train_similarity import (unique_norm, fit_tfidf, train_word2vec, load_sbert, pair_scores_from_vectors,
                                          evaluate, calibration, cal, SBERT_MODELS, W2V_PARAMS, TFIDF_PARAMS)
from ml.training.train_classifier import load_and_clean, normalized_texts
from app.ml.similarity import SimilarityEngine
seed_everything()
train_full, test = load_fit_dataset(); train, val = jd_group_split(train_full)
splits = {"train": train, "val": val, "test": test}
texts = pd.concat([d.resume_text for d in splits.values()] + [d.job_description_text for d in splits.values()])
norm = unique_norm(texts); uniq = list(dict.fromkeys(texts))
print({k: (len(v), v.jd_id.nunique()) for k, v in splits.items()}, "(pairs, unique JDs)")"""),
    md("## 1. Unsupervised corpus: Resume Atlas + TRAIN-split texts (no validation/test JDs)"),
    code("""atlas, _ = load_and_clean()
corpus = normalized_texts(atlas).tolist() + [norm[t] for t in pd.concat([train.resume_text, train.job_description_text]).unique()]
tfidf = fit_tfidf(corpus); print("TF-IDF vocabulary:", len(tfidf.vocabulary_), TFIDF_PARAMS)"""),
    md("## 2. Word2Vec trained on the project corpus"),
    code("""w2v = train_word2vec(corpus)
print("vocabulary:", len(w2v.key_to_index), W2V_PARAMS)
for w in ["python", "kubernetes", "accounting", "react"]:
    if w in w2v: print(f"{w:12s} ->", [x for x, _ in w2v.most_similar(w, topn=6)])"""),
    md("## 3. Score every pair with every method"),
    code("""raw = {n: {} for n in splits}
M = tfidf.transform([norm[t] for t in uniq]); idx = {t: i for i, t in enumerate(uniq)}
for n, d in splits.items():
    ri, ji = d.resume_text.map(idx).values, d.job_description_text.map(idx).values
    raw[n]["TF-IDF"] = np.asarray(M[ri].multiply(M[ji]).sum(axis=1)).ravel()
eng = SimilarityEngine(tfidf=tfidf, w2v=w2v)
wv = {t: eng.w2v_vector(norm[t], normalized=True) for t in uniq}
for n, d in splits.items(): raw[n]["Word2Vec"] = pair_scores_from_vectors(d, wv)
from app.nlp.skills import get_skill_extractor
ex = get_skill_extractor(); sk = {t: ex.extract_names(t) for t in uniq}
for n, d in splits.items():
    raw[n]["Skill Jaccard"] = np.array([len(sk[r] & sk[j]) / (len(sk[r] | sk[j]) or 1) for r, j in zip(d.resume_text, d.job_description_text)])
for name in SBERT_MODELS:
    short = name.split("/")[-1]; e = SimilarityEngine(sbert=load_sbert(name)); E = e.embed(uniq)
    ev = {t: E[i] for i, t in enumerate(uniq)}
    for n, d in splits.items(): raw[n][f"SBERT {short}"] = pair_scores_from_vectors(d, ev)
    print("encoded with", short)"""),
    md("## 4. Score distributions by human label (validation)"),
    code("""methods = list(raw["val"])
fig, axes = plt.subplots(2, 4, figsize=(18, 7)); axes = axes.ravel()
for ax, m in zip(axes, methods):
    sns.boxplot(x=val.label, y=raw["val"][m], order=["No Fit", "Potential Fit", "Good Fit"], ax=ax, showfliers=False); ax.set_title(m); ax.set_xlabel("")
axes[-1].axis("off"); plt.tight_layout(); plt.show()"""),
    md("## 5. Evaluation table"),
    code("""rows = []
for m in methods:
    v = evaluate(val, raw["val"][m]); t = evaluate(test, raw["test"][m], threshold=v["threshold"])
    rows.append({"method": m, **{f"val_{k}": x for k, x in v.items()}, **{f"test_{k}": x for k, x in t.items()}})
# hybrid: TF-IDF + best SBERT, both calibrated on TRAIN percentiles, alpha tuned on validation
best_sb = max([r for r in rows if r["method"].startswith("SBERT")], key=lambda r: r["val_spearman"])["method"]
c_tf, c_sb = calibration(raw["train"]["TF-IDF"]), calibration(raw["train"][best_sb])
from scipy.stats import spearmanr
alphas = np.round(np.linspace(0, 1, 21), 2)
curve = [spearmanr(a * cal(raw["val"]["TF-IDF"], c_tf) + (1 - a) * cal(raw["val"][best_sb], c_sb), val.y).statistic for a in alphas]
alpha = float(alphas[int(np.argmax(curve))])
hyb = {n: alpha * cal(raw[n]["TF-IDF"], c_tf) + (1 - alpha) * cal(raw[n][best_sb], c_sb) for n in splits}
v = evaluate(val, hyb["val"]); t = evaluate(test, hyb["test"], threshold=v["threshold"])
rows.append({"method": f"Hybrid a={alpha}", **{f"val_{k}": x for k, x in v.items()}, **{f"test_{k}": x for k, x in t.items()}})
table = pd.DataFrame(rows).sort_values("val_spearman", ascending=False)
display(table[["method", "val_spearman", "val_per_jd_spearman", "val_auc_good_vs_no", "val_p_at_5", "test_spearman", "test_auc_good_vs_no", "test_p_at_5", "test_precision", "test_recall", "test_f1"]].round(3))"""),
    code("""fig, axes = plt.subplots(1, 2, figsize=(15, 4.5))
table.set_index("method")[["val_spearman", "test_spearman"]].plot.barh(ax=axes[0]); axes[0].set_title("Spearman vs human labels")
axes[1].plot(alphas, curve, marker="o"); axes[1].set_xlabel("alpha (weight on TF-IDF)"); axes[1].set_ylabel("validation Spearman"); axes[1].set_title(f"Hybrid search (best a={alpha})")
plt.tight_layout(); plt.show()"""),
    md("""## 6. Selection and discussion
* The **largest model (all-mpnet-base-v2) is not the best**: more parameters ≠ better ranking for resume-vs-JD text.
* A calibrated **hybrid of lexical TF-IDF and a compact embedding model** captures both exact skill terms and paraphrases, and wins on validation.
* Absolute correlations are modest (ρ ≈ 0.2): the labels are coarse and noisy. That's why the ATS score does not rely on similarity alone.

The production artifacts (`tfidf_vectorizer.pkl`, `word2vec.kv`, `similarity_model.pkl`, `sbert/`) are produced by
`python ml/scripts/train_all.py --only similarity`, which runs exactly this protocol. They aren't re-exported from this
notebook (`EXPORT=False`) because the fit classifier's features depend on them."""),
    code("""import joblib, json
cfg = joblib.load(ROOT / "models/similarity_model.pkl")
print(json.dumps({k: cfg[k] for k in ("method", "selected_label", "alpha", "sbert_model", "calibration")}, indent=2))"""),
])

# =========================================================================== 05
save("05_ats_scoring_engine.ipynb", [
    md("""# 05 · ATS scoring engine and job-fit classifier
Part A builds the transparent weighted ATS score from engineered features and validates its weights against human labels.
Part B trains a fit classifier (Logistic Regression, Random Forest, Gradient Boosting, XGBoost) on the same features.

The score is an **estimated** compatibility score, not the output of any employer's proprietary ATS."""),
    code(SETUP),
    md("## 1. Feature engineering (shared with the API: `app.ml.features.compute_match_features`)"),
    code("""from app.ml.registry import ModelRegistry
from app.ml.features import compute_match_features, FIT_FEATURES
reg = ModelRegistry(ROOT / "models").load(); eng = reg.engine()
resume = (ROOT / "ml/datasets/synthetic/resumes/A_tailored_backend_engineer.txt").read_text()
jd = "Backend Software Engineer. Requirements: Python, FastAPI or Django, PostgreSQL, REST APIs, Git, Docker. Build and maintain backend services. Bachelor's degree in Computer Science. Nice to have: Redis, Kubernetes."
f = compute_match_features(resume, jd, eng, reg.tfidf)
pd.Series({k: f[k] for k in FIT_FEATURES}).round(3).to_frame("value")"""),
    code("""d = f["_detail"]
print("required matched:", d["required"]["matched"]); print("required missing:", d["required"]["missing"])
print("partial credit  :", d["required"]["partial"]); print("keywords missing:", d["keywords"]["missing"][:10])
pd.DataFrame(d["structure"]["checks"])[["label", "passed", "weight", "detail"]]"""),
    md("## 2. Weighted ATS score and its explanation"),
    code("""from app.ml.ats import ATSScorer, DEFAULT_WEIGHTS
s = ATSScorer(reg.ats_config).score(f)
print("overall:", s["overall"], s["rating"], "| weights version:", s["weights_version"])
pd.DataFrame(s["breakdown"])[["label", "weight", "effective_weight", "score", "contribution", "explanation"]]"""),
    md("## 3. Validation of the weights on labelled pairs\nFeatures for all 8,000 pairs are computed once by `build_features()` (cached)."),
    code("""from ml.training.train_fit_model import build_features, splits
from ml.training.tune_ats import scores_for, evaluate, search, KEYS
from app.ml.ats import COMPONENT_SOURCE
feat = build_features(verbose=False); tr, va, te = splits(feat)
comp = va[[COMPONENT_SOURCE[k] for k in KEYS]].rename(columns={COMPONENT_SOURCE[k]: k for k in KEYS})
fig, axes = plt.subplots(1, 2, figsize=(16, 4.5))
comp.assign(label=va.label).melt("label").pipe(lambda m: sns.boxplot(data=m, x="variable", y="value", hue="label", hue_order=["No Fit", "Potential Fit", "Good Fit"], ax=axes[0], showfliers=False))
axes[0].tick_params(axis="x", rotation=25); axes[0].set_title("Components by human label (validation)")
sns.heatmap(comp.corr(), annot=True, fmt=".2f", cmap="vlag", ax=axes[1], vmin=-1, vmax=1); axes[1].set_title("Component correlation")
plt.tight_layout(); plt.show()"""),
    code("""from scipy.stats import spearmanr
single = {k: spearmanr(comp[k], va.y, nan_policy="omit").statistic for k in KEYS}
default = {"val": evaluate(va, scores_for(va, DEFAULT_WEIGHTS)), "test": evaluate(te, scores_for(te, DEFAULT_WEIGHTS))}
tuned_w, _, trace = search(tr)
tuned = {"val": evaluate(va, scores_for(va, tuned_w)), "test": evaluate(te, scores_for(te, tuned_w))}
display(pd.Series(single, name="Spearman of each component alone (val)").round(3).to_frame())
display(pd.DataFrame({"default weights": DEFAULT_WEIGHTS, "tuned (Dirichlet search)": tuned_w}).round(3))
pd.DataFrame({"default": {f"{s}_{k}": default[s][k] for s in default for k in ("spearman", "auc_good_vs_no", "p_at_5")},
              "tuned": {f"{s}_{k}": tuned[s][k] for s in tuned for k in ("spearman", "auc_good_vs_no", "p_at_5")}}).round(4)"""),
    code("""import joblib
cfg = joblib.load(ROOT / "models/ats_scoring_config.pkl")
print("adopted in production:", cfg["selected"], cfg["weights"])
sns.boxplot(x=va.label, y=scores_for(va, cfg["weights"]), order=["No Fit", "Potential Fit", "Good Fit"]); plt.ylabel("ATS score"); plt.title("ATS score by human label (validation)"); plt.show()"""),
    md("## 4. Robustness on the synthetic variants\nFor each source profile and each of its target roles: does the tailored version outscore weaker versions for the same job?"),
    code("""from ml.training.tune_ats import synthetic_robustness
rob = synthetic_robustness(eng, reg.tfidf, cfg["weights"])
order = rob.groupby("variant").ats.mean().sort_values(ascending=False).index
plt.figure(figsize=(9, 4)); sns.barplot(data=rob, y="variant", x="ats", order=order, errorbar="sd"); plt.title("Mean ATS score by variant (synthetic)"); plt.show()
print("Spearman(expected quality tier, ATS score) =", round(spearmanr(rob.tier, rob.ats).statistic, 3))
rob.pivot_table(index=["profile", "job"], columns="variant", values="ats").round(1)"""),
    md("""## 5. Part B: experience & job-role relevance classifier
Target: the dataset's real 3-level label (classification). No continuous target exists, so no regression model is trained.
The prediction is **not** a hiring probability."""),
    code("""from ml.training.train_fit_model import candidates, metrics
from sklearn.model_selection import GridSearchCV, GroupKFold
from sklearn.utils.class_weight import compute_sample_weight
rows = {}
for name, (pipe, grid) in candidates().items():
    gs = GridSearchCV(pipe, grid, scoring="f1_macro", cv=GroupKFold(5), n_jobs=-1)
    kw = {"clf__sample_weight": compute_sample_weight("balanced", tr.y)} if name == "XGBoost" else {}
    gs.fit(tr[FIT_FEATURES], tr.y, groups=tr.jd_id, **kw)
    rows[name] = {"cv_f1": gs.best_score_, **{f"val_{k}": v for k, v in metrics(va.y, gs.predict(va[FIT_FEATURES]), gs.predict_proba(va[FIT_FEATURES])).items()}}
res = pd.DataFrame(rows).T.sort_values("val_f1_macro", ascending=False)
print("majority-class baseline val macro-F1:", round(metrics(va.y, np.full(len(va), int(tr.y.mode()[0])))["f1_macro"], 4))
res.round(4)"""),
    code("""import json
rep = json.loads((ROOT / "ml/evaluation/fit_model_report.json").read_text())
print("exported model:", rep["selected_model"], "| test:", {k: round(v, 4) for k, v in rep["final_test_metrics"].items()})
imp = pd.DataFrame(rep["permutation_importance_val"]).set_index("feature").importance
imp.sort_values().plot.barh(figsize=(8, 5), title="Permutation importance (validation)"); plt.show()"""),
])

# =========================================================================== 06
save("06_model_comparison_and_export.ipynb", [
    md("""# 06 · Consolidated model comparison, serialisation and inference test
Summarises every experiment, inspects the exported artifacts and their metadata, then loads them **with the same
`ModelRegistry` the FastAPI backend uses** and runs end-to-end inference."""),
    code(SETUP),
    md("## 1. All model comparisons"),
    code("""import json
E = ROOT / "ml/evaluation"
cls = pd.DataFrame(json.loads((E / "classification_report.json").read_text())["comparison"])
sim = pd.DataFrame(json.loads((E / "similarity_report.json").read_text())["comparison"])
fit = pd.DataFrame(json.loads((E / "fit_model_report.json").read_text())["comparison"])
sk = pd.DataFrame(json.loads((E / "skill_extraction_report.json").read_text())["comparison"])
print("Resume classification (43 classes)"); display(cls[["model", "val_accuracy", "val_f1_macro", "test_accuracy", "test_f1_macro", "train_seconds"]].round(4))
print("Resume-JD similarity"); display(sim[["method", "val_spearman", "test_spearman", "test_auc_good_vs_no", "test_p_at_5", "test_f1"]].round(4))
print("Fit classifier (No / Potential / Good)"); display(fit[["model", "val_f1_macro", "test_f1_macro", "test_accuracy"]].round(4))
print("Skill extraction"); display(sk[["method", "precision", "recall", "f1"]].round(3))"""),
    code("""fig, axes = plt.subplots(1, 3, figsize=(19, 4.5))
cls.set_index("model")[["val_f1_macro", "test_f1_macro"]].plot.barh(ax=axes[0], xlim=(0, 1), title="Classifier macro-F1")
sim.set_index("method")[["val_spearman", "test_spearman"]].plot.barh(ax=axes[1], title="Similarity Spearman")
fit.set_index("model")[["val_f1_macro", "test_f1_macro"]].plot.barh(ax=axes[2], xlim=(0, 1), title="Fit classifier macro-F1")
plt.tight_layout(); plt.show()"""),
    md("## 2. Exported artifacts and metadata (`models/model_metadata.json`)"),
    code("""meta = json.loads((ROOT / "models/model_metadata.json").read_text())
print("pipeline", meta["pipeline_version"], "| updated", meta["updated_at"], "| seed", meta["seed"]); print(meta["environment"])
pd.DataFrame([{"artifact": k, "kind": v["kind"], "file": v["file"], "MB": round(v.get("size_bytes", 0) / 1e6, 2),
               "sha256": (v.get("sha256") or "")[:16], "algorithm/method": v.get("algorithm") or v.get("method") or v.get("model") or ""}
              for k, v in meta["artifacts"].items()])"""),
    md("## 3. Load with the backend's registry (hash-verified) and run inference"),
    code("""import time
from app.ml.registry import ModelRegistry
t0 = time.time(); reg = ModelRegistry(ROOT / "models").load(); print(f"loaded in {time.time()-t0:.1f}s")
pd.DataFrame(reg.status()["artifacts"])[["name", "kind", "loaded", "error"]]"""),
    code("""from app.ml.predict import predict_domain, predict_fit
from app.ml.features import compute_match_features
from app.ml.ats import ATSScorer
resume = (ROOT / "ml/datasets/synthetic/resumes/C_tailored_ml_cv_engineer.txt").read_text()
jd = ("Computer Vision Engineer. Requirements: Python, OpenCV, PyTorch, deep learning, computer vision, Docker. "
      "Train and deploy real-time detection models. Bachelor's degree in Computer Science. Nice to have: CUDA, TensorRT, ONNX.")
t0 = time.time()
domain = predict_domain(reg.get("resume_classifier"), resume)
f = compute_match_features(resume, jd, reg.engine(), reg.tfidf)
ats = ATSScorer(reg.ats_config).score(f); fitp = predict_fit(reg.get("fit_classifier"), f)
print(f"inference: {1000*(time.time()-t0):.0f} ms")
print("domain   :", domain["top"][:3]); print("semantic :", f["_detail"]["similarity"])
print("fit      :", fitp["label"], fitp["probabilities"]); print("ATS      :", ats["overall"], ats["rating"])
pd.DataFrame(ats["breakdown"])[["label", "score", "effective_weight", "explanation"]]"""),
    md("""## 4. Out-of-distribution check: the domain classifier on unseen, modern resumes
The 30 synthetic variants (3 technology students, 10 versions each) are written in raw modern resume style, unlike
Resume Atlas text. We check whether the top prediction is a **technology** category."""),
    code("""from app.ml.predict import DOMAIN_GROUPS
TECH = {c for g in ("Software Development", "Web Development", "Data Science & Analytics", "Cloud, DevOps & IT") for c in DOMAIN_GROUPS[g]}
rows = []
for f in sorted((ROOT / "ml/datasets/synthetic/resumes").glob("*.txt")):
    d = predict_domain(reg.get("resume_classifier"), f.read_text(encoding="utf-8"))
    rows.append({"variant": f.stem, "profile": f.stem[0], "top1": d["label"], "p": d["confidence"],
                 "top1_is_tech": d["label"] in TECH, "tech_in_top3": any(t["label"] in TECH for t in d["top"])})
ood = pd.DataFrame(rows)
display(ood.groupby("profile")[["top1_is_tech", "tech_in_top3"]].mean().round(2))
print(f"top-1 technology rate: {ood.top1_is_tech.mean():.0%} | technology in top-3: {ood.tech_in_top3.mean():.0%}")
ood[~ood.top1_is_tech]"""),
    md("""**Finding (domain shift).** Profile A's resumes contain an agricultural supply-chain project ("stubble", "biomass",
"harvest"), and Resume Atlas has few modern-stack terms (FastAPI, Ollama, SPAKE2), so the classifier picks *Agriculture*.
The app therefore shows the top-3 categories with probabilities and a caveat. The prediction is informative only; it does
not affect the ATS score. Fixing this properly needs labelled modern tech resumes, which we don't have."""),
    md("## 5. Integrity check: a tampered artifact is refused"),
    code("""import shutil, tempfile
tmp = Path(tempfile.mkdtemp())
shutil.copy(ROOT / "models/resume_classifier.pkl", tmp / "resume_classifier.pkl")
m = json.loads((ROOT / "models/model_metadata.json").read_text()); m["artifacts"]["resume_classifier"]["sha256"] = "0" * 64
(tmp / "model_metadata.json").write_text(json.dumps(m))
r = ModelRegistry(tmp, load_sbert=False).load()
print({a["name"]: a["error"] for a in r.status()["artifacts"] if a["name"] == "resume_classifier"})"""),
    md("""## 6. Where FastAPI loads these files
* `backend/app/main.py` → `init_registry(settings.models_dir)` runs **once at startup** (no training at runtime).
* `backend/app/ml/registry.py` verifies SHA-256 against `model_metadata.json`, checks library versions and records missing/corrupt files.
* `backend/app/services/analysis_service.py` calls `predict_domain`, `compute_match_features`, `ATSScorer` and `predict_fit` for every analysis.
* Regenerate everything with `python ml/scripts/train_all.py`."""),
])


if __name__ == "__main__":
    if "--execute" in sys.argv:
        for nb in sorted(HERE.glob("0*.ipynb")):
            print("executing", nb.name, flush=True)
            # `-m nbconvert` (not `-m jupyter nbconvert`) keeps execution inside THIS interpreter/environment
            subprocess.run([sys.executable, "-m", "nbconvert", "--to", "notebook", "--execute", "--inplace",
                            "--ExecutePreprocessor.timeout=7200", str(nb)], check=True, cwd=HERE)
