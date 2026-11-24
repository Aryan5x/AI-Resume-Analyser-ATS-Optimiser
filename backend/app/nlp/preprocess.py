"""
Text preprocessing shared by the training pipeline and the API.

Keeping one implementation guarantees that the text a model sees at inference
time is processed exactly like the text it was trained on.
"""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path
from functools import lru_cache
from typing import Iterable

import nltk
from nltk.corpus import stopwords
from nltk.stem import WordNetLemmatizer

PREPROCESS_VERSION = "1.0"

# Bullet glyphs and private-use characters PDF extractors emit for bullets/icons
_BULLETS = "•●▪■‣⁃∙·◦➢✔✓�"
_URL = re.compile(r"(https?://\S+|www\.\S+)", re.I)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PHONE = re.compile(r"(?:\+?\d[\d\s().-]{8,}\d)")
_TOKEN = re.compile(r"[a-z][a-z0-9+#.\-/]*[a-z0-9+#]|[a-z]")

# Tech tokens whose punctuation carries meaning and must survive cleaning
_PROTECT = {"c++": "cplusplus", "c#": "csharp", ".net": "dotnet", "node.js": "nodejs", "next.js": "nextjs",
            "vue.js": "vuejs", "react.js": "reactjs", "express.js": "expressjs", "three.js": "threejs",
            "ci/cd": "cicd", "tcp/ip": "tcpip", "a/b": "ab", "ui/ux": "uiux", "pl/sql": "plsql"}
_PROTECT_RE = re.compile("|".join(re.escape(k) for k in sorted(_PROTECT, key=len, reverse=True)))


# NLTK data lives in a project folder the app owns. NLTK 3.10 refuses to read a corpus whose real path
# differs from the folder it was found in, which breaks every read when the default folder is redirected
# (Windows app virtualisation of AppData\Roaming, symlinked home directories).
_NLTK_DIR = Path(__file__).resolve().parents[3] / ".nltk_data"
_NLTK_PACKAGES = [("stopwords", "corpora/stopwords"), ("wordnet", "corpora/wordnet"),
                  ("omw-1.4", "corpora/omw-1.4"), ("punkt_tab", "tokenizers/punkt_tab")]


@lru_cache(maxsize=1)
def _ensure_nltk() -> None:
    _NLTK_DIR.mkdir(exist_ok=True)
    local = str(_NLTK_DIR)
    if local not in nltk.data.path:
        nltk.data.path.insert(0, local)
    for pkg, path in _NLTK_PACKAGES:
        try:
            nltk.data.find(path, paths=[local])
        except LookupError:  # first run only
            nltk.download(pkg, download_dir=local, quiet=True)


@lru_cache(maxsize=1)
def _stopwords() -> frozenset[str]:
    _ensure_nltk()
    sw = set(stopwords.words("english"))
    # resume boilerplate that carries no domain signal
    sw |= {"company", "name", "city", "state", "date", "present", "current", "year", "years", "month", "months",
           "responsible", "responsibilities", "work", "worked", "working", "using", "used", "etc", "also", "including",
           "january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
           "november", "december", "jan", "feb", "mar", "apr", "jun", "jul", "aug", "sep", "sept", "oct", "nov", "dec"}
    return frozenset(sw)


@lru_cache(maxsize=1)
def _lemmatizer() -> WordNetLemmatizer:
    _ensure_nltk()
    return WordNetLemmatizer()


# Noun lemmatization without loading all of WordNet (~130 MB through NLTK). wordnet_nouns.txt.gz holds the noun
# lemmas and noun exceptions (built by backend/scripts/build_noun_lemmas.py); lemmatize_noun() mirrors
# WordNetLemmatizer().lemmatize(word) for pos="n" (NLTK's _morphy) and gives identical output.
_NOUN_FILE = Path(__file__).with_name("wordnet_nouns.txt.gz")
_NOUN_SUBS = (("s", ""), ("ses", "s"), ("ves", "f"), ("xes", "x"), ("zes", "z"), ("ches", "ch"), ("shes", "sh"),
              ("men", "man"), ("ies", "y"))


@lru_cache(maxsize=1)
def _noun_data() -> tuple[frozenset[str], dict[str, list[str]]] | None:
    if not _NOUN_FILE.exists():
        return None
    import gzip
    lemmas, exc, in_exc = [], {}, False
    with gzip.open(_NOUN_FILE, "rt", encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if line.startswith("#"):
                in_exc = in_exc or line == "#exceptions"
                continue
            if in_exc:
                form, *targets = line.split()
                exc[form] = targets
            elif line:
                lemmas.append(line)
    return frozenset(lemmas), exc


@lru_cache(maxsize=65536)
def lemmatize_noun(word: str) -> str:
    data = _noun_data()
    if data is None:  # data file missing: fall back to NLTK's WordNet
        return _lemmatizer().lemmatize(word)
    nouns, exc = data
    forms = exc[word] if word in exc else [word[: -len(old)] + new for old, new in _NOUN_SUBS if word.endswith(old)]
    found = [f for f in dict.fromkeys([word, *forms]) if f in nouns]
    return min(found, key=len) if found else word


def normalize_unicode(text: str) -> str:
    """NFKC-normalize, unify bullets/dashes/quotes, collapse spaces (keeps newlines)."""
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", text)
    text = text.translate({ord(c): "•" for c in _BULLETS})
    text = re.sub(r"[‐-―−]", "-", text)
    text = re.sub(r"[‘’‚‛]", "'", text)
    text = re.sub(r"[“”„]", '"', text)
    text = re.sub(r"[ \t ]+", " ", text)
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", " ", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def clean_text(text: str, remove_contacts: bool = True) -> str:
    """Lowercase and strip URLs, e-mails and phone numbers. Keeps tech punctuation (C++, C#, .NET)."""
    text = normalize_unicode(text).lower()
    if remove_contacts:
        text = _URL.sub(" ", text)
        text = _EMAIL.sub(" ", text)
        text = _PHONE.sub(" ", text)
    text = _PROTECT_RE.sub(lambda m: f" {_PROTECT[m.group(0)]} ", text)
    text = re.sub(r"[^a-z0-9+#.\-/\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def tokenize(text: str) -> list[str]:
    return _TOKEN.findall(text)


def lemmatize_tokens(tokens: Iterable[str], remove_stopwords: bool = True) -> list[str]:
    sw = _stopwords()
    out = []
    for t in tokens:
        t = t.strip(".-/")
        if not t or (remove_stopwords and t in sw) or t.isdigit() or len(t) == 1 and t not in {"c", "r"}:
            continue
        out.append(lemmatize_noun(t))
    return out


def normalize_for_model(text: str) -> str:
    """Full pipeline used before TF-IDF / Word2Vec: clean -> tokenize -> stopwords -> lemmatize."""
    return " ".join(lemmatize_tokens(tokenize(clean_text(text))))


def normalize_batch(texts) -> list[str]:
    """Vectorised wrapper so the function can sit inside an sklearn FunctionTransformer."""
    return [normalize_for_model(t) for t in texts]


def split_sentences(text: str) -> list[str]:
    """Sentence/bullet split that respects resume bullets and line breaks."""
    _ensure_nltk()
    text = normalize_unicode(text)
    parts: list[str] = []
    for block in re.split(r"\n+|•", text):
        block = block.strip(" -*\t")
        if not block:
            continue
        if len(block) > 220:
            parts.extend(s.strip() for s in nltk.sent_tokenize(block) if s.strip())
        else:
            parts.append(block)
    return parts


def word_count(text: str) -> int:
    return len(re.findall(r"\b\w+\b", text or ""))
