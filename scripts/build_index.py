"""Parse PDFs -> chunks -> embed -> presist the retrieval index."""

from data2qa.config import ExperimentConfig
from data2qa.evaluation import build_index


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--config_path", type=str, required=True)
    args = ap.parse_args()
    build_index(ExperimentConfig.from_yaml(args.config_path))
