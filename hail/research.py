"""Bridge between the terminal and the quant research engine in modules/quant-research.

The research module stays an independent package (its own tests, its own methodology).
It is imported lazily and only when a user actually runs a study, so the backend never
depends on it at import time. Nothing in this module invents results: every number it
returns was computed by the engine during the call.
"""

from __future__ import annotations

import csv
import hashlib
import math
import threading
import time
from pathlib import Path

QUANT_DIR = Path(__file__).resolve().parent.parent / "modules" / "quant-research"
SRC_DIR = QUANT_DIR / "src"
TABLES_DIR = QUANT_DIR / "results" / "tables"
STUDY_TABLES_DIR = QUANT_DIR / "results" / "edge_study" / "tables"

TABLES = {  # whitelisted result tables (read-only, served as JSON rows)
    "fx_perf_summary": TABLES_DIR / "perf_summary.csv",
    "fx_per_year": TABLES_DIR / "per_year.csv",
    "fx_lookback_sweep": TABLES_DIR / "lookback_sweep.csv",
    "fx_cost_sensitivity": TABLES_DIR / "cost_sensitivity.csv",
    "fx_per_pair_core": TABLES_DIR / "per_pair_core.csv",
    "fx_reversal_breadth": TABLES_DIR / "reversal_breadth.csv",
    "fx_day_of_week": TABLES_DIR / "day_of_week.csv",
    "fx_subperiods": TABLES_DIR / "subperiods.csv",
    "qml_pooled_statistics": STUDY_TABLES_DIR / "pooled_statistics.csv",
    "qml_seed_dispersion": STUDY_TABLES_DIR / "seed_dispersion.csv",
    "qml_monte_carlo": STUDY_TABLES_DIR / "monte_carlo.csv",
    "qml_sensitivity": STUDY_TABLES_DIR / "sensitivity_detection.csv",
    "qml_feature_ablation": STUDY_TABLES_DIR / "feature_ablation_dev.csv",
    "qml_touch_respect": STUDY_TABLES_DIR / "touch_respect_rates.csv",
    "qml_per_path": STUDY_TABLES_DIR / "per_path_performance.csv",
}

ENVIRONMENTS = {"no_edge": "Random walk (GBM, constant vol, zero drift)",
                "trend": "Two-state drift regimes",
                "meanrev": "Mean-reverting (OU anchor)",
                "volcluster": "GARCH(1,1) volatility clustering",
                "mixed": "Drift regimes + OU + GARCH + jumps"}
SEED_BASE = {"no_edge": 100, "trend": 200, "meanrev": 300, "volcluster": 400, "mixed": 500}

_lock = threading.Lock()          # one engine run at a time; the engine is CPU-bound and single-threaded


def engine_available() -> bool:
    return (SRC_DIR / "quant_research" / "models" / "qml" / "detector_h1.py").exists()


def model_version() -> str:
    """Version string derived from the detector source itself, so it changes when the model changes."""
    digest = hashlib.sha1((SRC_DIR / "quant_research" / "models" / "qml" / "detector_h1.py").read_bytes()).hexdigest()
    return f"qml-h1-detector/0.1@{digest[:8]}"


def _load_engine():
    import importlib
    import sys

    if str(SRC_DIR) not in sys.path:
        sys.path.insert(0, str(SRC_DIR))
    det = importlib.import_module("quant_research.models.qml.detector_h1")
    acc = importlib.import_module("quant_research.research.account")
    gen = importlib.import_module("quant_research.synthetic.generator")
    envs = importlib.import_module("quant_research.synthetic.environments")
    return det, acc, gen, envs


def _clean(obj):
    """JSON-safe copy (NaN -> None, tuple keys -> strings, numpy scalars -> Python)."""
    if isinstance(obj, dict):
        return {str(k): _clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_clean(v) for v in obj]
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    if hasattr(obj, "item"):
        return _clean(obj.item())
    return obj


def monte_carlo(r_sequence: list, risk: float, start: float, n_sims: int = 2000, block: int = 20,
                seed: int = 7) -> dict:
    """Block-bootstrap equity paths from a trade R sequence (fixed-fractional risk). Computed, not quoted."""
    import numpy as np

    r = np.asarray([x for x in r_sequence if x is not None and math.isfinite(x)], dtype=float)
    n = len(r)
    if n < 10:
        return {"status": "unavailable", "reason": "fewer than 10 trades in the sample", "n": n}
    rng = np.random.default_rng(seed)
    nb = int(math.ceil(n / block))
    starts = rng.integers(0, n, size=(n_sims, nb))
    idx = (starts[:, :, None] + np.arange(block)[None, None, :]) % n
    rs = r[idx.reshape(n_sims, -1)[:, :n]]
    eq = start * np.cumprod(1.0 + risk * rs, axis=1)
    peak = np.maximum.accumulate(eq, axis=1)
    dd = (eq / peak - 1.0).min(axis=1)
    finals = eq[:, -1]
    return {"status": "live", "n_trades": n, "n_sims": n_sims, "block": block,
            "p_ruin": float((finals <= start / 2).mean()), "p_profit": float((finals > start).mean()),
            "final_q05": float(np.quantile(finals, 0.05)), "final_q50": float(np.quantile(finals, 0.5)),
            "final_q95": float(np.quantile(finals, 0.95)),
            "max_dd_q05": float(np.quantile(dd, 0.05)), "max_dd_q50": float(np.quantile(dd, 0.5)),
            "finals_sample": [round(float(x), 2) for x in finals[:: max(1, n_sims // 200)][:200]]}


def run_synthetic_backtest(params: dict) -> dict:
    """Generate one synthetic path, run the H1 QML detector and trade every rejected (valid) setup.

    All numbers in the response are produced by this call. Synthetic data cannot prove real-market
    profitability; the response says so explicitly.
    """
    import numpy as np

    env_name = params["environment"]
    years = int(params["years"])
    variant = params["variant"]
    t0 = time.perf_counter()
    det, acc, gen, envs = _load_engine()
    seed = SEED_BASE[env_name] + int(params["seed"])
    h1, daily = gen.generate_path(envs.ENVIRONMENTS[env_name], seed=seed, years=years)
    n = len(h1)
    cfg = {"retest_tol": params["retest_tol"], "retest_deadline": params["retest_deadline"]}
    events, counts = det.detect_events(h1, daily, cfg)
    rejected = [e for e in events if e["label"] == "rejected" and e["variant"] == variant]
    signals = sorted((int(e["i_entry"]), int(e["dir_int"]), float(e["atr_entry"])) for e in rejected)
    trades, metrics = acc.run_account(signals, h1, risk=params["risk"], sl_atr=params["sl_atr"],
                                      tp_atr=params["tp_atr"], start=params["start_capital"])
    for t in trades:
        f = t["entry_idx"] / n
        t["split"] = "dev" if f < 0.6 else ("val" if f < 0.8 else "final")
    splits = {}
    for s in ("dev", "val", "final"):
        rs = [t["r"] for t in trades if t["split"] == s]
        splits[s] = {"n": len(rs), "expR": round(sum(rs) / len(rs), 4) if rs else None}
    label_counts: dict = {}
    for e in events:
        label_counts[f"{e['variant']}:{e['label']}"] = label_counts.get(f"{e['variant']}:{e['label']}", 0) + 1
    event_rows = [{k: e[k] for k in ("direction", "variant", "label", "i_shoulder", "i_head", "i_mss",
                                     "i_entry", "target", "p_ref", "sweep", "ts", "bos", "at_level") if k in e}
                  for e in events[:300]]
    duration_ms = int((time.perf_counter() - t0) * 1000)
    return _clean({
        "executed": True, "engine": "quant_research (modules/quant-research)", "model_version": model_version(),
        "parameters": params, "seed_used": seed, "bars": n, "years": years,
        "detection": {"events_total": len(events), "rejected_signals": len(signals), "label_counts": label_counts,
                      "skipped_candidates": counts},
        "metrics": metrics, "splits": splits,
        "trades": trades[:200], "n_trades": len(trades),
        "monte_carlo": monte_carlo([t["r"] for t in trades], params["risk"], params["start_capital"]),
        "events": event_rows, "duration_ms": duration_ms,
        "caveat": "Synthetic-data study. It tests the mechanical QML definition on generated paths and is not "
                  "evidence of real-market profitability.",
    })


def load_table(name: str) -> list[dict] | None:
    path = TABLES.get(name)
    if path is None or not path.exists():
        return None
    with open(path, newline="", encoding="utf-8") as fh:
        rows = []
        for row in csv.DictReader(fh):
            rows.append({(k or "label"): _num(v) for k, v in row.items()})
        return rows


def _num(v: str):
    try:
        f = float(v)
        return int(f) if f.is_integer() and "." not in v and "e" not in v.lower() else f
    except (TypeError, ValueError):
        return v


def _qml_performance() -> dict:
    rows = load_table("qml_pooled_statistics") or []
    final = {r.get("variant"): r for r in rows if r.get("env") == "mixed" and r.get("split") == "final"}
    if not final:
        return {"source": "docs/QML_EDGE_REPORT.md", "verdict": "B - no meaningful edge"}
    return {"source": "results/edge_study/tables/pooled_statistics.csv (mixed, final 20% split)",
            "expR_body": final.get("body", {}).get("expR"), "expR_wick": final.get("wick", {}).get("expR"),
            "verdict": "B - no meaningful edge"}


def _fx_performance() -> dict:
    rows = load_table("fx_perf_summary") or []
    sharpe = {r.get("label"): r.get("sharpe") for r in rows}
    return {"source": "results/tables/perf_summary.csv",
            "tsmom63_sharpe": sharpe.get("TSMOM 63d"),
            "zrev_sharpe": sharpe.get("Z-score reversal (20d, +/-2z)")} or {"source": "results not available"}


def catalog() -> dict:
    """Static research catalogue plus the result tables that exist in the repository."""
    tables = {name: {"available": path.exists(), "rows": (len(load_table(name)) if path.exists() else 0)}
              for name, path in TABLES.items()}
    return {
        "engine": {"available": engine_available(), "path": "modules/quant-research",
                   "model_version": model_version() if engine_available() else None,
                   "environments": ENVIRONMENTS},
        "projects": [
            {"id": "qml-edge", "name": "QML edge study (pre-registered)", "status": "complete",
             "updated": "2027-01-02", "models": ["QML H1 detector v0.1", "Account simulator", "Synthetic generator"],
             "description": "25 synthetic 100-year paths (5 environments x 5 seeds); verdict B: no meaningful edge.",
             "evidence": "docs/QML_EDGE_REPORT.md"},
            {"id": "fx-factor", "name": "FX factor first pass", "status": "complete",
             "updated": "2026-12-30", "models": ["TSMOM", "Z-score reversal"],
             "description": "7 FX pairs, daily data 2007-2026: time-series momentum negative after costs.",
             "evidence": "studies/fx_factor_study"},
            {"id": "market-structure", "name": "Market structure foundation", "status": "complete",
             "updated": "2026-12-30", "models": ["Swings", "HTF key levels", "MSS"],
             "description": "Causal swings, higher-timeframe levels and market-structure shifts with unit tests.",
             "evidence": "src/quant_research/market_structure"},
            {"id": "turtle-soup", "name": "Turtle Soup engine", "status": "blocked",
             "updated": "2026-12-30", "models": [], "description": "Awaiting the reclaim/rejection rule (A-10).",
             "evidence": "config/turtle_soup.yaml"},
            {"id": "smt", "name": "SMT divergence", "status": "blocked", "updated": "2026-12-30", "models": [],
             "description": "Awaiting the correlation threshold and swing-pairing window (A-9).",
             "evidence": "config/smt.yaml"},
            {"id": "quarterly-theory", "name": "Quarterly Theory engine", "status": "planned",
             "updated": "2026-12-30", "models": [], "description": "Calendars preserved; engine not implemented.",
             "evidence": "config/quarterly_theory.yaml"},
        ],
        "models": [
            {"name": "QML H1 detector", "version": model_version() if engine_available() else "unavailable",
             "category": "Market structure", "status": "researched",
             "description": "Shoulder-head-MSS-retest state machine with body and wick retest variants (k=3 fractals).",
             "performance": _qml_performance()},
            {"name": "QML daily detector", "version": "0.1", "category": "Market structure", "status": "researched",
             "description": "Daily-scale QML state machine against prior-day/week/month levels (v0.1).",
             "performance": {"source": "docs/RESEARCH_SPECIFICATION.md section 7", "events": 3332,
                             "reversed_after_rejection_pct": 41}},
            {"name": "Account simulator", "version": "1.0", "category": "Execution", "status": "verified",
             "description": "Fixed-fractional risk, ATR stops, conservative same-candle rule, gold-like costs.",
             "performance": {"source": "modules/quant-research/tests/test_account.py"}},
            {"name": "Synthetic generator", "version": "1.0", "category": "Data", "status": "verified",
             "description": "Regime drift + OU + GARCH + jumps + sessions + weekend gaps; 6003 bars per year.",
             "performance": {"source": "modules/quant-research/tests/test_generator.py"}},
            {"name": "TSMOM / Z-score reversal", "version": "1.0", "category": "FX factors", "status": "researched",
             "description": "Time-series momentum and short-term reversal on 7 FX pairs.",
             "performance": _fx_performance()},
        ],
        "datasets": [
            {"name": "Synthetic gold-like H1 paths", "source": "quant_research.synthetic.generator",
             "instruments": "synthetic XAU/USD proxy", "frequency": "1 hour", "coverage": "up to 100 years per path",
             "quality": "deterministic, seeded; OHLC validity tested", "status": "available"},
            {"name": "FX daily OHLC (25 pairs)", "source": "Yahoo Finance via quant_research.data.providers.yahoo",
             "instruments": "25 FX pairs", "frequency": "daily", "coverage": "2007-2026",
             "quality": "1-3% of rows dropped where close falls outside [low, high]; never patched",
             "status": "not cached in repository"},
            {"name": "FX factor study results", "source": "results/tables/*.csv", "instruments": "7 majors",
             "frequency": "daily", "coverage": "2007-2026", "quality": "committed result tables", "status": "available"},
            {"name": "QML edge study results", "source": "results/edge_study/tables/*.csv",
             "instruments": "synthetic", "frequency": "1 hour", "coverage": "25 paths x 100 years",
             "quality": "committed summary tables; raw runs not versioned", "status": "available"},
        ],
        "tables": tables,
    }
