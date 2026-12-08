"""Start the Babel server from anywhere:  backend/.venv/Scripts/python backend/run.py [--seed | --lan]

--seed  fill the library with sample content and exit
--lan   also listen on the Wi-Fi network so a phone can save to Babel (prints the address and
        share code; other devices must send the code)
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

if __name__ == "__main__":
    import runpy

    if "--seed" in sys.argv:
        runpy.run_module("babel.seed", run_name="__main__")
    else:
        if "--lan" in sys.argv:
            os.environ["BABEL_HOST"] = "0.0.0.0"
        runpy.run_module("babel", run_name="__main__")
