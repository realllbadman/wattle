"""Catalog: loads backend/data/products.csv into the database and turns rows
into the dicts that templates and the API use."""
import csv
import datetime as dt
import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

import markdown

from backend.config import GAME_BY_SLUG, GAMES, TZ, today
from backend.models import Product


@lru_cache(maxsize=4096)
def to_html(text: str) -> str:
    """Markdown to HTML, kept in memory: every page load reads the whole catalog."""
    return markdown.markdown(text, extensions=["tables", "sane_lists"])

ROOT = Path(__file__).resolve().parent.parent
CSV_PATH = ROOT / "backend" / "data" / "products.csv"
IMG_DIR = ROOT / "static" / "images" / "products"
NO_PHOTO = "/static/images/no-photo.svg"


class CatalogError(ValueError):
    """The spreadsheet has mistakes; `args[0]` lists them, one per line."""


def slugify(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _money(raw: str):
    raw = (raw or "").replace("$", "").replace(",", "").strip()
    return round(float(raw), 2) if raw else None


def _date(raw: str):
    raw = (raw or "").strip()
    if not raw:
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):          # also the way Excel (Australia) saves dates
        try:
            return dt.datetime.strptime(raw, fmt).date().isoformat()
        except ValueError:
            pass
    raise ValueError(f"date '{raw}' should look like 2027-03-19 or 03/19/2027")


def dropped_photos(slug: str) -> list[str]:
    """Photos named after the product: slug.jpg, then slug_2.jpg, slug_3.jpg..."""
    out = []
    for stem in [slug] + [f"{slug}_{i}" for i in range(2, 9)]:
        hit = next((f"{stem}{e}" for e in (".webp", ".jpg", ".jpeg", ".png") if (IMG_DIR / f"{stem}{e}").exists()), None)
        if hit:
            out.append(f"/static/images/products/{hit}")
    return out


def load_csv(path: Path = CSV_PATH) -> list[dict]:
    rows, errors, seen = [], [], set()
    with path.open(encoding="utf-8-sig", newline="") as fh:
        for n, r in enumerate(csv.DictReader(fh), start=2):
            r = {(k or "").strip().lower(): (v or "").strip()
                 for k, v in r.items() if isinstance(v, str)}
            if not any(r.values()):
                continue
            try:
                name = r.get("name", "")
                if not name:
                    raise ValueError("name is missing")
                game = r.get("game", "")
                if game not in GAME_BY_SLUG:
                    raise ValueError(f"game '{game}' should be one of {', '.join(GAME_BY_SLUG)}")
                sub = r.get("subcategory") or None
                if sub and sub not in {s["slug"] for s in GAME_BY_SLUG[game]["subs"]}:
                    raise ValueError(f"subcategory '{sub}' doesn't exist for {game}")
                try:
                    price, was = _money(r.get("price")), _money(r.get("was_price"))
                except ValueError:
                    raise ValueError("price / was_price must be a number") from None
                if not price or price <= 0:
                    raise ValueError("price is missing")
                slug = r.get("slug") or slugify(name)
                if slug in seen:
                    raise ValueError(f"'{slug}' appears twice")
                seen.add(slug)
                images = []
                for f in filter(None, (x.strip() for x in r.get("images", "").split("|"))):
                    if f.startswith("/static/"):
                        images.append(f)
                    elif (IMG_DIR / f).exists():
                        images.append(f"/static/images/products/{f}")
                    else:
                        raise ValueError(f"photo '{f}' is not in static/images/products/")
                if all(i.startswith("/static/images/sample/") for i in images):
                    images = dropped_photos(slug) or images
                rows.append({
                    "slug": slug, "name": name, "game": game, "sub": sub,
                    "price": price, "was_price": was,
                    "in_stock": 0 if r.get("stock", "").lower() in ("0", "no", "out", "false") else 1,
                    "release_date": _date(r.get("release_date")), "added": _date(r.get("added")),
                    "bullets": json.dumps([b.strip() for b in r.get("bullets", "").split("|") if b.strip()]),
                    "description": r.get("description", ""), "images": json.dumps(images),
                    "sample": 1 if r.get("sample", "").lower() in ("1", "yes", "true") else 0,
                    "position": n,
                })
            except ValueError as exc:
                errors.append(f"Row {n}: {exc}")
    if errors:
        raise CatalogError("\n".join(errors))
    return rows


def sync_products(db) -> None:
    """Make the products table match the spreadsheet, keeping admin overrides.

    If the spreadsheet has a mistake, nothing changes and the store keeps
    running on the last good catalog.
    """
    try:
        rows = load_csv()
    except (CatalogError, OSError, UnicodeDecodeError) as exc:
        print(f"[catalog] products.csv NOT loaded, keeping the previous catalog:\n{exc}")
        return
    existing = {p.slug: p for p in db.query(Product).all()}
    for slug in set(existing) - {r["slug"] for r in rows}:
        db.delete(existing[slug])
    for r in rows:
        if r["slug"] in existing:
            for k, v in r.items():
                setattr(existing[r["slug"]], k, v)
        else:
            db.add(Product(**r))
    db.commit()


def view(p: Product) -> dict:
    """Product row + admin overrides -> dict for templates, search and pricing."""
    ov = json.loads(p.overrides or "{}")
    get = lambda k: ov[k] if k in ov else getattr(p, k)          # noqa: E731
    price, was, rel = get("price"), get("was_price"), get("release_date")
    game = GAME_BY_SLUG[p.game]
    sub = next((s for s in game["subs"] if s["slug"] == p.sub), None)
    rel_date = dt.date.fromisoformat(rel) if rel else None
    preorder = bool(rel_date and today() < rel_date)
    images = ov["images"] if ov.get("images") else json.loads(p.images or "[]")
    return {
        "id": p.id, "slug": p.slug, "name": p.name, "url": f"/product/{p.slug}",
        "game": game, "sub": sub, "label": game.get("short", game["name"]),
        "price": price, "was_price": was if was and was > price else None,
        "in_stock": bool(get("in_stock")), "preorder": preorder, "release_date": rel_date,
        "release_iso": dt.datetime.combine(rel_date, dt.time(), TZ).isoformat() if rel_date else None,
        "added": p.added or "", "position": p.position,
        "bullets": json.loads(p.bullets or "[]"),
        "description_html": to_html(p.description or ""),
        "images": images or [NO_PHOTO], "image": (images or [NO_PHOTO])[0],
        "sample": bool(p.sample), "overridden": sorted(ov),
    }


def all_products(db) -> list[dict]:
    """Every product, newest first (spreadsheet order breaks ties)."""
    items = [view(p) for p in db.query(Product).order_by(Product.position).all()]
    items.sort(key=lambda p: p["added"], reverse=True)
    return items


def games_in_use(products: list[dict]) -> list[dict]:
    out = []
    for g in GAMES:
        mine = [p for p in products if p["game"]["slug"] == g["slug"]]
        if not mine:
            continue
        subs = []
        for s in g["subs"]:
            n = sum(1 for p in mine if p["sub"] and p["sub"]["slug"] == s["slug"])
            if n:
                subs.append({**s, "count": n, "url": f"/shop/{g['slug']}/{s['slug']}"})
        out.append({**g, "short": g.get("short", g["name"]), "count": len(mine), "subs": subs,
                    "image": next((p["image"] for p in mine if p["image"] != NO_PHOTO), NO_PHOTO),
                    "url": f"/shop/{g['slug']}"})
    return out


def preorders(products: list[dict]) -> list[dict]:
    return sorted((p for p in products if p["preorder"]), key=lambda p: p["release_date"])


SEARCH_STRIP = str.maketrans("", "", "'’!:")


def search(products: list[dict], q: str) -> list[dict]:
    """Every word must appear in the name, game or sub-category (accents ignored)."""
    norm = lambda s: unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower().translate(SEARCH_STRIP)  # noqa: E731
    words = norm(q.replace("’", "'")).split()
    if not words:
        return []
    return [p for p in products
            if all(w in norm(f"{p['name']} {p['game']['name']} {(p['sub'] or {}).get('name', '')}")
                   for w in words)]
