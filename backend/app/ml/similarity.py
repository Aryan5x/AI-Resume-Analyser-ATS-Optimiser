"""
Resume <-> job-description similarity.

Implements the candidate approaches compared in notebook 04:
  * TF-IDF + cosine (sparse lexical)
  * Word2Vec (trained on the project corpus) with IDF-weighted mean pooling
  * Sentence-Transformer embeddings (pretrained) with chunked mean pooling
  * Hybrid: weighted blend of calibrated TF-IDF and SBERT scores
The method used at inference time is whatever `similarity_model.pkl` selected.
"""
from __future__ import annotations

import hashlib
from collections import OrderedDict

import numpy as np

from app.nlp.preprocess import normalize_for_model

CHUNK_WORDS = 180
CHUNK_STRIDE = 150


def _cos(a: np.ndarray, b: np.ndarray) -> float:
    na, nb = np.linalg.norm(a), np.linalg.norm(b)
    if na == 0 or nb == 0:
        return 0.0
    return float(np.dot(a, b) / (na * nb))


def chunk_text(text: str, words: int = CHUNK_WORDS, stride: int = CHUNK_STRIDE, max_chunks: int = 12) -> list[str]:
    toks = (text or "").split()
    if len(toks) <= words:
        return [" ".join(toks)] if toks else [""]
    chunks = [" ".join(toks[i:i + words]) for i in range(0, len(toks) - words + stride, stride)]
    return chunks[:max_chunks]


class _LRU(OrderedDict):
    def __init__(self, size=2048):
        super().__init__()
        self.size = size

    def get_or(self, key, fn):
        if key in self:
            self.move_to_end(key)
            return self[key]
        val = fn()
        self[key] = val
        if len(self) > self.size:
            self.popitem(last=False)
        return val


class SimilarityEngine:
    def __init__(self, tfidf=None, w2v=None, sbert=None, config: dict | None = None):
        self.tfidf = tfidf
        self.w2v = w2v  # gensim KeyedVectors
        self.sbert = sbert
        self.config = config or {"method": "tfidf"}
        self._idf = None
        if tfidf is not None:
            vocab = tfidf.vocabulary_
            self._idf = {t: tfidf.idf_[i] for t, i in vocab.items() if " " not in t}
        self._cache = _LRU()

    # ------------------------------------------------------------------ tf-idf
    def tfidf_cosine(self, a: str, b: str) -> float:
        if self.tfidf is None:
            return 0.0
        m = self.tfidf.transform([normalize_for_model(a), normalize_for_model(b)])
        return float((m[0] @ m[1].T).toarray()[0, 0])  # rows are L2-normalised

    # ------------------------------------------------------------------ word2vec
    def w2v_vector(self, text: str, normalized: bool = False) -> np.ndarray | None:
        if self.w2v is None:
            return None
        toks = (text if normalized else normalize_for_model(text)).split()
        vecs, weights = [], []
        for t in toks:
            if t in self.w2v.key_to_index:
                vecs.append(self.w2v[t])
                weights.append(self._idf.get(t, 1.0) if self._idf else 1.0)
        if not vecs:
            return np.zeros(self.w2v.vector_size, dtype=np.float32)
        return np.average(np.vstack(vecs), axis=0, weights=np.asarray(weights))

    def w2v_cosine(self, a: str, b: str) -> float:
        va, vb = self.w2v_vector(a), self.w2v_vector(b)
        return 0.0 if va is None else _cos(va, vb)

    # ------------------------------------------------------------------ sbert
    def embed(self, texts: list[str]) -> np.ndarray:
        """Chunked mean-pooled, L2-normalised SBERT embeddings (cached by text hash)."""
        if self.sbert is None:
            raise RuntimeError("Sentence-Transformer model not loaded")
        out = [None] * len(texts)
        todo = []
        for i, t in enumerate(texts):
            key = hashlib.sha1((t or "").encode("utf-8", "ignore")).hexdigest()
            if key in self._cache:
                out[i] = self._cache.get_or(key, lambda: None)
            else:
                todo.append((i, key, t))
        if todo:
            all_chunks, owners = [], []
            for j, (_, _, t) in enumerate(todo):
                cs = chunk_text(t)
                all_chunks.extend(cs)
                owners.extend([j] * len(cs))
            embs = self.sbert.encode(all_chunks, batch_size=32, normalize_embeddings=True, show_progress_bar=False)
            owners = np.asarray(owners)
            for j, (i, key, _) in enumerate(todo):
                v = embs[owners == j].mean(axis=0)
                v = v / (np.linalg.norm(v) or 1.0)
                self._cache[key] = v
                out[i] = v
        return np.vstack(out)

    def sbert_cosine(self, a: str, b: str) -> float:
        if self.sbert is None:
            return 0.0
        e = self.embed([a, b])
        return float(np.dot(e[0], e[1]))

    # ------------------------------------------------------------------ combined
    def calibrate(self, method: str, raw: float) -> float:
        cal = self.config.get("calibration", {}).get(method)
        if not cal:
            return float(np.clip(raw, 0, 1))
        lo, hi = cal["lo"], cal["hi"]
        return float(np.clip((raw - lo) / (hi - lo + 1e-9), 0.0, 1.0))

    def score(self, resume_text: str, jd_text: str) -> dict:
        """All available raw similarities + the selected, calibrated 0-1 score."""
        raw = {"tfidf": self.tfidf_cosine(resume_text, jd_text)}
        if self.w2v is not None:
            raw["word2vec"] = self.w2v_cosine(resume_text, jd_text)
        if self.sbert is not None:
            raw["sbert"] = self.sbert_cosine(resume_text, jd_text)
        method = self.config.get("method", "tfidf")
        if method == "hybrid" and "sbert" in raw:
            a = self.config.get("alpha", 0.5)
            combined = a * self.calibrate("tfidf", raw["tfidf"]) + (1 - a) * self.calibrate("sbert", raw["sbert"])
        elif method in raw:
            combined = self.calibrate(method, raw[method])
        else:  # selected model unavailable -> degrade to TF-IDF and say so
            method = "tfidf"
            combined = self.calibrate("tfidf", raw["tfidf"])
        return {"raw": {k: round(v, 4) for k, v in raw.items()}, "method": method, "score": round(float(combined), 4)}

    def text_similarity(self, a: str, b: str) -> float:
        """Calibrated similarity between two short texts (used for section-level evidence)."""
        if self.sbert is not None:
            return self.calibrate("sbert", self.sbert_cosine(a, b))
        return self.calibrate("tfidf", self.tfidf_cosine(a, b))
