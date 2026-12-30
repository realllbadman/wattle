"""Database tables."""
import datetime as dt

from sqlalchemy import Column, DateTime, Float, Integer, Text

from backend.database import Base


def _now():
    return dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)


class Product(Base):
    """One row per line of backend/data/products.csv.

    `overrides` is JSON owned by the admin panel, e.g. {"price": 99.0}. Its keys
    win over the spreadsheet values and it is never touched by the sync.
    """
    __tablename__ = "products"

    id = Column(Integer, primary_key=True)
    slug = Column(Text, unique=True, nullable=False)
    name = Column(Text, nullable=False)
    game = Column(Text, nullable=False)
    sub = Column(Text)
    price = Column(Float, nullable=False)
    was_price = Column(Float)
    in_stock = Column(Integer, default=1)
    release_date = Column(Text)            # YYYY-MM-DD
    added = Column(Text)                   # YYYY-MM-DD, newest first
    bullets = Column(Text)                 # JSON list
    description = Column(Text)             # Markdown
    images = Column(Text)                  # JSON list of URLs
    sample = Column(Integer, default=0)
    position = Column(Integer, default=0)
    overrides = Column(Text, default="{}")


class Order(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True)
    ref = Column(Text, unique=True, nullable=False)
    first_name = Column(Text, nullable=False)
    last_name = Column(Text, nullable=False)
    email = Column(Text, nullable=False)
    phone = Column(Text, nullable=False)
    address = Column(Text, nullable=False)
    suburb = Column(Text, nullable=False)
    state = Column(Text)
    postcode = Column(Text, nullable=False)
    country = Column(Text, nullable=False)
    notes = Column(Text)                   # from the customer
    admin_notes = Column(Text)
    items = Column(Text, nullable=False)   # JSON lines as priced by the server
    subtotal = Column(Float, nullable=False)
    discount = Column(Float, default=0)
    discount_label = Column(Text)
    coupon_code = Column(Text)
    shipping = Column(Float, default=0)
    shipping_label = Column(Text)
    total = Column(Float, nullable=False)
    payment_method = Column(Text)
    has_preorder = Column(Integer, default=0)
    status = Column(Text, default="pending")
    created_at = Column(DateTime, default=_now)


class Inquiry(Base):
    __tablename__ = "inquiries"

    id = Column(Integer, primary_key=True)
    name = Column(Text, nullable=False)
    email = Column(Text, nullable=False)
    phone = Column(Text)
    topic = Column(Text)
    message = Column(Text, nullable=False)
    admin_notes = Column(Text)
    status = Column(Text, default="pending")
    created_at = Column(DateTime, default=_now)


class Signup(Base):
    __tablename__ = "signups"

    id = Column(Integer, primary_key=True)
    first_name = Column(Text)
    games = Column(Text)                   # names, comma separated
    email = Column(Text, unique=True, nullable=False)
    created_at = Column(DateTime, default=_now)


class Coupon(Base):
    __tablename__ = "coupons"

    id = Column(Integer, primary_key=True)
    code = Column(Text, unique=True, nullable=False)   # UPPERCASE
    kind = Column(Text, default="percent")             # percent | fixed
    value = Column(Float, nullable=False)
    active = Column(Integer, default=1)
    min_subtotal = Column(Float, default=0)
    expires_on = Column(Text)                          # YYYY-MM-DD, last valid day
    created_at = Column(DateTime, default=_now)
