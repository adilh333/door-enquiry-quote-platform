from app.services.forecasting import backtest_series, holt_linear, naive_last
import numpy as np


def test_backtest_compares_against_naive_baseline():
    values = [10, 12, 11, 13, 15, 14, 16, 18, 17, 19, 21, 20, 22, 24, 23, 25]
    result = backtest_series(values, horizon=4, min_train=8)
    assert "naive_last" in result["models"]
    assert "seasonal_naive" in result["models"]
    assert "moving_average" in result["models"]
    assert "holt_linear" in result["models"]
    assert result["best_model"] in result["models"]
    assert result["models"]["naive_last"]["metrics"]["mae"] is not None
    assert len(result["models"][result["best_model"]]["forecast"]) == 4


def test_holt_and_naive_return_horizon_length():
    train = np.array([3.0, 4.0, 5.0, 6.0, 5.0, 7.0])
    assert len(naive_last(train, 4)) == 4
    assert len(holt_linear(train, 4)) == 4


def test_forecast_api_requires_manager(client):
    from tests.conftest import api_token

    manager = api_token(client, "manager@example.com")
    response = client.get("/api/v1/forecasts", headers={"Authorization": f"Bearer {manager}"})
    assert response.status_code == 200
    body = response.json()
    assert "enquiry_volume" in body
    assert "demand_doors" in body
    assert "workload" in body
