"""Small picklable helpers referenced by exported sklearn pipelines."""
from __future__ import annotations

import numpy as np


def to_dense_float32(X):
    """Sparse -> dense float32 (XGBoost's GPU 'hist' path mis-handles CSR input in some builds)."""
    return X.toarray().astype(np.float32) if hasattr(X, "toarray") else np.asarray(X, dtype=np.float32)
