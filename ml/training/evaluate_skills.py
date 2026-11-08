"""
Skill-extraction evaluation on the manually annotated set (ml/datasets/annotations/skill_gold.json).

Compared methods
  1. Naive substring dictionary   - alias in text.lower()
  2. Word-boundary regex dictionary (case-insensitive, no context rules)
  3. spaCy NER only               - ORG/PRODUCT/LANGUAGE/GPE entities mapped onto the taxonomy
  4. Full extractor               - PhraseMatcher + longest-span + context rules + negation filter
Metrics: micro precision / recall / F1 (taxonomy skills), plus taxonomy coverage
(share of all annotated skill mentions that exist in the taxonomy).
"""
from __future__ import annotations

import json
import re

import joblib
import pandas as pd

try:
    from ml.training.common import ANNOTATIONS, EVAL, MODELS, now, save_json
except ImportError:
    from common import ANNOTATIONS, EVAL, MODELS, now, save_json

from app.nlp.skills import get_nlp, get_skill_extractor  # noqa: E402


def load_gold() -> list[dict]:
    return json.loads((ANNOTATIONS / "skill_gold.json").read_text(encoding="utf-8"))["items"]


def naive_substring(text: str, ex) -> set[str]:
    low = text.lower()
    return {ex.alias_to_skill[a] for a in ex.alias_to_skill if a in low}


def regex_dictionary(text: str, ex) -> set[str]:
    out = set()
    for alias, canon in ex.alias_to_skill.items():
        if re.search(r"(?<![\w+#.])" + re.escape(alias) + r"(?![\w+#])", text, re.I):
            out.add(canon)
    return out


def spacy_ner(text: str, ex) -> set[str]:
    nlp = get_nlp()
    out = set()
    for ent in nlp(text).ents:
        if ent.label_ in ("ORG", "PRODUCT", "LANGUAGE", "GPE", "NORP", "WORK_OF_ART"):
            c = ex.canonicalize(ent.text)
            if c:
                out.add(c)
    return out


def full_extractor(text: str, ex) -> set[str]:
    return ex.extract_names(text)


# First run of the full extractor on this set, BEFORE error analysis (taxonomy v1.0.0).
# Fixes made afterwards: de-gluing of PDF-merged words, 'excel' verb-sense filter,
# uppercase forms of case-sensitive acronyms (CNN, ML), DevOps + 'MS SQL' added.
INITIAL_RUN = {"taxonomy_version": "1.0.0", "precision": 0.905, "recall": 0.67, "f1": 0.770,
               "baselines_f1": {"Naive substring": 0.569, "Regex dictionary": 0.747, "spaCy NER only": 0.358}}

METHODS = {"Naive substring": naive_substring, "Regex dictionary": regex_dictionary,
           "spaCy NER only": spacy_ner, "Full extractor (PhraseMatcher + context)": full_extractor}


def score(items, method, ex) -> tuple[dict, list[dict]]:
    tp = fp = fn = 0
    rows = []
    for it in items:
        pred, gold = method(it["text"], ex), set(it["gold"])
        tp_i, fp_i, fn_i = len(pred & gold), len(pred - gold), len(gold - pred)
        tp, fp, fn = tp + tp_i, fp + fp_i, fn + fn_i
        rows.append({"id": it["id"], "source": it["source"], "tp": tp_i, "fp": sorted(pred - gold), "fn": sorted(gold - pred)})
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return {"precision": p, "recall": r, "f1": f, "tp": tp, "fp": fp, "fn": fn}, rows


def run(save: bool = True, verbose: bool = True) -> dict:
    ex = get_skill_extractor()
    items = load_gold()
    results, errors = [], {}
    for name, fn in METHODS.items():
        m, rows = score(items, fn, ex)
        real = [it for it in items if it["source"] != "synthetic"]
        m_real, _ = score(real, fn, ex)
        results.append({"method": name, **m, "f1_real_only": m_real["f1"]})
        errors[name] = rows
    table = pd.DataFrame(results)
    n_gold = sum(len(i["gold"]) for i in items)
    n_oov = sum(len(i["oov"]) for i in items)
    coverage = n_gold / (n_gold + n_oov)
    if verbose:
        print(table.round(3).to_string(index=False))
        print(f"taxonomy coverage of annotated mentions: {coverage:.1%} ({n_gold} in taxonomy, {n_oov} out of vocabulary)")
    report = {"task": "skill_extraction", "created_at": now(), "n_items": len(items), "n_gold_skills": n_gold, "n_oov_mentions": n_oov,
              "taxonomy_coverage": coverage, "comparison": results, "initial_run_before_error_analysis": INITIAL_RUN, "errors_full_extractor": errors[list(METHODS)[-1]],
              "taxonomy_version": ex.version, "n_skills": len(ex.skills), "n_patterns": len(ex.alias_to_skill),
              "caveat": "Small single-annotator set; it was also inspected while fixing extraction bugs, so scores are optimistic."}
    if save:
        joblib.dump(ex.export_config(), MODELS / "skill_extractor.pkl")
        save_json(report, EVAL / "skill_extraction_report.json")
        table.to_csv(EVAL / "skill_extraction_comparison.csv", index=False)
    report["_table"] = table
    return report


if __name__ == "__main__":
    run()
