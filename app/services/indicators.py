"""Calculations on daily, chronologically ordered prices (local time)"""

import pandas as pd

# Percental price change
def percent_change(current: float, previous: float) -> float | None:
    if previous == 0:
        return None
    return (current - previous) / previous * 100

# Average of the last 50/200 valid closing prices
def sma(closes: pd.Series, sessions: int) -> float | None:
    window = closes.tail(sessions)
    if len(window) < sessions or window.isna().any():
        return None
    return float(window.mean())

# Relative strength index calculation
# Above 70 (often "overbought"): Price rose quickly; a pullback or pause may be closer, though strong uptrends can stay above 70 for a long time
# Below 30 (often "oversold"): Price dropped quickly; a bounce is possible, though downtrends can keep it pinned low
# Around 50: Roughly balanced momentum; in strong uptrends it often holds 40–90, and in downtrends 10–60
def rsi_14(closes: pd.Series) -> float | None:
    """Seed Wilder's averages with 14 changes, which requires 15 closes"""
    if len(closes) < 15:
        return None
    changes = closes.diff().iloc[1:]
    seed = changes.iloc[:14]
    gain = seed.clip(lower=0).mean()
    loss = -seed.clip(upper=0).mean()
    for change in changes.iloc[14:]:
        gain = (13 * gain + max(change, 0)) / 14
        loss = (13 * loss + max(-change, 0)) / 14

    if gain + loss == 0:
        return None  # A completely flat series has no measurable gain/loss ratio
    return 100 * gain / (gain + loss)

def relative_volume(volumes: pd.Series) -> float | None:
    # Exclude the current session from its own comparison baseline
    baseline = sma(volumes.iloc[:-1], 20)
    latest = volumes.iloc[-1] if len(volumes) else None
    if not baseline or pd.isna(latest):
        return None
    return latest / baseline


def change_since(latest: float, reference: pd.Series) -> float | None:
    if reference.empty:
        return None
    return percent_change(latest, reference.iloc[-1])


def calculate_indicators(history: pd.DataFrame) -> dict[str, float | None]:
    """Use the last valid price date as the anchor (even on weekends)"""
    closes = history["Close"]
    latest = closes.iloc[-1]
    end = history.index[-1]
    monday = end - pd.DateOffset(days=end.weekday())
    previous_monday = monday - pd.DateOffset(weeks=1)
    previous_week = closes[(closes.index >= previous_monday) & (closes.index < monday)]

    month_start = end - pd.DateOffset(months=1)
    month = history[history.index > month_start]
    year_start = end - pd.DateOffset(weeks=52)
    year = history[history.index > year_start]
    full_year = history.index[0] <= year_start

    metrics = {
        "daily_change_percent": percent_change(latest, closes.iloc[-2]),
        "weekly_change_percent": change_since(latest, previous_week),
        "monthly_change_percent": change_since(latest, closes[closes.index <= month_start]),
        "monthly_high": month["High"].max(skipna=False),
        "monthly_low": month["Low"].min(skipna=False),
        "average_volume": month["Volume"].mean(skipna=False),
        "sma_50": sma(closes, 50),
        "sma_200": sma(closes, 200),
        "rsi_14": rsi_14(closes),
        "high_52_week": year["High"].max(skipna=False) if full_year else None,
        "low_52_week": year["Low"].min(skipna=False) if full_year else None,
        "relative_volume": relative_volume(history["Volume"]),
    }
    # Keep the rest of the quote usable, as json as no nan value
    return {key: None if pd.isna(value) else float(value) for key, value in metrics.items()}
