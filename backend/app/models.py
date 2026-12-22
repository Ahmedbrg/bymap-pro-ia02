"""The same schema is used for extraction, API requests and saved revisions."""

from datetime import date
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator

Label = Annotated[str, Field(min_length=1, max_length=160)]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)


class Shop(Model):
    name: Label
    category: Label
    city: Label


class Offer(Model):
    title: str = Field(default="", max_length=200)
    products: list[Label] = Field(default_factory=list, max_length=20)
    price: float | None = Field(default=None, ge=0, le=9999999.999, strict=True)
    discount: str | None = Field(default=None, max_length=160)
    start_date: str | None = None
    end_date: str | None = None
    conditions: str | None = Field(default=None, max_length=800)

    @field_validator("discount", "conditions", "start_date", "end_date", mode="before")
    @classmethod
    def empty_to_null(cls, value):
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("start_date", "end_date")
    @classmethod
    def calendar_date(cls, value):
        if value and date.fromisoformat(value).isoformat() != value:
            raise ValueError("Date attendue au format AAAA-MM-JJ")
        return value

    @field_validator("price")
    @classmethod
    def millimes(cls, value):
        if value is not None and Decimal(str(value)).as_tuple().exponent < -3:
            raise ValueError("Un prix en dinars accepte trois décimales maximum")
        return value


class Posts(Model):
    fr: str = Field(min_length=1, max_length=2500)
    ar: str = Field(min_length=1, max_length=2500)
    derja: str = Field(min_length=1, max_length=2500)


class Draft(Model):
    offer: Offer
    posts: Posts
    missing: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    misleading: bool = False
