"""Rules that must hold: server-side pricing, minimum order, sale, stock, admin."""
import datetime as dt
import io
import json
import os
import tempfile

os.environ.update({
    "DATABASE_URL": f"sqlite:///{tempfile.mkdtemp()}/t.db", "ADMIN_USERNAME": "admin", "ADMIN_PASSWORD": "pw",
    "MIN_ORDER": "50", "SHIP_STANDARD": "12", "SHIP_EXPRESS": "", "SHIP_INTERNATIONAL": "45",
    "PAYMENT_METHODS": "Bank transfer,PayPal", "BANK_BSB": "000-000", "SALE_NAME": "Test sale", "SALE_PERCENT": "10",
    "SALE_THRESHOLD": "300", "SALE_END": "2099-01-01", "SMTP_USER": "", "SMTP_PASSWORD": "",
})
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402

from backend import catalog, config  # noqa: E402
from backend.database import SessionLocal  # noqa: E402
from backend.main import app  # noqa: E402
from backend.services import email, ratelimit  # noqa: E402

AUTH = ("admin", "pw")
HEAD = "name,game,subcategory,price,was_price,stock,release_date,added,bullets,description,images,sample\n"
ROWS = [f"Extra {i},magic,,{10 + i},,yes,,2025-01-01,,,," for i in range(30)] + [
    "Box,pokemon,booster-boxes,100,120,yes,,2026-01-01,a|b,**hi**,,", "Gone,pokemon,,60,,no,,2026-01-01,,,,",
    "Future,pokemon,,80,,yes,2098-05-01,2026-01-01,,,,", "Past,pokemon,,80,,yes,01/05/2020,2026-01-01,,,,"]
BASE = dict(first_name="A<b>", last_name="B", email="a@example.com", phone="1", address="1 St", suburb="X", state="NSW",
            postcode="2000", payment_method="Bank transfer", shipping="standard", terms=True)


@pytest.fixture()
def c(tmp_path, monkeypatch):
    f = tmp_path / "p.csv"
    f.write_text(HEAD + "\n".join(ROWS), encoding="utf-8")
    monkeypatch.setattr(catalog, "load_csv", lambda path=f, real=catalog.load_csv: real(path))
    ratelimit._hits.clear()
    with TestClient(app) as client:
        client.csv = f
        for p in client.get("/api/admin/products", auth=AUTH).json():
            if p["overridden"]:
                client.delete(f"/api/admin/products/{p['slug']}/overrides", auth=AUTH)
        for x in client.get("/api/admin/coupons", auth=AUTH).json():
            client.delete(f"/api/admin/coupons/{x['id']}", auth=AUTH)
        yield client


def order(c, items, **kw):
    return c.post("/api/orders/", json={**BASE, "items": [{"slug": s, "quantity": q} for s, q in items], **kw})


def q(c, *items, **kw):
    return c.post("/api/orders/quote", json={"items": [{"slug": s, "quantity": n} for s, n in items], **kw}).json()


def test_order_priced_by_server_and_saved(c):
    r = c.post("/api/orders/", json={**BASE, "items": [{"slug": "box", "quantity": 1, "unit_price": 1}]})
    assert r.status_code == 201 and r.json()["total"] == 112 and r.json()["payment_details"] == {"BSB": "000-000"}
    o = c.get("/api/admin/orders", auth=AUTH).json()[0]
    assert (o["ref"], o["subtotal"], o["shipping"], o["total"]) == (r.json()["ref"], 100, 12, 112)
    ok = c.post("/api/orders/lookup", json={"ref": o["ref"].lower(), "email": "A@example.com"})
    assert ok.status_code == 200 and "address" not in ok.json()
    assert c.post("/api/orders/lookup", json={"ref": o["ref"], "email": "x@example.com"}).status_code == 404


def test_order_rules(c):
    assert "minimum" in order(c, [("extra-1", 1)]).json()["detail"]
    assert "out of stock" in order(c, [("gone", 1)]).json()["detail"]
    assert "no longer" in order(c, [("box", 1), ("nope", 1)]).json()["detail"]
    assert "terms" in order(c, [("box", 1)], terms=False).json()["detail"]
    assert "postcode" in order(c, [("box", 1)], postcode="20").json()["detail"]
    assert "state" in order(c, [("box", 1)], state="").json()["detail"]
    assert "shipping" in order(c, [("box", 1)], shipping="express").json()["detail"]      # not offered
    assert "country" in order(c, [("box", 1)], shipping="international").json()["detail"]
    assert "pay" in order(c, [("box", 1)], payment_method="Card").json()["detail"]
    assert order(c, [("box", 1)], expected_total=5).status_code == 409
    assert order(c, [("box", 0)]).status_code == 422 and order(c, []).status_code == 400
    assert order(c, [("box", 1)], email="bad").status_code == 422
    assert "state" in order(c, [("box", 1)], state="CA").json()["detail"]
    assert "country" in order(c, [("box", 1)], shipping="international", country="australia").json()["detail"]
    assert order(c, [("box", 1)], postcode="0800", state="NT").status_code == 201
    r = order(c, [("box", 1)], shipping="international", country="Japan", state="", postcode="150-0001")
    assert r.status_code == 201 and r.json()["total"] == 145


def test_sale_and_coupon_do_not_stack(c):
    assert q(c, ("box", 2))["discount"] == 0
    assert q(c, ("box", 3))["discount"] == 30
    assert c.post("/api/admin/coupons", auth=AUTH, json={"code": "five", "kind": "percent", "value": 5}).status_code == 201
    c.post("/api/admin/coupons", auth=AUTH, json={"code": "BIG", "kind": "fixed", "value": 50})
    c.post("/api/admin/coupons", auth=AUTH, json={"code": "OLD", "value": 50, "expires_on": "2020-01-01"})
    assert q(c, ("box", 2), coupon="Five")["discount"] == 10
    assert q(c, ("box", 3), coupon="FIVE")["discount"] == 30
    assert q(c, ("box", 3), coupon="big")["discount"] == 50
    assert "expired" in q(c, ("box", 1), coupon="old")["coupon_message"]


def test_payment_details_match_the_chosen_method(c, monkeypatch):
    monkeypatch.setattr(config, "PAYMENT_METHODS", ["PayID", "Osko"])
    monkeypatch.setenv("PAY_PAYID", "pay@shop")
    monkeypatch.setenv("PAY_OSKO", "")
    assert config.payment_details("PayID") == {"PayID": "pay@shop"}
    assert config.payment_details("Osko") == {"PayID": "pay@shop"} and config.payment_details("Bitcoin") == {}


def test_sale_hides_after_end(monkeypatch):
    monkeypatch.setattr(config, "today", lambda: dt.date(2099, 1, 1))
    assert config.sale()["ends"] == "Ends today"
    monkeypatch.setattr(config, "today", lambda: dt.date(2099, 1, 2))
    assert config.sale() is None


def test_preorder_turns_into_stock_on_release_day(c, monkeypatch):
    assert "Future" in c.get("/pre-orders").text and "Past" not in c.get("/pre-orders").text
    line = q(c, ("future", 1))["lines"][0]
    assert line["preorder"] and line["release_date"] == "2098-05-01"
    monkeypatch.setattr(catalog, "today", lambda: dt.date(2098, 5, 1))
    assert not q(c, ("future", 1))["lines"][0]["preorder"] and "Future" not in c.get("/pre-orders").text


def test_hash_inside_a_setting_is_kept(monkeypatch):
    for raw, want in (("abc#123", "abc#123"), ("abc # note", "abc"), ("# note", ""), ("'a#b'  # note", "a#b"), ("", "")):
        monkeypatch.setenv("X_TEST", raw)
        assert config.env_str("X_TEST") == want


def test_admin_link_and_wrong_password_limit(c):
    assert 'href="/admin"' in c.get("/").text
    for _ in range(ratelimit.LOGIN_LIMIT):
        assert c.get("/api/admin/stats").status_code == 401                          # no password sent: not counted
    assert c.get("/api/admin/stats", auth=AUTH).status_code == 200
    for _ in range(ratelimit.LOGIN_LIMIT):
        assert c.get("/api/admin/stats", auth=("admin", "no")).status_code == 401
    assert c.get("/api/admin/stats", auth=("admin", "no")).status_code == 429
    assert c.get("/api/admin/stats", auth=AUTH).status_code == 429                   # so guesses can't slip through
    ratelimit._hits.clear()


def test_admin_changes_survive_restart(c):
    assert c.get("/api/admin/orders").status_code == 401
    body = {"price": 90, "was_price": None, "in_stock": True, "release_date": None}
    c.patch("/api/admin/products/box", auth=AUTH, json=body)
    buf = io.BytesIO()
    Image.new("RGB", (20, 20)).save(buf, "PNG")
    up = c.post("/api/admin/products/box/image", auth=AUTH, files={"file": ("x.png", buf.getvalue())}).json()
    try:
        with SessionLocal() as db:
            catalog.sync_products(db)                              # what a restart does
        assert q(c, ("box", 1))["subtotal"] == 90
        assert up["image"] in c.get("/product/box").text and "$120.00" not in c.get("/product/box").text
        assert c.post("/api/admin/products/box/image", auth=AUTH, files={"file": ("x.png", b"no")}).status_code == 400
        c.delete("/api/admin/products/box/overrides", auth=AUTH)
        assert q(c, ("box", 1))["subtotal"] == 100
    finally:
        (catalog.ROOT / up["image"].lstrip("/")).unlink()


def test_bad_spreadsheet_keeps_old_catalog(c):
    c.csv.write_text(HEAD + "Box,pokemonn,,abc,,,,,,,,", encoding="utf-8")
    with SessionLocal() as db:
        catalog.sync_products(db)
        assert len(catalog.all_products(db)) == len(ROWS)
    with pytest.raises(catalog.CatalogError, match="Row 2"):
        catalog.load_csv(c.csv)


def test_shop_filters_pages_and_search(c):
    assert c.get("/shop").text.count('class="card"') == 24 and c.get("/shop?page=2").text.count('class="card"') == 10
    assert c.get("/shop?min=100&max=100").text.count('class="card"') == 1
    assert c.get("/api/search?q=pokémon box").json()["count"] == 1
    evil = c.get('/shop?q="><script>x</script>').text
    assert "<script>x" not in evil
    for u in ("/shop/none", "/shop/magic/japanese", "/product/none", "/blog/none"):
        assert c.get(u).status_code == 404


def test_photos_named_after_product(c, tmp_path, monkeypatch):
    monkeypatch.setattr(catalog, "IMG_DIR", tmp_path)
    for f in ("box.png", "box_2.jpg"):
        (tmp_path / f).write_bytes(b"x")
    rows = {r["slug"]: json.loads(r["images"]) for r in catalog.load_csv()}
    assert rows["box"] == ["/static/images/products/box.png", "/static/images/products/box_2.jpg"]
    assert rows["gone"] == []


def test_shop_guide_and_load_more(c):
    first, last = c.get("/shop").text, c.get("/shop?page=2").text
    assert 'id="guide-1"' in first and 'id="guide-1"' not in last
    assert "data-more" in first and "data-more" not in last
    assert 'id="guide-1"' not in c.get("/shop/magic").text
    assert first.index("/product/extra-0") < first.index("/product/extra-1")       # spreadsheet order


def test_both_order_emails(c, monkeypatch):
    sent = []

    async def fake(to, subject, html, reply_to=""):
        sent.append((to, subject, html))
    monkeypatch.setattr(email, "_send", fake)
    monkeypatch.setattr(email, "OWNER_EMAIL", "owner@example.com")
    order(c, [("box", 1), ("future", 1)])
    assert [s[0] for s in sent] == ["a@example.com", "owner@example.com"]
    assert "000-000" in sent[0][2] and "ships on release (1 May 2098)" in sent[0][2] and "$192.00" in sent[0][2]
    assert all("A<b>" not in s[2] for s in sent)


def test_forms(c):
    SIGN = {"first_name": "Sam", "email": "N@example.com", "games": ["magic", "nope"], "agree": True}
    assert c.post("/api/contact", json={"name": "A", "email": "a@example.com", "message": "Hi"}).status_code == 201
    for _ in range(2):
        assert c.post("/api/newsletter", json=SIGN).status_code == 201
    assert [s["email"] for s in c.get("/api/admin/signups", auth=AUTH).json()].count("n@example.com") == 1
    row = c.get("/api/admin/signups", auth=AUTH).json()[0]
    assert (row["first_name"], row["games"]) == ("Sam", "Magic: The Gathering")
    assert c.get("/api/admin/signups").status_code == 401
    assert c.post("/api/newsletter", json={**SIGN, "agree": False}).status_code == 422
    assert c.get("/signup").status_code == 200 and 'href="/signup"' in c.get("/").text
    codes = {c.post("/api/newsletter", json=SIGN).status_code for _ in range(35)}
    assert 429 in codes
    assert json.loads(c.get("/api/admin/stats", auth=AUTH).text)["Sign ups"] == 1


def test_old_signups_table_gets_new_columns(tmp_path, monkeypatch):
    from sqlalchemy import create_engine, text
    from backend import database
    eng = create_engine(f"sqlite:///{tmp_path}/old.db")
    with eng.begin() as con:
        con.execute(text("CREATE TABLE signups (id INTEGER PRIMARY KEY, email TEXT, created_at DATETIME)"))
        con.execute(text("INSERT INTO signups (email) VALUES ('old@example.com')"))
    monkeypatch.setattr(database, "engine", eng)
    database.add_missing_columns()
    database.add_missing_columns()
    with eng.connect() as con:
        assert con.execute(text("SELECT email, first_name, games FROM signups")).all() == [("old@example.com", None, None)]
