"""Start the Babel server from anywhere:  backend/.venv/Scripts/python backend/run.py [--seed]"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

if __name__ == "__main__":
    import runpy

    if "--seed" in sys.argv:
        runpy.run_module("babel.seed", run_name="__main__")
    else:
        runpy.run_module("babel", run_name="__main__")
