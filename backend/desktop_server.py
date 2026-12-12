from __future__ import annotations

import argparse
import sys
from pathlib import Path

import uvicorn
from dotenv import load_dotenv


def desktop_environment_file() -> Path:
    if getattr(sys, "frozen", False):
        return Path.home() / "Library" / "Application Support" / "Villian" / ".env"
    return Path(__file__).resolve().parent / ".env"


def main() -> None:
    # Load desktop credentials before importing the API app so its provider config is initialized.
    load_dotenv(desktop_environment_file(), override=False)
    from app.main import app

    parser = argparse.ArgumentParser(description="Villian local API sidecar")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    arguments = parser.parse_args()
    uvicorn.run(
        app,
        host=arguments.host,
        port=arguments.port,
        log_level="warning",
        access_log=False,
        reload=False,
    )


if __name__ == "__main__":
    main()
