"""Run the HAIL backend: ``python -m hail``.

Binding is taken from Settings (HAIL_HOST, then HAIL_PORT or the PORT injected
by hosts such as Render). The default is 127.0.0.1:8080 — loopback only.
Binding to 0.0.0.0 is refused unless HAIL_ALLOW_PUBLIC=1 is set (an explicit
operator decision, e.g. inside a container behind a cloud proxy). Production
mode requires TLS: either a local certificate (private LAN) or
HAIL_TLS_TERMINATED_UPSTREAM=1 when a trusted proxy terminates TLS.
"""

from __future__ import annotations

import logging
import sys

from .config import Settings


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        settings = Settings.from_env()
        settings.validate()
    except ValueError as exc:
        print(f"configuration error: {exc}", file=sys.stderr)
        return 2
    if settings.host == "0.0.0.0" and not settings.allow_public:
        print("refusing to bind 0.0.0.0 (public exposure) — set HAIL_ALLOW_PUBLIC=1 to override",
              file=sys.stderr)
        return 2
    from .vendor import ensure_vendor, missing

    if missing():
        print(f"fetching {len(missing())} browser asset(s) (charts, map)...", file=sys.stderr)
    ensure_vendor(logging.getLogger("hail.vendor"))
    if missing():
        print("warning: browser assets still missing " + ", ".join(missing()) +
              "; charts and the world map will be unavailable until 'python -m hail.vendor' succeeds", file=sys.stderr)

    import uvicorn

    from .api.app import create_app

    app = create_app(settings)
    from . import product_title

    print(f"{product_title()} backend listening on {settings.host}:{settings.port} "
          f"({settings.environment})", file=sys.stderr)
    uvicorn.run(app, host=settings.host, port=settings.port, log_level="info",
                ssl_certfile=settings.tls_certfile, ssl_keyfile=settings.tls_keyfile,
                proxy_headers=settings.tls_terminated_upstream,
                forwarded_allow_ips="*" if settings.tls_terminated_upstream else None)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
