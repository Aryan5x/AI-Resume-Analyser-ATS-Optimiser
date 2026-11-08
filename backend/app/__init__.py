"""AI Resume Analyzer & ATS Optimizer backend."""
import os

# This project uses PyTorch for Sentence-Transformers. Stop `transformers` from importing an
# unrelated TensorFlow/Keras 3 install (which crashes it) and keep tokenizers quiet.
os.environ.setdefault("USE_TF", "0")
os.environ.setdefault("TRANSFORMERS_NO_TF", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

__version__ = "1.0.0"
