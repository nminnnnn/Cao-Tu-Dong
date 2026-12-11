import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def pytest_configure(config):
    if config.option.basetemp is None and "PYTEST_DEBUG_TEMPROOT" not in os.environ:
        test_data = ROOT / "test-data"
        test_data.mkdir(exist_ok=True)
        os.environ["PYTEST_DEBUG_TEMPROOT"] = str(test_data)
