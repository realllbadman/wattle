"""Coupon rules, used by the pricing service."""
from backend.config import today
from backend.models import Coupon


def check_coupon(db, code: str, subtotal: float) -> tuple[float, str]:
    """Return (discount, message). Discount is 0 when the code can't be used."""
    c = db.query(Coupon).filter(Coupon.code == code.strip().upper()).first()
    if not c or not c.active:
        return 0.0, "That code isn't valid."
    if c.expires_on and today().isoformat() > c.expires_on:
        return 0.0, "That code has expired."
    if subtotal < (c.min_subtotal or 0):
        return 0.0, f"That code needs a subtotal of at least ${c.min_subtotal:,.2f}."
    amount = c.value if c.kind == "fixed" else subtotal * c.value / 100
    return round(max(0.0, min(amount, subtotal)), 2), f"{c.code} applied."
