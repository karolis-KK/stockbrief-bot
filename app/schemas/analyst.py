from typing import Literal

from pydantic import BaseModel, ConfigDict, NonNegativeInt, PositiveFloat


class PriceTargets(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    currency: str | None = None
    current_price: PositiveFloat | None = None
    low: PositiveFloat | None = None
    mean: PositiveFloat | None = None
    median: PositiveFloat | None = None
    high: PositiveFloat | None = None


class Recommendations(BaseModel):
    strong_buy: NonNegativeInt
    buy: NonNegativeInt
    hold: NonNegativeInt
    sell: NonNegativeInt
    strong_sell: NonNegativeInt


class RecommendationHistory(BaseModel):
    current: Recommendations
    previous: Recommendations | None = None


class RatingChanges(BaseModel):
    strong_buy: int
    buy: int
    hold: int
    sell: int
    strong_sell: int


class RecommendationTrend(BaseModel):
    previous_month: Recommendations
    change: RatingChanges
    current_bullish_percent: float | None
    previous_bullish_percent: float | None
    bullish_change_percentage_points: float | None


class AnalystSummary(BaseModel):
    ticker: str
    status: Literal["available", "partial", "no_data", "not_applicable"]
    targets: PriceTargets | None = None
    recommendations: Recommendations | None = None
    recommendation_trend: RecommendationTrend | None = None
    target_mean_difference_percent: float | None = None
    failed_sections: list[Literal["targets", "recommendations"]] = []
