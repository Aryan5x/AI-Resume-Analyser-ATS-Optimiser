"""Download the public datasets used by the training pipeline into ml/datasets/raw/.

    python ml/scripts/download_datasets.py
"""
from __future__ import annotations

from pathlib import Path

import requests

RAW = Path(__file__).resolve().parents[1] / "datasets" / "raw"
FILES = {
    "resume_atlas.csv": "https://huggingface.co/datasets/ahmedheakl/resume-atlas/resolve/main/train.csv",
    "jd_fit_train.csv": "https://huggingface.co/datasets/cnamuangtoun/resume-job-description-fit/resolve/main/train.csv",
    "jd_fit_test.csv": "https://huggingface.co/datasets/cnamuangtoun/resume-job-description-fit/resolve/main/test.csv",
    "data_jobs.csv": "https://huggingface.co/datasets/lukebarousse/data_jobs/resolve/main/data_jobs.csv",
}


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    for name, url in FILES.items():
        dest = RAW / name
        if dest.exists() and dest.stat().st_size > 0:
            print(f"ok   {name} ({dest.stat().st_size / 1e6:.1f} MB)")
            continue
        print(f"get  {name} <- {url}")
        with requests.get(url, stream=True, timeout=60) as r:
            r.raise_for_status()
            with open(dest, "wb") as f:
                for chunk in r.iter_content(1 << 20):
                    f.write(chunk)
        print(f"done {name} ({dest.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
