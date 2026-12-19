"""Univariate forecasting with walk-forward backtesting against naive baselines."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta
import json
from typing import Callable

import numpy as np
from sqlalchemy.orm import Session

from app.models import Enquiry, ForecastRun, Job, Quote


def _week_start(value: date | datetime) -> date:
    if isinstance(value, datetime):
        value = value.date()
    return value - timedelta(days=value.weekday())


def weekly_series(db: Session) -> dict[str, list[tuple[date, float]]]:
    enquiry_counts: dict[date, float] = defaultdict(float)
    demand_qty: dict[date, float] = defaultdict(float)
    workload: dict[date, float] = defaultdict(float)

    for enquiry in db.query(Enquiry).all():
        week = _week_start(enquiry.created_at)
        enquiry_counts[week] += 1
        if enquiry.quantity:
            demand_qty[week] += enquiry.quantity

    for job in db.query(Job).all():
        start = job.planned_start or (job.created_at.date() if job.created_at else date.today())
        week = _week_start(start)
        workload[week] += float(job.doors_completed or 0) or 1.0

    # Include open quotes as near-term workload pressure.
    for quote in db.query(Quote).filter(Quote.status.in_(["approved", "sent", "accepted"])).all():
        week = _week_start(quote.created_at)
        qty = sum(line.quantity for line in quote.lines) or 1
        workload[week] += qty * 0.25

    def _fill(series: dict[date, float]) -> list[tuple[date, float]]:
        if not series:
            today = _week_start(date.today())
            return [(today - timedelta(weeks=i), 0.0) for i in range(16, -1, -1)]
        start = min(series)
        end = max(max(series), _week_start(date.today()))
        weeks = []
        cursor = start
        while cursor <= end:
            weeks.append((cursor, float(series.get(cursor, 0.0))))
            cursor += timedelta(weeks=1)
        return weeks

    return {
        "enquiry_volume": _fill(enquiry_counts),
        "demand_doors": _fill(demand_qty),
        "workload": _fill(workload),
    }


def naive_last(train: np.ndarray, horizon: int) -> np.ndarray:
    last = train[-1] if len(train) else 0.0
    return np.full(horizon, last, dtype=float)


def seasonal_naive(train: np.ndarray, horizon: int, season: int = 4) -> np.ndarray:
    if len(train) < season:
        return naive_last(train, horizon)
    out = []
    for i in range(horizon):
        out.append(train[-season + (i % season)])
    return np.array(out, dtype=float)


def moving_average(train: np.ndarray, horizon: int, window: int = 4) -> np.ndarray:
    if len(train) == 0:
        return np.zeros(horizon)
    window = min(window, len(train))
    value = float(np.mean(train[-window:]))
    return np.full(horizon, value, dtype=float)


def holt_linear(train: np.ndarray, horizon: int, alpha: float = 0.4, beta: float = 0.2) -> np.ndarray:
    if len(train) == 0:
        return np.zeros(horizon)
    if len(train) == 1:
        return naive_last(train, horizon)
    level = float(train[0])
    trend = float(train[1] - train[0])
    for value in train[1:]:
        last_level = level
        level = alpha * float(value) + (1 - alpha) * (level + trend)
        trend = beta * (level - last_level) + (1 - beta) * trend
    return np.array([max(level + (i + 1) * trend, 0.0) for i in range(horizon)], dtype=float)


MODELS: dict[str, Callable[[np.ndarray, int], np.ndarray]] = {
    "naive_last": naive_last,
    "seasonal_naive": seasonal_naive,
    "moving_average": moving_average,
    "holt_linear": holt_linear,
}


def _metrics(actual: np.ndarray, predicted: np.ndarray) -> dict[str, float]:
    err = actual - predicted
    mae = float(np.mean(np.abs(err))) if len(actual) else 0.0
    rmse = float(np.sqrt(np.mean(err**2))) if len(actual) else 0.0
    denom = np.where(np.abs(actual) < 1e-6, 1.0, np.abs(actual))
    mape = float(np.mean(np.abs(err) / denom) * 100) if len(actual) else 0.0
    return {"mae": round(mae, 3), "rmse": round(rmse, 3), "mape": round(mape, 2)}


def backtest_series(
    values: list[float],
    horizon: int = 4,
    min_train: int = 8,
) -> dict:
    series = np.array(values, dtype=float)
    results: dict[str, dict] = {}
    if len(series) < min_train + horizon:
        min_train = max(4, len(series) - horizon)

    for name, fn in MODELS.items():
        actuals: list[float] = []
        preds: list[float] = []
        if len(series) <= min_train:
            forecast = fn(series, horizon)
            results[name] = {
                "metrics": {"mae": None, "rmse": None, "mape": None},
                "forecast": [round(float(x), 2) for x in forecast],
                "note": "Insufficient history for a full walk-forward backtest.",
            }
            continue
        origin = min_train
        while origin + horizon <= len(series):
            train = series[:origin]
            actual = series[origin : origin + horizon]
            predicted = fn(train, horizon)
            actuals.extend(actual.tolist())
            preds.extend(predicted.tolist())
            origin += 1
        metrics = _metrics(np.array(actuals), np.array(preds)) if actuals else {
            "mae": None,
            "rmse": None,
            "mape": None,
        }
        forecast = fn(series, horizon)
        results[name] = {
            "metrics": metrics,
            "forecast": [round(float(max(x, 0.0)), 2) for x in forecast],
        }

    ranked = sorted(
        (
            (name, data["metrics"]["mae"])
            for name, data in results.items()
            if data["metrics"]["mae"] is not None
        ),
        key=lambda item: item[1],
    )
    best = ranked[0][0] if ranked else "holt_linear"
    naive_mae = results.get("naive_last", {}).get("metrics", {}).get("mae")
    best_mae = results.get(best, {}).get("metrics", {}).get("mae")
    beats_naive = (
        best_mae is not None and naive_mae is not None and best_mae <= naive_mae + 1e-9
    )
    return {
        "models": results,
        "best_model": best,
        "beats_naive_baseline": beats_naive,
        "naive_mae": naive_mae,
        "best_mae": best_mae,
    }


def run_forecasts(db: Session, horizon: int = 4) -> dict:
    series_map = weekly_series(db)
    output = {}
    for name, points in series_map.items():
        values = [v for _, v in points]
        result = backtest_series(values, horizon=horizon)
        last_week = points[-1][0] if points else _week_start(date.today())
        future_weeks = [
            (last_week + timedelta(weeks=i + 1)).isoformat() for i in range(horizon)
        ]
        best = result["best_model"]
        payload = {
            "history": [{"week": w.isoformat(), "value": v} for w, v in points[-26:]],
            "future_weeks": future_weeks,
            "backtest": result,
            "selected_forecast": result["models"][best]["forecast"],
        }
        output[name] = payload
        db.add(
            ForecastRun(
                series_name=name,
                model_name=best,
                horizon_weeks=horizon,
                metrics_json=json.dumps(result),
                forecast_json=json.dumps(payload["selected_forecast"]),
            )
        )
    db.commit()
    return output
