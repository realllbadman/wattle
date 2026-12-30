"""The single place where an order is priced. Cart, checkout and order creation
all call quote(), so what customers see is what gets saved and emailed."""
from backend.catalog import view
from backend.config import MIN_ORDER, SHIPPING, sale
from backend.models import Product
from backend.services.coupons import check_coupon

MAX_QTY = 99


def quote(db, items: list[dict], coupon: str = "", shipping: str = "") -> dict:
    """items: [{"slug", "quantity"}]. Browser prices are never read."""
    qty: dict[str, int] = {}
    for it in items:
        qty[it["slug"]] = min(MAX_QTY, qty.get(it["slug"], 0) + max(1, int(it["quantity"])))
    found = {p.slug: view(p) for p in db.query(Product).filter(Product.slug.in_(list(qty))).all()}

    lines, problems, missing = [], [], []
    for slug, n in qty.items():
        p = found.get(slug)
        if not p:
            missing.append(slug)
            continue
        if not p["in_stock"]:
            problems.append(f"{p['name']} is out of stock. Remove it to continue.")
        lines.append({
            "slug": slug, "name": p["name"], "url": p["url"], "image": p["image"],
            "quantity": n, "unit_price": p["price"], "line_total": round(p["price"] * n, 2),
            "in_stock": p["in_stock"], "preorder": p["preorder"],
            "release_date": p["release_date"].isoformat() if p["preorder"] else None,
        })
    if missing:
        problems.append("Something in your cart is no longer sold, so we took it out.")
    subtotal = round(sum(x["line_total"] for x in lines), 2)

    # Sale and coupon don't stack: the larger one wins.
    s = sale()
    discount, label, used_code, coupon_msg, coupon_ok = 0.0, None, None, "", False
    if s and subtotal >= s["threshold"]:
        discount = round(subtotal * s["percent"] / 100, 2)
        label = f"{s['name']} ({s['percent']:g}% off)"
    if coupon.strip():
        amount, coupon_msg = check_coupon(db, coupon, subtotal)
        if amount > discount:
            discount, used_code, coupon_ok = amount, coupon.strip().upper(), True
            label = f"Coupon {used_code}"
        elif amount:
            coupon_msg = "The sale already saves you more, so we kept the sale discount."

    ship = SHIPPING.get(shipping)
    ship_cost = ship["price"] if ship and lines else 0.0
    sale_info = None
    if s:
        sale_info = {"name": s["name"], "percent": s["percent"], "threshold": s["threshold"],
                     "to_go": round(max(0, s["threshold"] - subtotal), 2)}
    return {
        "lines": lines, "count": sum(x["quantity"] for x in lines), "missing": missing,
        "problems": problems, "subtotal": subtotal, "discount": discount, "discount_label": label,
        "coupon_code": used_code, "coupon_ok": coupon_ok, "coupon_message": coupon_msg,
        "shipping_key": ship["key"] if ship else None, "shipping": ship_cost,
        "shipping_label": ship["label"] if ship else None,
        "total": round(subtotal - discount + ship_cost, 2),
        "min_order": MIN_ORDER, "min_to_go": round(max(0, MIN_ORDER - subtotal), 2),
        "sale": sale_info, "has_preorder": any(x["preorder"] for x in lines),
    }
