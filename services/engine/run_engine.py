"""Standalone desktop entrypoint for Pretell FastAPI + WebSocket engine."""

from __future__ import annotations

import argparse
import multiprocessing
import os
import sys
from pathlib import Path

import uvicorn


def main() -> None:
    multiprocessing.freeze_support()

    parser = argparse.ArgumentParser(description="Pretell AI Trading Engine")
    parser.add_argument(
        "--host",
        default=os.environ.get("PRETELL_ENGINE_HOST", "127.0.0.1"),
        help="Host interface to bind",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("PRETELL_ENGINE_PORT", "8000")),
        help="TCP port to listen on",
    )
    args = parser.parse_args()

    # Ensure engine package root is importable both in source and frozen builds
    base_dir = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    if str(base_dir) not in sys.path:
        sys.path.insert(0, str(base_dir))

    from app.main import app

    uvicorn.run(
        app,
        host=args.host,
        port=args.port,
        log_level="info",
        ws="websockets",
    )


if __name__ == "__main__":
    main()
