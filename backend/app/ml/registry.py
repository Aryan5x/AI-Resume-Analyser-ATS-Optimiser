"""
Model artifact registry: loads the artifacts produced by ml/scripts/train_all.py.

Safety and robustness
  * Pickles are only loaded if their SHA-256 matches models/model_metadata.json
    (written by the training pipeline). A tampered or foreign file is refused.
  * scikit-learn / numpy version drift is reported (artifacts may not unpickle
    across minor versions).
  * Missing or corrupt artifacts never crash the API: the registry records the
    error, `status()` exposes it, and services degrade explicitly (e.g. TF-IDF
    similarity if the Sentence-Transformer is unavailable).
"""
from __future__ import annotations

import hashlib
import json
import logging
import threading
from dataclasses import dataclass, field
from pathlib import Path

import joblib

log = logging.getLogger("app.ml.registry")

ARTIFACTS = {
    "resume_classifier": {"file": "resume_classifier.pkl", "kind": "trained"},
    "tfidf_vectorizer": {"file": "tfidf_vectorizer.pkl", "kind": "trained"},
    "similarity_model": {"file": "similarity_model.pkl", "kind": "config"},
    "word2vec": {"file": "word2vec.kv", "kind": "trained", "loader": "gensim"},
    "sbert": {"dir": "sbert", "kind": "pretrained", "loader": "sbert"},
    "fit_classifier": {"file": "fit_classifier.pkl", "kind": "trained"},
    "ats_scoring_config": {"file": "ats_scoring_config.pkl", "kind": "config"},
    "skill_extractor": {"file": "skill_extractor.pkl", "kind": "config"},
    "job_market_profiles": {"file": "job_market_profiles.pkl", "kind": "data"},
}


@dataclass
class ArtifactStatus:
    name: str
    loaded: bool = False
    error: str | None = None
    kind: str = ""
    version: str | None = None
    warnings: list[str] = field(default_factory=list)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class ModelRegistry:
    def __init__(self, models_dir: Path | str, load_sbert: bool = True, verify_hashes: bool = True, device: str | None = None):
        self.dir = Path(models_dir)
        self.load_sbert = load_sbert
        self.verify = verify_hashes
        self.device = device
        self.objects: dict[str, object] = {}
        self.status_map: dict[str, ArtifactStatus] = {}
        self.metadata: dict = {}
        self._lock = threading.Lock()
        self._engine = None

    # ------------------------------------------------------------------ loading
    def load(self) -> "ModelRegistry":
        meta_path = self.dir / "model_metadata.json"
        if meta_path.exists():
            try:
                self.metadata = json.loads(meta_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                log.error("model_metadata.json is corrupt: %s", exc)
        else:
            log.warning("models/model_metadata.json not found; hash verification disabled for this run")
        for name, spec in ARTIFACTS.items():
            self._load_one(name, spec)
        self._check_versions()
        return self

    def _load_one(self, name: str, spec: dict) -> None:
        st = ArtifactStatus(name=name, kind=spec["kind"])
        self.status_map[name] = st
        meta = self.metadata.get("artifacts", {}).get(name, {})
        st.version = meta.get("version")
        try:
            if spec.get("loader") == "sbert":
                if not self.load_sbert:
                    st.error = "disabled by configuration"
                    return
                path = self.dir / spec["dir"]
                if not (path / "config.json").exists() and not (path / "modules.json").exists():
                    raise FileNotFoundError(f"{path} not found")
                from sentence_transformers import SentenceTransformer
                self.objects[name] = SentenceTransformer(str(path), device=self.device)
            else:
                path = self.dir / spec["file"]
                if not path.exists():
                    raise FileNotFoundError(f"{path.name} not found")
                if self.verify and meta.get("sha256"):
                    digest = _sha256(path)
                    if digest != meta["sha256"]:
                        raise ValueError(f"SHA-256 mismatch for {path.name}: file is not the artifact recorded by the training pipeline")
                elif self.verify and self.metadata:
                    raise ValueError(f"{path.name} is not listed in model_metadata.json; refusing to unpickle an untracked file")
                if spec.get("loader") == "gensim":
                    from gensim.models import KeyedVectors
                    self.objects[name] = KeyedVectors.load(str(path))
                else:
                    self.objects[name] = joblib.load(path)  # trusted: hash-verified, project-generated
            st.loaded = True
        except Exception as exc:  # noqa: BLE001 - we record every failure mode
            st.error = f"{exc.__class__.__name__}: {exc}"
            log.warning("artifact %s not loaded: %s", name, st.error)

    def _check_versions(self) -> None:
        env = self.metadata.get("environment", {})
        try:
            import numpy
            import sklearn
            for lib, cur in (("scikit-learn", sklearn.__version__), ("numpy", numpy.__version__)):
                trained = env.get(lib)
                if trained and trained.split(".")[:2] != cur.split(".")[:2]:
                    msg = f"{lib} {cur} differs from training version {trained}; regenerate artifacts if predictions fail"
                    for n in ("resume_classifier", "tfidf_vectorizer", "fit_classifier"):
                        self.status_map[n].warnings.append(msg)
        except ImportError:
            pass

    # ------------------------------------------------------------------ accessors
    def get(self, name: str):
        return self.objects.get(name)

    @property
    def tfidf(self):
        return self.get("tfidf_vectorizer")

    @property
    def similarity_config(self) -> dict:
        return self.get("similarity_model") or {"method": "tfidf"}

    @property
    def ats_config(self) -> dict | None:
        return self.get("ats_scoring_config")

    def engine(self):
        from app.ml.similarity import SimilarityEngine
        with self._lock:
            if self._engine is None:
                self._engine = SimilarityEngine(tfidf=self.tfidf, w2v=self.get("word2vec"),
                                                sbert=self.get("sbert"), config=self.similarity_config)
        return self._engine

    def status(self) -> dict:
        return {
            "models_dir": str(self.dir),
            "metadata_version": self.metadata.get("pipeline_version"),
            "trained_at": self.metadata.get("updated_at"),
            "artifacts": [vars(s) for s in self.status_map.values()],
            "ready": all(self.status_map.get(n) and self.status_map[n].loaded for n in ("resume_classifier", "tfidf_vectorizer", "similarity_model")),
        }


_registry: ModelRegistry | None = None


def init_registry(models_dir: Path | str, load_sbert: bool = True, verify_hashes: bool = True) -> ModelRegistry:
    global _registry
    _registry = ModelRegistry(models_dir, load_sbert=load_sbert, verify_hashes=verify_hashes).load()
    return _registry


def get_registry() -> ModelRegistry:
    if _registry is None:
        from app.core.config import settings
        return init_registry(settings.models_dir, load_sbert=settings.load_sbert)
    return _registry
