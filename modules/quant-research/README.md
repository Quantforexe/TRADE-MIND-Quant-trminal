# Quant research module (part of TradeMind — Made by HAIL)

This directory holds the quantitative research package `quant_research` (formerly the standalone
repository `Quantforexe/quant-research-by-newton-`, whose history remains there). It is a
self-contained research module: causal market-structure detection (QML, key levels, MSS),
synthetic data generation, event studies and falsification-first strategy evaluation. It is not
imported by the TradeMind backend at runtime; run it from this directory:

```bash
cd modules/quant-research
pip install -r requirements.txt
python -m pytest            # research test-suite
```

Large research outputs (raw simulations, event dumps, figures) are not versioned here.

---

# Quant Research by Newton

A quantitative market-research, strategy-validation and algorithmic-trading
research platform. We treat proprietary trading concepts (QML market structure,
Turtle Soup, SMT divergence, Quarterly Theory) as **hypotheses to be tested
empirically** — not as facts.

## Status

- **QML edge study (complete):** 100 years × 5 environments × 5 seeds of
  synthetic gold-like H1 data (15M bars). Verdict — **no meaningful edge**;
  see [docs/QML_EDGE_REPORT.md](docs/QML_EDGE_REPORT.md) and the
  pre-registered [docs/QML_EDGE_SPEC.md](docs/QML_EDGE_SPEC.md).
- **Phase 1–4 (platform):** repository audit, data infrastructure,
  market-structure foundation (swings / HTF key levels / MSS), and the QML
  detector v0.1 with unit tests — done. See
  [docs/RESEARCH_SPECIFICATION.md](docs/RESEARCH_SPECIFICATION.md).
- Legacy "FX factor first pass" study (momentum is dead in FX 2007–2026;
  short-term reversal weak) lives in `studies/fx_factor_study/`.

## Layout

```
config/            YAML configuration for every model (all thresholds live here)
docs/              research specification, phase reports
src/quant_research/
  data/            providers, validation, OHLCV cache
  market_structure/ swings, HTF key levels, MSS
  models/          qml/ (turtle_soup, smt, quarterly_theory later)
  events/          registry, outcomes
  research/        experiments & statistics (later)
studies/           completed standalone studies
scripts/           download_data.py, detect_events.py, run_research.py
tests/             unit tests (synthetic-candle fixtures)
data/              local cache (gitignored)
```

## Quickstart

```bash
pip install -r requirements.txt
python scripts/download_data.py          # daily OHLC for 25 FX pairs
python scripts/detect_events.py          # QML detection + outcome stats
pytest                                   # unit tests
```

## Research integrity rules

No look-ahead in detection (swings confirm after k bars; HTF levels activate
after their period closes). Outcomes are measured only after terminal event
status. Assumptions that the Master Spec forbids us to invent are listed as
A-1…A-12 in the specification and exposed in `config/`.
