"""Run the local server: python -m inventit"""

from __future__ import annotations

import uvicorn

from inventit.config import load_settings


def main() -> None:
    settings = load_settings()
    uvicorn.run(
        "inventit.app:app",
        host=settings.host,
        port=settings.port,
        reload=False,
    )


if __name__ == "__main__":
    main()
