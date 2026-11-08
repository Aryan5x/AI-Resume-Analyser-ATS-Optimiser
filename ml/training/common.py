"""Shared paths, seeds and dataset loaders for the training pipeline."""
from __future__ import annotations

import hashlib
import json
import os
import random
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))  # training imports the SAME preprocessing/feature code as the API

DATA_RAW = ROOT / "ml" / "datasets" / "raw"
DATA_PROCESSED = ROOT / "ml" / "datasets" / "processed"
DATA_SYNTH = ROOT / "ml" / "datasets" / "synthetic"
ANNOTATIONS = ROOT / "ml" / "datasets" / "annotations"
MODELS = ROOT / "models"
EVAL = ROOT / "ml" / "evaluation"
FIGURES = EVAL / "figures"
for p in (DATA_PROCESSED, MODELS, EVAL, FIGURES):
    p.mkdir(parents=True, exist_ok=True)

SEED = 42
FIT_LABELS = ["No Fit", "Potential Fit", "Good Fit"]
FIT_ORDINAL = {lbl: i for i, lbl in enumerate(FIT_LABELS)}

DATASETS = {
    "resume_atlas": {
        "file": "resume_atlas.csv",
        "source": "https://huggingface.co/datasets/ahmedheakl/resume-atlas",
        "paper": "Heakl et al., 2024, arXiv:2406.18125",
        "license": "MIT",
        "use": "Resume domain classification (43 categories); Word2Vec/TF-IDF corpus",
    },
    "resume_job_fit": {
        "file": ["jd_fit_train.csv", "jd_fit_test.csv"],
        "source": "https://huggingface.co/datasets/cnamuangtoun/resume-job-description-fit",
        "license": "Not stated on the dataset card; used here for non-commercial academic evaluation only",
        "use": "Relevance labels (No/Potential/Good Fit) to evaluate similarity methods, train the fit classifier and validate ATS weights",
    },
    "data_jobs": {
        "file": "data_jobs.csv",
        "source": "https://huggingface.co/datasets/lukebarousse/data_jobs",
        "license": "Apache-2.0",
        "use": "Job-market skill frequencies per role and per company (Pro: company/role optimization, roadmap)",
    },
}


def seed_everything(seed: int = SEED) -> None:
    random.seed(seed)
    np.random.seed(seed)
    os.environ["PYTHONHASHSEED"] = str(seed)
    try:
        import torch
        torch.manual_seed(seed)
    except ImportError:
        pass


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def require(path: Path) -> Path:
    if not path.exists():
        raise FileNotFoundError(f"{path} is missing. Run `python ml/scripts/download_datasets.py` first.")
    return path


def load_resume_atlas() -> pd.DataFrame:
    df = pd.read_csv(require(DATA_RAW / "resume_atlas.csv"))
    return df.rename(columns={"Category": "category", "Text": "text"})


def load_fit_dataset() -> tuple[pd.DataFrame, pd.DataFrame]:
    tr = pd.read_csv(require(DATA_RAW / "jd_fit_train.csv"))
    te = pd.read_csv(require(DATA_RAW / "jd_fit_test.csv"))
    for d in (tr, te):
        d["y"] = d["label"].map(FIT_ORDINAL)
        d["jd_id"] = d["job_description_text"].map(lambda t: hashlib.md5(t.encode()).hexdigest()[:10])
        d["resume_id"] = d["resume_text"].map(lambda t: hashlib.md5(t.encode()).hexdigest()[:10])
    return tr, te


def jd_group_split(df: pd.DataFrame, val_frac: float = 0.2, seed: int = SEED) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Validation split grouped by job description, mirroring how the official test split holds out unseen JDs."""
    from sklearn.model_selection import GroupShuffleSplit
    gss = GroupShuffleSplit(n_splits=1, test_size=val_frac, random_state=seed)
    tr_idx, va_idx = next(gss.split(df, groups=df["jd_id"]))
    return df.iloc[tr_idx].reset_index(drop=True), df.iloc[va_idx].reset_index(drop=True)


def save_json(obj, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, default=lambda o: o.item() if hasattr(o, "item") else str(o))


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


PIPELINE_VERSION = "1.0.0"
METADATA_PATH = MODELS / "model_metadata.json"


def environment() -> dict:
    import platform
    env = {"python": platform.python_version()}
    for mod, key in [("sklearn", "scikit-learn"), ("numpy", "numpy"), ("pandas", "pandas"), ("gensim", "gensim"),
                     ("sentence_transformers", "sentence-transformers"), ("spacy", "spacy"), ("xgboost", "xgboost"),
                     ("joblib", "joblib"), ("nltk", "nltk")]:
        try:
            env[key] = __import__(mod).__version__
        except Exception:  # noqa: BLE001
            pass
    return env


def register_artifact(name: str, filename: str, kind: str, version: str = "1.0.0", **info) -> dict:
    """Record an exported artifact (hash, size, provenance, metrics) in models/model_metadata.json.

    The backend registry refuses to unpickle a file whose SHA-256 does not match this record.
    """
    meta = json.loads(METADATA_PATH.read_text(encoding="utf-8")) if METADATA_PATH.exists() else {}
    meta.setdefault("project", "AI Resume Analyzer & ATS Optimizer")
    meta["pipeline_version"] = PIPELINE_VERSION
    meta["environment"] = environment()
    meta["seed"] = SEED
    meta["updated_at"] = now()
    path = MODELS / filename
    entry = {"file": filename, "kind": kind, "version": version, "created_at": now()}
    if path.is_file():
        entry["sha256"] = sha256_file(path)
        entry["size_bytes"] = path.stat().st_size
    entry.update(info)
    meta.setdefault("artifacts", {})[name] = entry
    save_json(meta, METADATA_PATH)
    return entry
