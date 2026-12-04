"""Stand-in for `claude` during load tests (LLM simulated): reads stdin, sleeps, prints nothing.
The sleep comes from stub_sleep.txt next to this file (default 15 s), so one running app can hold
the active-analysis cap for a long or a short time. Empty output makes the analysis fail cleanly."""

import sys
import time
from pathlib import Path

sys.stdin.read()
f = Path(__file__).with_name("stub_sleep.txt")
time.sleep(float(f.read_text().strip()) if f.exists() else 15.0)
