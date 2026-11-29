"""One low-cost live Ember probe: python -m inventit.probe

Refuses to call if MODEL_API_KEY is not set in environment or .env.
Prints status and usage only. Does not print the key.
"""

from __future__ import annotations

import json

from inventit.adapters.ember import probe_ember
from inventit.config import load_settings


def main() -> int:
    result = probe_ember(load_settings())
    print(json.dumps(result, indent=2))
    return 0 if result.get("ok") or not result.get("called") else 1


if __name__ == "__main__":
    raise SystemExit(main())
