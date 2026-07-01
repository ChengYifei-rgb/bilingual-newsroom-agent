from __future__ import annotations

import multiprocessing
import os
import socket
import sys
import threading
import webbrowser
from pathlib import Path

# Explicit imports let PyInstaller discover runtime modules that Streamlit loads
# later from the bundled application script.
import app.agents.pipeline  # noqa: F401
import app.export.renderers  # noqa: F401
import app.ingestion.readers  # noqa: F401
import app.llm.client  # noqa: F401
import app.review.style  # noqa: F401


def bundle_root() -> Path:
    """Return the source root in development or PyInstaller's data directory."""
    frozen_root = getattr(sys, "_MEIPASS", None)
    return Path(frozen_root) if frozen_root else Path(__file__).resolve().parent


def choose_port(preferred: int = 8501) -> int:
    configured = os.getenv("NEWSROOM_PORT", "").strip()
    if configured:
        try:
            preferred = int(configured)
        except ValueError as exc:
            raise ValueError("NEWSROOM_PORT must be an integer.") from exc
    if not 1 <= preferred <= 65535:
        raise ValueError("Port must be between 1 and 65535.")

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        try:
            probe.bind(("127.0.0.1", preferred))
            return preferred
        except OSError:
            probe.bind(("127.0.0.1", 0))
            return int(probe.getsockname()[1])


def main() -> int:
    multiprocessing.freeze_support()
    root = bundle_root()
    app_script = root / "app" / "ui" / "streamlit_app.py"
    if not app_script.exists():
        raise FileNotFoundError(f"Bundled Streamlit app not found: {app_script}")

    port = choose_port()
    url = f"http://127.0.0.1:{port}"
    os.environ["STREAMLIT_BROWSER_GATHER_USAGE_STATS"] = "false"
    os.environ["STREAMLIT_SERVER_HEADLESS"] = "true"

    print("Bilingual Newsroom Agent")
    print(f"Local URL: {url}")
    print("Keep this window open while using the app. Close it to stop the app.")
    threading.Timer(2.5, lambda: webbrowser.open(url)).start()

    from streamlit.web import cli as streamlit_cli

    sys.argv = [
        "streamlit",
        "run",
        str(app_script),
        "--server.address=127.0.0.1",
        f"--server.port={port}",
        "--server.headless=true",
        "--browser.gatherUsageStats=false",
        "--global.developmentMode=false",
    ]
    return int(streamlit_cli.main() or 0)


if __name__ == "__main__":
    raise SystemExit(main())
