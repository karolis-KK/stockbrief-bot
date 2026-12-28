import pandas as pd
import pytest

from app.services.indicators import calculate_indicators, relative_volume, rsi_14, sma


def test_window_boundaries_and_session_counts():
    dates = pd.bdate_range(end="2025-01-31", periods=300, tz="America/New_York")
    history = pd.DataFrame({
        "Close": range(1, 301), "High": 301, "Low": 1, "Volume": 10
    }, index=dates)
    history.loc["2024-02-02", ["High", "Low"]] = [999, 0]
    history.loc["2024-12-31", ["High", "Volume"]] = [500, 999]
    history.loc["2025-01-31", "Volume"] = 30
    original = history.copy()

    metrics = calculate_indicators(history)
    assert metrics["high_52_week"] == 500
    assert metrics["low_52_week"] == 1
    assert metrics["monthly_high"] == 301
    assert metrics["monthly_low"] == 1
    assert metrics["monthly_change_percent"] == pytest.approx(23 / 277 * 100)
    assert metrics["weekly_change_percent"] == pytest.approx(5 / 295 * 100)
    assert metrics["daily_change_percent"] == pytest.approx(100 / 299)
    assert metrics["average_volume"] == pytest.approx(250 / 23)
    assert metrics["relative_volume"] == 3
    assert metrics["sma_50"] == 275.5
    assert metrics["sma_200"] == 200.5
    pd.testing.assert_frame_equal(history, original)


def test_holiday_and_weekend_references():
    # Friday absent, and one month before March 31 is a Saturday.
    history = pd.DataFrame({
        "Close": [80, 100, 105, 110], "High": 112, "Low": 78, "Volume": 20
    }, index=pd.to_datetime(["2026-02-27", "2026-03-26", "2026-03-30", "2026-03-31"]))
    metrics = calculate_indicators(history)
    assert metrics["weekly_change_percent"] == pytest.approx(10)
    assert metrics["monthly_change_percent"] == pytest.approx(37.5)
    assert metrics["high_52_week"] is None
    assert metrics["low_52_week"] is None


def test_missing_week_zero_reference_and_missing_high():
    history = pd.DataFrame({
        "Close": [0, 100], "High": [1, None], "Low": 0, "Volume": 10
    }, index=pd.to_datetime(["2026-01-05", "2026-01-26"]))
    metrics = calculate_indicators(history)
    for field in ("weekly_change_percent", "monthly_change_percent",
                  "daily_change_percent", "monthly_high", "relative_volume"):
        assert metrics[field] is None


@pytest.mark.parametrize("period", [50, 200])
def test_sma_requires_full_window(period):
    assert sma(pd.Series([10] * (period - 1)), period) is None
    assert sma(pd.Series([10] * period), period) == 10


def test_wilder_seed_and_next_change():
    prices = [100, 101] * 7 + [100]
    assert rsi_14(pd.Series(prices)) == 50
    # Both averages start at 0.5. A gain of 2 gives 8.5/14 and 6.5/14.
    assert rsi_14(pd.Series(prices + [102])) == pytest.approx(100 * 8.5 / 15)


@pytest.mark.parametrize("prices, expected", [
    (range(14), None), (range(15), 100), (range(15, 0, -1), 0), ([10] * 15, None),
])
def test_rsi_boundaries(prices, expected):
    assert rsi_14(pd.Series(prices)) == expected


def test_volume_requires_valid_baseline():
    assert relative_volume(pd.Series([0] * 20 + [20])) is None
    assert relative_volume(pd.Series([1] * 19 + [None, 20])) is None
    assert relative_volume(pd.Series([1] * 20 + [0])) == 0
