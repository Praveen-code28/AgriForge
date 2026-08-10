"""Comparison baselines for the ML forecast models (location-aware).

- persistence:  y(t+h) = y(t)  (per location)
- climatology:  mean of the target over training data for the same
  day-of-year. Per-location when the location was seen in training;
  pooled across training locations otherwise (held-out locations are
  compared against what the model could have known).

The ML model is only kept if it beats the BEST of these baselines on the
temporal AND the cross-location evaluation axes.
"""

from __future__ import annotations

from typing import Dict, List, Optional

import pandas as pd


def _mae(y_true: List[float], y_pred: List[float]) -> float:
    return round(sum(abs(a - b) for a, b in zip(y_true, y_pred)) / len(y_true), 4)


def _rmse(y_true: List[float], y_pred: List[float]) -> float:
    n = len(y_true)
    return round((sum((a - b) ** 2 for a, b in zip(y_true, y_pred)) / n) ** 0.5, 4)


def _target_col(target: str, horizon: int) -> str:
    return f"{target}_target_{horizon}"


def _to_date(value) -> object:
    return value.date() if isinstance(value, pd.Timestamp) else value


def persistence_predictions(
    full_df: pd.DataFrame,
    test_df: pd.DataFrame,
    target: str,
    horizon: int,
) -> Dict[str, List[Optional[float]]]:
    """Persistence: predict y(t+h) = y(t), the observed value at the feature date.

    ``{target}_target_{h}`` at date t stores y(t+h). Therefore the observed
    value y(t) equals the value of that column at date (t-h) within the SAME
    location's full chronological frame. For temporal-split tests, ``full_df``
    must include the train/val rows so y(t) is recoverable for test rows.

    Returns a list aligned to ``test_df`` rows; entries are None when the
    observed value at (t-h) is unavailable (e.g. the leading days of a
    never-seen location's series). Callers must compare on the same rows.
    """
    from datetime import timedelta

    col = _target_col(target, horizon)
    predictions: List[Optional[float]] = []
    for loc_id, grp in test_df.groupby("location_id", sort=False):
        loc_full = full_df[full_df["location_id"] == loc_id].sort_values("date")
        index_by_date = {_to_date(d): i for i, d in enumerate(loc_full["date"])}
        col_values = loc_full[col].tolist()
        for d in grp["date"]:
            prev_idx = index_by_date.get(_to_date(d) - timedelta(days=horizon))
            if prev_idx is not None and pd.notna(col_values[prev_idx]):
                predictions.append(float(col_values[prev_idx]))
            else:
                predictions.append(None)
    return {"predictions": predictions}


def _doy_means(train_df: pd.DataFrame, col: str) -> Dict:
    train = train_df.copy()
    train["_doy"] = train["date"].apply(lambda d: d.timetuple().tm_yday)
    pooled = train.groupby("_doy")[col].mean()
    per_loc = {
        loc_id: grp.groupby("_doy")[col].mean()
        for loc_id, grp in train.groupby("location_id")
    }
    return {"pooled": pooled, "per_loc": per_loc}


def climatology_predictions(train_df: pd.DataFrame, test_df: pd.DataFrame, target: str, horizon: int) -> Dict[str, List[Optional[float]]]:
    """Climatology: DOY mean target; per-location when known, else pooled.

    Returns a list aligned to ``test_df`` rows (always populated).
    """
    col = _target_col(target, horizon)
    doy = _doy_means(train_df, col)
    pooled: pd.Series = doy["pooled"]
    per_loc = doy["per_loc"]
    predictions: List[Optional[float]] = []
    for loc_id, grp in test_df.groupby("location_id", sort=False):
        loc_doy = per_loc.get(loc_id)
        for d in grp["date"]:
            doy_val = d.timetuple().tm_yday
            if loc_doy is not None and doy_val in loc_doy.index and pd.notna(loc_doy.get(doy_val)):
                predictions.append(float(loc_doy.get(doy_val)))
            else:
                predictions.append(float(pooled.get(doy_val, pooled.mean())))
    return {"predictions": predictions}


def _filtered_metrics(
    y_true: List[float],
    model_preds: List[Optional[float]],
    persistence: List[Optional[float]],
    climatology: List[Optional[float]],
) -> Dict[str, dict]:
    """Compute model + baseline metrics on the shared subset of valid rows."""
    keep = [
        i for i in range(len(y_true))
        if model_preds[i] is not None
        and persistence[i] is not None
        and climatology[i] is not None
    ]
    results: Dict[str, dict] = {}
    if not keep:
        return results
    y = [y_true[i] for i in keep]
    results["model"] = {
        "mae": _mae(y, [model_preds[i] for i in keep]),
        "rmse": _rmse(y, [model_preds[i] for i in keep]),
    }
    results["persistence"] = {
        "mae": _mae(y, [persistence[i] for i in keep]),
        "rmse": _rmse(y, [persistence[i] for i in keep]),
    }
    results["climatology"] = {
        "mae": _mae(y, [climatology[i] for i in keep]),
        "rmse": _rmse(y, [climatology[i] for i in keep]),
    }
    results["rows"] = len(keep)
    return results


def evaluate_baselines(
    train_df: pd.DataFrame,
    test_df: pd.DataFrame,
    target: str,
    horizon: int,
    model_preds: Optional[List[float]] = None,
    full_df: Optional[pd.DataFrame] = None,
) -> Dict[str, dict]:
    """Compute MAE/RMSE for model and baselines on the identical row subset.

    ``full_df`` should be the full chronological series per location so the
    persistence baseline can recover y(t) for test rows; it defaults to
    train_df + test_df. All predictions are aligned to ``test_df`` rows and
    compared only on rows where every prediction is available.
    """
    col = _target_col(target, horizon)
    test_rows = test_df.dropna(subset=[col])
    y_true = test_rows[col].tolist()
    if full_df is None:
        full_df = pd.concat([train_df, test_df], axis=0)
    persistence = persistence_predictions(full_df, test_rows, target, horizon)["predictions"]
    climatology = climatology_predictions(train_df, test_rows, target, horizon)["predictions"]
    if model_preds is None:
        model_preds = [float(v) if v is not None else None for v in y_true]
    return _filtered_metrics(y_true, model_preds, persistence, climatology)


def best_baseline_metric(baseline_results: Dict[str, dict]):
    """Return (name, mae) of the baseline with the lowest test MAE.

    Only persistence and climatology are eligible baselines (the model's own
    metric is never a baseline).
    """
    valid = {
        k: v["mae"]
        for k, v in baseline_results.items()
        if k in ("persistence", "climatology") and v.get("mae") is not None
    }
    if not valid:
        raise ValueError("No valid baseline metrics available")
    best = min(valid, key=valid.get)
    return best, float(valid[best])
