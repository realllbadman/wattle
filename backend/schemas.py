"""Shapes of the data the API accepts."""
import datetime as dt
import re
from typing import Annotated, Literal, Optional

from pydantic import AfterValidator, BaseModel, Field, StringConstraints

Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Opt = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
Long = Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000)]


def _email(v: str) -> str:
    if not re.fullmatch(r"[^@\s<>\"',;]+@[^@\s<>\"',;]+\.[^@\s<>\"',;]+", v):
        raise ValueError("Enter a valid email address")
    return v


Email = Annotated[Short, AfterValidator(_email)]


def _iso(v: Optional[str]) -> Optional[str]:
    return dt.date.fromisoformat(v).isoformat() if v else None


IsoDate = Annotated[Optional[str], AfterValidator(_iso)]


class CartItem(BaseModel):
    slug: Short
    quantity: int = Field(ge=1, le=99)


class QuoteIn(BaseModel):
    items: list[CartItem] = Field(max_length=100)
    coupon: Opt = ""
    shipping: Opt = ""


class OrderIn(QuoteIn):
    first_name: Short
    last_name: Short
    email: Email
    phone: Short
    address: Short
    suburb: Short
    state: Opt = ""
    postcode: Short
    country: Opt = "Australia"
    notes: Long = ""
    payment_method: Opt = ""
    terms: bool = False
    expected_total: Optional[float] = None


class InquiryIn(BaseModel):
    name: Short
    email: Email
    phone: Opt = ""
    topic: Opt = ""
    message: Annotated[Long, StringConstraints(min_length=1)]


class SignupIn(BaseModel):
    first_name: Short
    email: Email
    games: list[Short] = Field(default=[], max_length=30)     # game slugs
    agree: Literal[True]


class LookupIn(BaseModel):
    ref: Short
    email: Short


class OrderPatch(BaseModel):
    status: Optional[Literal["pending", "contacted", "paid", "shipped", "completed", "cancelled"]] = None
    admin_notes: Optional[Long] = None


class InquiryPatch(BaseModel):
    status: Optional[Literal["pending", "contacted", "closed"]] = None
    admin_notes: Optional[Long] = None


class ProductPatch(BaseModel):
    price: float = Field(gt=0)
    was_price: Optional[float] = Field(default=None, gt=0)
    in_stock: bool
    release_date: IsoDate = None


class CouponIn(BaseModel):
    code: Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"^[A-Za-z0-9_-]{2,30}$")]
    kind: Literal["percent", "fixed"] = "percent"
    value: float = Field(gt=0)
    min_subtotal: float = Field(default=0, ge=0)
    expires_on: IsoDate = None


class CouponPatch(BaseModel):
    active: bool
