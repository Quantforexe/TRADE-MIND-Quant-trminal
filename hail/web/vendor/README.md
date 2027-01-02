# Vendored browser assets (third-party)

Fetched once by `python -m hail.vendor` (also run by the Dockerfile and by `python -m hail` at start-up) from the
official release URLs below and verified against pinned SHA-256 digests in `hail/vendor.py`. The artefacts are not
committed; the licence and this notice are. The running application never contacts a CDN.

| File | Project | Version | Licence |
|---|---|---|---|
| `lightweight-charts.standalone.production.js` | TradingView Lightweight Charts | 4.2.3 | Apache License 2.0 (`LICENSE-lightweight-charts.txt`) |
| `topojson-client.min.js` | TopoJSON Client (Mike Bostock) | 3.1.0 | ISC ("https://github.com/topojson/topojson-client v3.1.0 Copyright 2019 Mike Bostock") |
| `countries-110m.json` | world-atlas (Natural Earth 1:110m country boundaries) | 2.0.2 | Natural Earth data are public domain; world-atlas package ISC |

Update a file by replacing it with the same file from the project's release archive and bumping the version here.
