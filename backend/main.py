"""Wattle Poke Co store: web pages. APIs live in backend/routes."""
import json
import math
from contextlib import asynccontextmanager

import markdown
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException as StarletteHTTPException

from backend import blog, catalog, config
from backend.catalog import ROOT
from backend.database import Base, SessionLocal, add_missing_columns, engine, get_db
from backend.routes import admin, forms, orders

STATIC, CONTENT = ROOT / "static", ROOT / "content"
PER_PAGE = 24

# cache_size=0 works around a template-cache bug seen on newer Python versions.
env = Environment(loader=FileSystemLoader(str(ROOT / "templates")),
                  autoescape=select_autoescape(["html", "xml"]), cache_size=0)
env.filters["money"] = lambda v: f"${v:,.2f}"
env.filters["nicedate"] = lambda d: f"{d.day} {d:%B} {d.year}"
templates = Jinja2Templates(env=env)


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    add_missing_columns()
    with SessionLocal() as db:
        catalog.sync_products(db)
    yield


app = FastAPI(title=config.BUSINESS["name"], lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/static", StaticFiles(directory=STATIC), name="static")
app.include_router(orders.router, prefix="/api/orders")
app.include_router(forms.router, prefix="/api")
app.include_router(admin.router, prefix="/api/admin")


def copy() -> dict:
    """The site's wording, from content/site.json."""
    return json.loads((CONTENT / "site.json").read_text(encoding="utf-8"))


def asset_version() -> str:
    """Changes whenever the CSS or JS changes, so browsers fetch the new files."""
    return str(int(max((STATIC / f).stat().st_mtime for f in ("css/main.css", "js/main.js"))))


def page(request: Request, db: Session, name: str, status: int = 200, products=None, **extra):
    products = catalog.all_products(db) if products is None else products
    pre = catalog.preorders(products)
    sample = any(p["sample"] for p in products)
    text = copy()
    # ?theme= previews a palette, only while the catalog still holds sample products.
    theme = request.query_params.get("theme")
    theme = theme if sample and theme in config.THEMES else config.THEME

    ship = [s for s in config.SHIPPING.values() if s["key"] != "tbc"]
    ticker = [text["tagline"], "All prices in Australian dollars"]
    if pre:
        ticker.append(f"Next pre-order: {pre[0]['name']}")
    if ship:
        ticker.append(f"Shipping from ${min(s['price'] for s in ship):,.2f}")
    if config.BUSINESS["dispatch"]:
        ticker.append(f"In-stock orders ship within {config.BUSINESS['dispatch']}")

    return templates.TemplateResponse(request, name, {
        "biz": config.BUSINESS, "copy": text, "theme": theme, "sale": config.sale(),
        "games": catalog.games_in_use(products), "next_pre": pre[0] if pre else None,
        "shipping": list(config.SHIPPING.values()), "min_order": config.MIN_ORDER,
        "payment_methods": config.PAYMENT_METHODS, "states": config.STATES, "ticker": ticker, "sample": sample,
        "asset_v": asset_version(), "year": config.today().year, "total": len(products), **extra,
    }, status_code=status)


@app.get("/")
def home(request: Request, db: Session = Depends(get_db)):
    products = catalog.all_products(db)
    stocked = [p for p in products if not p["preorder"]]
    return page(request, db, "index.html", products=products, fresh=stocked[:10],
                pre=catalog.preorders(products)[:3],
                top=sorted(products, key=lambda p: -p["price"])[:8], posts=blog.posts()[:3])


SORTS = {
    "featured": ("Featured", lambda p: p["position"]),       # spreadsheet order
    "newest": ("Newest", None),
    "price-asc": ("Price: low to high", lambda p: p["price"]),
    "price-desc": ("Price: high to low", lambda p: -p["price"]),
    "name": ("Name A to Z", lambda p: p["name"].lower()),
}


def _num(raw: str):
    try:
        v = float(raw)
        return v if math.isfinite(v) and v >= 0 else None
    except ValueError:
        return None


@app.get("/shop")
@app.get("/shop/{game}")
@app.get("/shop/{game}/{sub}")
def shop(request: Request, game: str = "", sub: str = "", q: str = "", sort: str = "featured",
         min: str = "", max: str = "", db: Session = Depends(get_db)):
    products = catalog.all_products(db)
    g = config.GAME_BY_SLUG.get(game)
    s = next((x for x in g["subs"] if x["slug"] == sub), None) if g else None
    if (game and not g) or (sub and not s):
        raise HTTPException(404)
    items = [p for p in products if (not g or p["game"] == g) and (not s or p["sub"] == s)]
    if q.strip():
        items = catalog.search(items, q)
    lo, hi = _num(min), _num(max)
    items = [p for p in items if (lo is None or p["price"] >= lo) and (hi is None or p["price"] <= hi)]
    sort = sort if sort in SORTS else "featured"
    if SORTS[sort][1]:
        items.sort(key=SORTS[sort][1])
    count, pages = len(items), -(-len(items) // PER_PAGE) or 1
    raw_page = request.query_params.get("page", "1")
    n = int(raw_page) if raw_page.isascii() and raw_page.isdigit() and len(raw_page) < 6 else 1
    n = sorted((1, n, pages))[1]
    start = (n - 1) * PER_PAGE

    # Short page list: first, last and the neighbours of this page; None is a gap.
    near = [x for x in range(1, pages + 1) if x in (1, pages) or abs(x - n) <= 1]
    page_list = [y for i, x in enumerate(near) for y in ([None, x] if i and x - near[i - 1] > 1 else [x])]

    def link(num: int) -> str:
        return str(request.url.include_query_params(page=num).query)

    title = q.strip() and f"Results for “{q.strip()}”" or (s and f"{g['name']}: {s['name']}") \
        or (g and g["name"]) or copy()["shop"]["title"]
    return page(request, db, "shop.html", products=products, items=items[start:start + PER_PAGE], count=count,
                start=start, page_no=n, pages=pages, page_list=page_list, fan=items[:3], page_link=link, title=title, game=g, sub=s, q=q.strip(),
                sort=sort, sorts=SORTS, lo=min if lo is not None else "", hi=max if hi is not None else "")


@app.get("/product/{slug}")
def product(request: Request, slug: str, db: Session = Depends(get_db)):
    products = catalog.all_products(db)
    p = next((x for x in products if x["slug"] == slug), None)
    if not p:
        raise HTTPException(404)
    same = [x for x in products if x["game"] == p["game"] and x is not p]
    same.sort(key=lambda x: x["sub"] != p["sub"])
    return page(request, db, "product.html", products=products, p=p, related=same[:4])


@app.get("/pre-orders")
def preorders(request: Request, game: str = "", db: Session = Depends(get_db)):
    products = catalog.all_products(db)
    pre = catalog.preorders(products)
    chips = catalog.games_in_use(pre)
    shown = [p for p in pre if not game or p["game"]["slug"] == game]
    groups: dict = {}
    for p in shown:
        groups.setdefault(p["release_date"], []).append(p)
    return page(request, db, "preorders.html", products=products, groups=groups, chips=chips,
                active=game, pre_total=len(pre))


def _simple(path: str, template: str):
    @app.get(path, name=path)
    def view(request: Request, db: Session = Depends(get_db)):
        products = catalog.all_products(db)
        return page(request, db, template, products=products, fresh=products[:8])


for _path, _tpl in (("/cart", "cart.html"), ("/checkout", "checkout.html"), ("/about", "about.html"),
                    ("/contact", "contact.html"), ("/order-lookup", "lookup.html"),
                    ("/signup", "signup.html")):
    _simple(_path, _tpl)


def _text_page(path: str, file: str, title: str):
    @app.get(path, name=path)
    def view(request: Request, db: Session = Depends(get_db)):
        html = markdown.markdown((CONTENT / file).read_text(encoding="utf-8"), extensions=["tables", "sane_lists"])
        return page(request, db, "text.html", title=title, body=Markup(html))


_text_page("/terms", "terms.md", "Terms and conditions")
_text_page("/privacy", "privacy.md", "Privacy policy")


@app.get("/blog")
def blog_list(request: Request, db: Session = Depends(get_db)):
    return page(request, db, "blog.html", posts=blog.posts())


@app.get("/blog/{slug}")
def blog_post(request: Request, slug: str, db: Session = Depends(get_db)):
    posts = blog.posts()
    post = next((p for p in posts if p["slug"] == slug), None)
    if not post:
        raise HTTPException(404)
    return page(request, db, "post.html", post=post, more=[p for p in posts if p is not post][:2])


@app.get("/admin")
def admin_page(request: Request):
    return templates.TemplateResponse(request, "admin.html", {"biz": config.BUSINESS, "asset_v": asset_version()})


@app.get("/api/search")
def search(q: str = "", db: Session = Depends(get_db)):
    hits = catalog.search(catalog.all_products(db), q[:100])
    return {"count": len(hits), "items": [
        {k: p[k] for k in ("name", "url", "image", "price", "label", "preorder")} for p in hits[:6]]}


@app.get("/robots.txt")
def robots(db: Session = Depends(get_db)):
    # Keep a half-finished shop (sample products) out of search engines.
    if any(p["sample"] for p in catalog.all_products(db)):
        return PlainTextResponse("User-agent: *\nDisallow: /\n")
    body = "User-agent: *\nDisallow: /admin\nDisallow: /api/\nDisallow: /cart\nDisallow: /checkout\n"
    if config.BUSINESS["url"]:
        body += f"Sitemap: {config.BUSINESS['url']}/sitemap.xml\n"
    return PlainTextResponse(body)


@app.get("/sitemap.xml")
def sitemap(request: Request, db: Session = Depends(get_db)):
    base = config.BUSINESS["url"] or str(request.base_url).rstrip("/")
    products = catalog.all_products(db)
    paths = ["/", "/shop", "/pre-orders", "/about", "/contact", "/signup", "/blog", "/terms", "/privacy"]
    for g in catalog.games_in_use(products):
        paths += [g["url"], *(s["url"] for s in g["subs"])]
    paths += [p["url"] for p in products] + [f"/blog/{b['slug']}" for b in blog.posts()]
    urls = "".join(f"<url><loc>{Markup.escape(base + p)}</loc></url>" for p in paths)
    return Response('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/'
                    f'sitemap/0.9">{urls}</urlset>', media_type="application/xml")


@app.exception_handler(StarletteHTTPException)
async def not_found(request: Request, exc: StarletteHTTPException):
    if exc.status_code == 404 and not request.url.path.startswith(("/api/", "/static/")):
        with SessionLocal() as db:
            return page(request, db, "404.html", status=404)
    return await http_exception_handler(request, exc)
