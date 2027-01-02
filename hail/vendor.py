"""Vendored browser assets (charts, TopoJSON, world map) — fetched once and pinned by SHA-256.

The three third-party files the workstation needs at run time are not committed (they are minified third-party
artefacts); they are downloaded from their official release URLs and verified against a pinned digest. Run
``python -m hail.vendor`` once after cloning (the Dockerfile does it at build time and ``python -m hail`` does it
at start-up). A file that already exists with the right digest is never touched; nothing is downloaded at request
time, so the running application never depends on a third-party CDN.
"""

from __future__ import annotations

import hashlib
import logging
import sys
import urllib.request
from pathlib import Path

VENDOR_DIR = Path(__file__).resolve().parent / "web" / "vendor"
TIMEOUT_SECONDS = 30

ASSETS: dict[str, tuple[str, str]] = {
    "lightweight-charts.standalone.production.js": (
        "https://unpkg.com/lightweight-charts@4.2.3/dist/lightweight-charts.standalone.production.js",
        "c7dda807d662a95b3d257119ed315cec669e3bdf5aaece75c480a39307f23540"),
    "topojson-client.min.js": (
        "https://cdn.jsdelivr.net/npm/topojson-client@3.1.0/dist/topojson-client.min.js",
        "25cd02ae486cc5063e0215a4e4cfb15de83700c87ac48bac4d57dc6aaf3ebb89"),
    "countries-110m.json": (
        "https://cdn.jsdelivr.net/npm/world-atlas@2.0.2/countries-110m.json",
        "2516c915867c7baf18ddec727aec46c315541a07cfb3d79a6559b05d5e94eee8"),
}


def _digest(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def missing() -> list[str]:
    """Names of assets that are absent or do not match their pinned digest."""
    return [name for name, (_, sha) in ASSETS.items() if _digest(VENDOR_DIR / name) != sha]


def ensure_vendor(log=None) -> dict[str, str]:
    """Download any missing or corrupt asset; verify its digest before writing. Returns per-asset status."""
    status = {}
    for name, (url, sha) in ASSETS.items():
        target = VENDOR_DIR / name
        if _digest(target) == sha:
            status[name] = "present"
            continue
        try:
            with urllib.request.urlopen(url, timeout=TIMEOUT_SECONDS) as resp:
                data = resp.read()
        except Exception as exc:  # noqa: BLE001 - any network failure leaves the asset missing, never corrupt
            status[name] = f"download failed ({type(exc).__name__})"
            if log:
                log.warning("vendor asset %s not available: %s", name, type(exc).__name__)
            continue
        if hashlib.sha256(data).hexdigest() != sha:
            status[name] = "digest mismatch (not written)"
            if log:
                log.error("vendor asset %s failed digest verification", name)
            continue
        VENDOR_DIR.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        status[name] = "fetched"
        if log:
            log.info("vendor asset %s fetched and verified", name)
    return status


def main() -> int:
    log = logging.getLogger("hail.vendor")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    result = ensure_vendor(log)
    for name, state in result.items():
        print(f"{name}: {state}")
    return 0 if all(s in ("present", "fetched") for s in result.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
