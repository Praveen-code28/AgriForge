"""Training CLI for the AgriForge global ML weather forecast layer.

Usage (real historical data from Open-Meteo, no fabrication):

    python -m ml.prediction.train --out models/weather

Pipeline:
1. Fetch real daily weather from Open-Meteo archive for the full location
   catalog (27 diverse locations, 2020..2026).
2. Build supervised rows (location + temporal features and +1/+3/+7 targets).
3. Split: held-out locations are removed entirely (cross-location eval);
   the remaining locations are split chronologically (train/val/test).
4. Train ONE HistGradientBoostingRegressor per (target, horizon) on the
   pooled training rows.
5. Evaluate on BOTH axes vs persistence and climatology baselines:
   - temporal test (future dates, known locations)
   - cross-location test (never-seen cities)
6. Keep a (target, horizon) model ONLY if its test MAE beats the best
   baseline on BOTH axes.
7. Persist kept models + metadata.json (geographic coverage inside).
"""

from __future__ import annotations

import logging
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from .artifacts import save_model_artifacts
from .baselines import best_baseline_metric, evaluate_baselines
from .dataset import (
    build_training_rows,
    fetch_many_locations,
    split_by_location,
    temporal_split_by_date,
)
from .features import FEATURE_COLUMNS, HORIZONS, TARGET_VARS, feature_vector_to_list
from .locations import (
    DEFAULT_END,
    DEFAULT_START,
    GLOBAL_MODEL_DIR_NAME,
    HELD_OUT_LOCATIONS,
    LOCATIONS,
    location_bounds,
)

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)


def _parse_date(value: str) -> date:
    return date.fromisoformat(value)


def _feature_matrix(df: pd.DataFrame) -> List[List[float]]:
    return [
        feature_vector_to_list({name: float(row[name]) for name in FEATURE_COLUMNS})
        for _, row in df.iterrows()
    ]


def _target_col(target: str, horizon: int) -> str:
    return f"{target}_target_{horizon}"


def _evaluate_axis(
    model: Any,
    test_df: pd.DataFrame,
    train_df: pd.DataFrame,
    target: str,
    horizon: int,
    full_df: Optional[pd.DataFrame] = None,
) -> Dict[str, Any]:
    """Evaluate model + baselines on a test axis (temporal or cross-location).

    Model predictions, persistence and climatology are computed for the same
    rows and metrics are reported on their shared valid subset, so the model
    vs. baseline comparison is apples-to-apples.
    """
    col = _target_col(target, horizon)
    test_rows = test_df.dropna(subset=[col]).reset_index(drop=True)
    if len(test_rows) < 10:
        return {"skipped": True, "reason": "insufficient test rows"}
    X_te = _feature_matrix(test_rows)
    y_pred = model.predict(X_te)
    if target == "precipitation":
        y_pred = [max(0.0, float(v)) for v in y_pred]
    metrics = evaluate_baselines(
        train_df, test_rows, target, horizon,
        model_preds=list(y_pred), full_df=full_df,
    )
    if not metrics or metrics.get("rows", 0) < 10:
        return {"skipped": True, "reason": "insufficient aligned test rows"}
    best_bl, best_bl_mae = best_baseline_metric(metrics)
    return {
        "skipped": False,
        "rows": metrics["rows"],
        "model": metrics["model"],
        "best_baseline": {"name": best_bl, "mae": best_bl_mae},
        "baselines": {k: v for k, v in metrics.items() if k in ("persistence", "climatology")},
    }


def train_global_model(
    output_root: Path,
    start: date = _parse_date(DEFAULT_START),
    end: date = _parse_date(DEFAULT_END),
    val_frac: float = 0.15,
    test_frac: float = 0.15,
    verbosity: int = 1,
) -> Dict[str, Any]:
    """Fetch real data for all locations, train a global model, evaluate, persist."""
    if end <= start:
        raise ValueError("end date must be after start date")

    logger.info(
        "Fetching real historical weather for %d locations (%s..%s)", len(LOCATIONS), start, end
    )
    raw = fetch_many_locations(LOCATIONS, start, end)
    if len(raw) < 1000:
        raise ValueError(f"Insufficient historical data: only {len(raw)} rows")

    rows = build_training_rows(raw)
    logger.info("Supervised rows: %d", len(rows))

    train_locs, heldout_locs = split_by_location(rows, HELD_OUT_LOCATIONS)
    logger.info(
        "Location split: %d train locations, %d held-out locations",
        train_locs["location_id"].nunique(),
        heldout_locs["location_id"].nunique(),
    )
    tr_df, val_df, te_df = temporal_split_by_date(train_locs, val_frac=val_frac, test_frac=test_frac)
    logger.info(
        "Temporal split -> train %d rows (%s..%s), val %d, test %d",
        len(tr_df), tr_df["date"].min(), tr_df["date"].max(), len(val_df), len(te_df),
    )
    heldout_te = heldout_locs.copy()
    logger.info(
        "Cross-location test -> %d rows from %d never-seen locations",
        len(heldout_te), heldout_te["location_id"].nunique(),
    )

    models: Dict[str, Any] = {}
    results: Dict[str, Any] = {}
    kept_count = 0

    for target in TARGET_VARS:
        for horizon in HORIZONS:
            col = _target_col(target, horizon)
            tr_clean = tr_df.dropna(subset=[col])
            if len(tr_clean) < 200:
                logger.warning("Skipping %s +%dd: insufficient training rows", target, horizon)
                continue
            y_train = tr_clean[col].tolist()
            X_tr = _feature_matrix(tr_clean)

            model = HistGradientBoostingRegressor(
                max_iter=300,
                learning_rate=0.08,
                max_depth=None,
                max_leaf_nodes=31,
                random_state=42,
            )
            model.fit(X_tr, y_train)

            temporal_full = pd.concat([tr_df, val_df, te_df], axis=0)
            temporal = _evaluate_axis(
                model, te_df, tr_df, target, horizon, full_df=temporal_full
            )
            cross_loc = _evaluate_axis(
                model, heldout_te, tr_df, target, horizon, full_df=heldout_te
            )

            kept = (
                not temporal.get("skipped")
                and not cross_loc.get("skipped")
                and temporal["model"]["mae"] < temporal["best_baseline"]["mae"]
                and cross_loc["model"]["mae"] < cross_loc["best_baseline"]["mae"]
            )
            results.setdefault(target, {})[str(horizon)] = {
                "kept": kept,
                "temporal": temporal,
                "cross_location": cross_loc,
            }
            if kept:
                models[f"{target}_{horizon}"] = model
                kept_count += 1
            logger.info(
                "%s %s +%dd  temporal_mae=%.4f (bl %s %.4f)  cross_mae=%.4f (bl %s %.4f)",
                "KEEP" if kept else "DROP",
                target, horizon,
                temporal["model"]["mae"], temporal["best_baseline"]["name"], temporal["best_baseline"]["mae"],
                cross_loc["model"]["mae"], cross_loc["best_baseline"]["name"], cross_loc["best_baseline"]["mae"],
            )

    save_model_artifacts(
        output_root,
        models=models,
        metadata={
            "training_data_source": "Open-Meteo Historical Archive API (ERA5-based reanalysis)",
            "training_start": start.isoformat(),
            "training_end": end.isoformat(),
            "geographic_coverage": location_bounds(),
            "held_out_locations": list(HELD_OUT_LOCATIONS),
            "split": {
                "method": (
                    "location-grouped holdout + chronological by-date split "
                    "(no shuffle, no leakage)"
                ),
                "held_out_locations": list(HELD_OUT_LOCATIONS),
                "temporal_val_frac": val_frac,
                "temporal_test_frac": test_frac,
                "train_dates": [tr_df["date"].min().isoformat(), tr_df["date"].max().isoformat()],
                "val_dates": [val_df["date"].min().isoformat(), val_df["date"].max().isoformat()],
                "temporal_test_dates": [te_df["date"].min().isoformat(), te_df["date"].max().isoformat()],
                "cross_location_rows": len(heldout_te),
            },
            "results": results,
            "kept_models": sorted(models.keys()),
        },
    )

    if verbosity >= 1:
        print(f"\nGlobal model trained on {len(LOCATIONS)} locations ({start}..{end})")
        print(f"Kept models ({kept_count}): {sorted(models.keys())}")
        print(f"Artifacts written to: {output_root / GLOBAL_MODEL_DIR_NAME}")

    return {
        "kept_models": sorted(models.keys()),
        "results": results,
        "output_dir": str(output_root / GLOBAL_MODEL_DIR_NAME),
    }


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Train AgriForge global ML weather forecast models")
    parser.add_argument("--out", default="models/weather", help="Root dir holding model dirs")
    parser.add_argument("--start", default=DEFAULT_START, help="YYYY-MM-DD")
    parser.add_argument("--end", default=DEFAULT_END, help="YYYY-MM-DD")
    parser.add_argument("--val-frac", type=float, default=0.15)
    parser.add_argument("--test-frac", type=float, default=0.15)
    args = parser.parse_args()

    train_global_model(
        output_root=Path(args.out),
        start=_parse_date(args.start),
        end=_parse_date(args.end),
        val_frac=args.val_frac,
        test_frac=args.test_frac,
    )


if __name__ == "__main__":
    main()
