"""Load native thread defaults before importing numerical libraries."""
import os
from pathlib import Path

from dotenv import dotenv_values


def _configure_threads() -> None:
    values = dotenv_values(Path(__file__).resolve().parents[2] / ".env")
    for name, default in (("OMP_NUM_THREADS", "2"), ("OPENBLAS_NUM_THREADS", "1")):
        os.environ.setdefault(name, values.get(name) or default)


_configure_threads()
