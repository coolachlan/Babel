import logging
import os

import uvicorn

from .config import settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
os.environ.setdefault("HF_HOME", str(settings.data_dir / "hf-cache"))


def _lan_banner(port: int) -> None:
    from .access import lan_addresses, share_code

    settings.ensure_dirs()
    addrs = lan_addresses() or ["<this laptop's Wi-Fi IP>"]
    print("\n  Babel is reachable from your phone (same Wi-Fi):")
    for a in addrs:
        print(f"    http://{a}:{port}")
    print(f"  Share code: {share_code(settings.data_dir)}")
    print("  (Requests from other devices must send  Authorization: Bearer <share code>)\n")


if __name__ == "__main__":
    host = os.environ.get("BABEL_HOST", "127.0.0.1")
    port = int(os.environ.get("BABEL_PORT", "8000"))
    if host not in ("127.0.0.1", "localhost", "::1"):
        _lan_banner(port)
    uvicorn.run("babel.api:app", host=host, port=port, reload=False)
