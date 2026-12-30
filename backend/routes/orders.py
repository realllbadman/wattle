"""Cart pricing, order placement and order lookup. No online payment is taken."""
import json
import re
import secrets

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.config import MIN_ORDER, PAYMENT_METHODS, SHIPPING, STATES, payment_details
from backend.database import get_db
from backend.models import Order
from backend.schemas import LookupIn, OrderIn, QuoteIn
from backend.services import email
from backend.services.pricing import quote
from backend.services.ratelimit import limit_forms

router = APIRouter()
AU_NAMES = {"au", "aus", "australia"}
_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"      # no 0/O/1/I/L


def _dump(o: Order) -> dict:
    d = {c.name: getattr(o, c.name) for c in Order.__table__.columns}
    d["items"] = json.loads(o.items)
    return d


@router.post("/quote")
def get_quote(body: QuoteIn, db: Session = Depends(get_db)):
    return quote(db, [i.model_dump() for i in body.items], body.coupon, body.shipping)


@router.post("/", status_code=201, dependencies=[Depends(limit_forms)])
def create_order(body: OrderIn, bg: BackgroundTasks, db: Session = Depends(get_db)):
    def stop(msg):
        raise HTTPException(400, msg)

    if not body.items:
        stop("Your cart is empty.")
    if not body.terms:
        stop("Please agree to the terms and conditions.")
    ship = SHIPPING.get(body.shipping)
    if not ship:
        stop("Please choose a shipping option.")
    country = body.country or "Australia"
    in_australia = country.lower().replace(".", "").strip() in AU_NAMES
    if ship["international"]:
        if in_australia:
            stop("Please enter the country we're sending to.")
    elif ship["key"] != "tbc" or in_australia:
        country = "Australia"
        if body.state not in STATES:
            stop("Please choose your state or territory.")
        if not re.fullmatch(r"\d{4}", body.postcode):
            stop("Please check the postcode. It should have 4 digits.")
    if PAYMENT_METHODS and body.payment_method not in PAYMENT_METHODS:
        stop("Please choose how you'd like to pay.")

    q = quote(db, [i.model_dump() for i in body.items], body.coupon, body.shipping)
    if q["problems"]:
        stop(" ".join(q["problems"]))
    if q["min_to_go"] > 0:
        stop(f"The minimum order is ${MIN_ORDER:,.2f} before shipping. "
             f"Add ${q['min_to_go']:,.2f} more to check out.")
    if body.expected_total is not None and abs(body.expected_total - q["total"]) > 0.005:
        raise HTTPException(409, f"Your total has changed to ${q['total']:,.2f}. "
                                 "Please check it and place your order again.")

    o = Order(
        ref="WPC-" + "".join(secrets.choice(_ALPHABET) for _ in range(7)),
        **body.model_dump(include={"first_name", "last_name", "email", "phone", "address", "suburb",
                                   "state", "postcode", "notes", "payment_method"}),
        country=country, items=json.dumps(q["lines"]), has_preorder=int(q["has_preorder"]),
        **{k: q[k] for k in ("subtotal", "discount", "discount_label", "coupon_code",
                             "shipping", "shipping_label", "total")},
    )
    db.add(o)
    db.commit()
    db.refresh(o)
    data = _dump(o)
    bg.add_task(email.order_emails, data)
    return {"ref": o.ref, "total": o.total, "email": o.email, "payment_method": o.payment_method,
            "payment_details": payment_details(o.payment_method), "has_preorder": bool(o.has_preorder)}


@router.post("/lookup", dependencies=[Depends(limit_forms)])
def lookup(body: LookupIn, db: Session = Depends(get_db)):
    o = db.query(Order).filter(Order.ref == body.ref.upper()).first()
    if not o or o.email.lower() != body.email.lower():
        raise HTTPException(404, "We couldn't find an order with that number and email.")
    d = _dump(o)
    keep = ("ref", "status", "items", "subtotal", "discount", "discount_label", "shipping",
            "shipping_label", "total", "payment_method", "created_at")
    return {k: d[k] for k in keep}
