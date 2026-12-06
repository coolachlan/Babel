import logging
import os

import uvicorn

from .config import settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
os.environ.setdefault("HF_HOME", str(settings.data_dir / "hf-cache"))

if __name__ == "__main__":
    uvicorn.run("babel.api:app", host=os.environ.get("BABEL_HOST", "127.0.0.1"),
                port=int(os.environ.get("BABEL_PORT", "8000")), reload=False)
