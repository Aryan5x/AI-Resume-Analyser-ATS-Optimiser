"""Reusable prediction functions over the loaded artifacts."""
from __future__ import annotations

import numpy as np
import pandas as pd

from app.ml.features import FIT_FEATURES

# Display grouping of the 43 Resume Atlas categories (a fixed, documented mapping; the model predicts the 43 labels)
DOMAIN_GROUPS = {
    "Software Development": ["Java Developer", "Python Developer", "DotNet Developer", "SAP Developer", "Testing", "Blockchain"],
    "Web Development": ["React Developer", "Web Designing"],
    "Data Science & Analytics": ["Data Science", "Business Analyst", "ETL Developer", "SQL Developer", "Database"],
    "Cloud, DevOps & IT": ["DevOps", "Information Technology", "Network Security Engineer"],
    "Engineering": ["Electrical Engineering", "Mechanical Engineer", "Civil Engineer", "Building and Construction", "Architecture", "Automobile", "Aviation"],
    "Business & Management": ["Management", "Operations Manager", "PMO", "Consultant", "Sales", "BPO", "Public Relations", "Human Resources"],
    "Finance & Accounting": ["Accountant", "Finance", "Banking"],
    "Creative & Media": ["Designing", "Digital Media", "Arts", "Apparel"],
    "Other Professions": ["Education", "Advocate", "Health and Fitness", "Agriculture", "Food and Beverages"],
}
_GROUP_OF = {c: g for g, cs in DOMAIN_GROUPS.items() for c in cs}


def predict_domain(bundle: dict | None, text: str, top_k: int = 3) -> dict | None:
    if not bundle:
        return None
    pipe, labels = bundle["pipeline"], bundle["labels"]
    proba = pipe.predict_proba([text])[0]
    order = np.argsort(-proba)[:top_k]
    top = [{"label": labels[i], "group": _GROUP_OF.get(labels[i], "Other"), "probability": round(float(proba[i]), 4)} for i in order]
    return {"top": top, "label": top[0]["label"], "group": top[0]["group"], "confidence": top[0]["probability"],
            "model": bundle.get("model_name"), "trained_on": "Resume Atlas (43 categories)"}


def predict_fit(bundle: dict | None, features: dict) -> dict | None:
    if not bundle:
        return None
    X = pd.DataFrame([{k: features.get(k, np.nan) for k in bundle.get("features", FIT_FEATURES)}]).astype(float)
    proba = bundle["pipeline"].predict_proba(X)[0]
    labels = bundle["labels"]
    i = int(np.argmax(proba))
    return {"label": labels[i], "probabilities": {labels[j]: round(float(p), 4) for j, p in enumerate(proba)},
            "model": bundle.get("model_name"),
            "note": "Predicted with a model trained on a public labelled resume/job dataset. It is not a hiring probability."}
