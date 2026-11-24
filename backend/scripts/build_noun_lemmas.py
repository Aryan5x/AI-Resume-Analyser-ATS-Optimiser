"""
Build backend/app/nlp/wordnet_nouns.txt.gz: the WordNet noun lemmas and noun exceptions that
NLTK's WordNetLemmatizer().lemmatize(word) (pos="n", the only form the app uses) consults.

Loading all of WordNet through NLTK costs ~130 MB of memory per process; this file holds the same
information for nouns in ~15 MB, and app.nlp.preprocess reproduces NLTK's noun lemmatization from it
exactly (verified by --check). Re-run after upgrading the WordNet data:

    python backend/scripts/build_noun_lemmas.py          # write the file
    python backend/scripts/build_noun_lemmas.py --check  # compare against NLTK on a large word list
"""
from __future__ import annotations

import gzip
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
OUT = ROOT / "backend" / "app" / "nlp" / "wordnet_nouns.txt.gz"


def build() -> None:
    from nltk.corpus import wordnet as wn

    from app.nlp.preprocess import _ensure_nltk

    _ensure_nltk()
    wn.ensure_loaded()
    # multi-word lemmas ("major_axis") are kept: hyphenated tokens reach them through the exception list
    lemmas = sorted(l for l, poses in wn._lemma_pos_offset_map.items() if "n" in poses)
    exc = dict(wn._exception_map["n"])
    with gzip.open(OUT, "wt", encoding="utf-8") as f:
        f.write("# WordNet noun lemmas, then '#exceptions' with 'form lemma...' lines. Built by build_noun_lemmas.py\n")
        f.write("\n".join(lemmas))
        f.write("\n#exceptions\n")
        f.write("\n".join(" ".join([k, *v]) for k, v in sorted(exc.items())))
        f.write("\n")
    print(f"wrote {OUT.relative_to(ROOT)}: {len(lemmas)} lemmas, {len(exc)} exceptions, {OUT.stat().st_size // 1024} KB")


def check() -> None:
    from gensim.models import KeyedVectors
    from nltk.stem import WordNetLemmatizer

    from app.nlp import preprocess

    preprocess._ensure_nltk()  # NLTK data lives in the project's .nltk_data folder
    nltk_lem = WordNetLemmatizer()
    words = set(KeyedVectors.load(str(ROOT / "models" / "word2vec.kv")).index_to_key)
    for p in (ROOT / "backend" / "app").rglob("*.json"):
        words |= set(preprocess.tokenize(preprocess.clean_text(p.read_text(encoding="utf-8"))))
    base = list(words)
    for w in base:  # common inflections, so the suffix rules and exceptions are exercised
        words |= {w + "s", w + "es", w + "ies", w[:-1] + "ies" if w.endswith("y") else w, w + "men", w + "ves"}
    words |= set(preprocess._noun_data()[1])  # every exception form
    bad = [(w, nltk_lem.lemmatize(w), preprocess.lemmatize_noun(w)) for w in sorted(words)
           if nltk_lem.lemmatize(w) != preprocess.lemmatize_noun(w)]
    print(f"compared {len(words)} words: {len(bad)} differences")
    for row in bad[:20]:
        print("  ", row)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    check() if "--check" in sys.argv else build()
