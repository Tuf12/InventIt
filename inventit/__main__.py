"""Run the local server: python -m inventit"""

from __future__ import annotations

import threading
import webbrowser

import uvicorn

from inventit.config import REPO_ROOT, load_settings


def _workbench_url(host: str, port: int) -> str:
    browse_host = host
    if browse_host in {"0.0.0.0", "::"}:
        browse_host = "127.0.0.1"
    return f"http://{browse_host}:{port}/"


def main() -> None:
    settings = load_settings()
    url = _workbench_url(settings.host, settings.port)
    package_dir = REPO_ROOT / "inventit"

    if settings.open_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url, new=0, autoraise=True)).start()

    print(f"InventIt workbench at {url}")
    if settings.dev_reload:
        print("Dev reload on (Python + inventit/static). Ctrl+C stops the server.")
    else:
        print("Ctrl+C stops the server.")

    uvicorn.run(
        "inventit.app:app",
        host=settings.host,
        port=settings.port,
        reload=settings.dev_reload,
        reload_dirs=[str(package_dir)] if settings.dev_reload else None,
    )


if __name__ == "__main__":
    main()