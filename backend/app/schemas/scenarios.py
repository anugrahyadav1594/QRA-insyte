"""Allowlisted candle fields for future client responses."""

from pydantic import BaseModel, ConfigDict


class VisibleCandle(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore")

    timestamp: str
    open: str
    high: str
    low: str
    close: str
    volume: str
