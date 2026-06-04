from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional, Union
from pydantic import BaseModel, Field


Sentiment = Literal["positive", "negative", "mixed", "neutral"]
Urgency = Literal["low", "medium", "high"]


class RawReview(BaseModel):
    review_id: str
    product_code: str
    customer_id: int
    rating: int = Field(ge=1, le=5)
    review_text: str
    event_time: Union[datetime, str]


class EnrichedReview(BaseModel):
    review_id: str
    product_code: str
    sentiment: Sentiment
    main_topic: str
    summary: str
    urgency: Urgency
    confidence: Optional[float] = None
    model: Optional[str] = None
    prompt_version: Optional[str] = None
    processed_at: Optional[Union[datetime, str]] = None
    source_object: Optional[str] = None
    raw_text_hash: Optional[str] = None


class ProductSummary(BaseModel):
    product_code: str
    review_count: int
    sentiment_breakdown: dict[str, int]
    top_topics: list[str]
    reviews: list[EnrichedReview]