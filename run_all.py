"""Rebuild the project from the raw files in data/raw.

    python run_all.py                     # every stage, in order (about 3 minutes)
    python run_all.py stress_test figures # selected stages only

Stages: bronze, silver, gold, test, exposure, observed_model, pricing, loan_book, stress_test,
        test_analysis, figures, dashboard_data, notebooks
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

import exposure  # noqa: E402
import gold  # noqa: E402
import ingest_bronze  # noqa: E402
import loan_book  # noqa: E402
import observed_model  # noqa: E402
import pricing  # noqa: E402
import silver  # noqa: E402
import stress_test  # noqa: E402


def _pytest(path) -> None:
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", str(path)], cwd=ROOT)
    if r.returncode:
        sys.exit(f"tests failed: {path.name}")


def run_tests() -> None:
    _pytest(ROOT / "tests" / "test_pipeline.py")


def run_analysis_tests() -> None:
    _pytest(ROOT / "tests" / "test_analysis.py")


def figures() -> None:
    import figures as f
    f.build()


def notebooks() -> None:
    subprocess.run([sys.executable, str(ROOT / "src" / "build_notebooks.py")], check=True, cwd=ROOT)


def dashboard_data() -> None:
    import export_dashboard_data as e
    e.build()


STAGES = {
    "bronze": ingest_bronze.ingest, "silver": silver.build, "gold": gold.build, "test": run_tests,
    "exposure": exposure.run, "observed_model": observed_model.run, "pricing": pricing.run,
    "loan_book": loan_book.build, "stress_test": stress_test.run, "test_analysis": run_analysis_tests,
    "figures": figures,
    "dashboard_data": dashboard_data, "notebooks": notebooks,
}

if __name__ == "__main__":
    wanted = sys.argv[1:] or list(STAGES)
    for s in wanted:
        if s not in STAGES:
            sys.exit(f"unknown stage {s}; choose from {', '.join(STAGES)}")
    for s in wanted:
        print(f"\n== {s}")
        STAGES[s]()
