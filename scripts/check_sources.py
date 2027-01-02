"""Check that the configured data-source and AI provider credentials work.

    python scripts/check_sources.py

Reads the project .env, makes one minimal request per configured service and
prints a status line per service. Never prints a key.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hail.config import load_env_file                     # noqa: E402
from hail.market_sources import fred_latest, twelvedata_quote, yahoo_quote   # noqa: E402
from hail.providers import ProviderRegistry               # noqa: E402
from hail.providers_http import providers_from_env       # noqa: E402


def report(name: str, fn) -> None:
    try:
        print(f"{name:<12} OK   {fn()}")
    except Exception as exc:  # noqa: BLE001
        print(f"{name:<12} FAIL {type(exc).__name__}: {str(exc)[:120]}")


def main() -> int:
    load_env_file()
    keys = {"FRED_API_KEY": "fred", "TWELVEDATA_API_KEY": "twelvedata", "GLM_API_KEY": "glm"}
    for var, name in keys.items():
        print(f"{name:<12} key {'present' if os.environ.get(var) else 'MISSING'}")

    def fred():
        return fred_latest("DGS10")

    def twelve():
        return {k: v for k, v in twelvedata_quote("XAU/USD").items() if k in ("symbol", "close", "currency")}

    def yahoo():
        return {k: v for k, v in yahoo_quote("GC=F").items() if k in ("symbol", "regularMarketPrice")}

    def glm():
        reg = ProviderRegistry()
        n = providers_from_env(reg)
        if not n:
            return "no HAIL_AI_PROVIDERS configured"
        rep = reg.complete([{"role": "user", "content": "Reply with the single word OK."}])
        return (f"{rep.provider}/{rep.model_id} answered ({rep.text.strip()[:20]!r})"
                + (f" after switch: {rep.reason}" if rep.switched else ""))

    report("fred", fred)
    report("twelvedata", twelve)
    report("yahoo", yahoo)
    report("glm", glm)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
