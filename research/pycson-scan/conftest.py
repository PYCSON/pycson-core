"""Make ``pycson_scan`` importable when pytest is started from another directory."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
