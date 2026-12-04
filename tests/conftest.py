import sys
from pathlib import Path

# Make `tests/fakes.py` importable as `fakes` from unit and integration tests.
sys.path.insert(0, str(Path(__file__).resolve().parent))
