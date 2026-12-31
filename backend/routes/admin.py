"""Admin API. Every route needs the admin username and password."""
import io
import json
import secrets
import time
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from PIL import Image, ImageOps
from sqlalchemy.orm import Session

from backend.catalog import ROOT, all_products, view
from backend.config import env_str
from backend.database import get_db
from backend.models import Coupon, Inquiry, Order, Product, Signup
from backend.schemas import CouponIn, CouponPatch, InquiryPatch, OrderPatch, ProductPatch
from backend.services.ratelimit import login_tries

USER, PASSWORD = env_str("ADMIN_USERNAME", "admin"), env_str("ADMIN_PASSWORD")
UPLOADS = ROOT / "static" / "uploads"
security = HTTPBasic(auto_error=False)


def require_admin(request: Request, c: HTTPBasicCredentials | None = Depends(security)):
    if not PASSWORD or PASSWORD == "change-me":
        raise HTTPException(503, "Set ADMIN_PASSWORD in .env first.")
    if not c:
        raise HTTPException(401, "Please sign in")
    wrong = login_tries(request)
    ok = secrets.compare_digest(c.username.encode(), USER.encode()) \
        and secrets.compare_digest(c.password.encode(), PASSWORD.encode())
    if not ok:
        wrong.append(time.monotonic())
        # No WWW-Authenticate header, so the page's own login form is used.
        raise HTTPException(401, "Wrong username or password")


router = APIRouter(dependencies=[Depends(require_admin)])


def _row(o) -> dict:
    return {c.name: getattr(o, c.name) for c in o.__table__.columns}


def _get(db, model, id_):
    row = db.get(model, id_)
    if not row:
        raise HTTPException(404, "Not found")
    return row


def _crud(path: str, model, patch_schema):
    """List / update / delete routes shared by orders, inquiries and coupons."""
    @router.get(f"/{path}", name=f"list_{path}")
    def list_(db: Session = Depends(get_db)):
        return [_row(r) for r in db.query(model).order_by(model.id.desc()).all()]

    if patch_schema:
        @router.patch(f"/{path}/{{id_}}", name=f"patch_{path}")
        def patch(id_: int, body: patch_schema, db: Session = Depends(get_db)):
            row = _get(db, model, id_)
            for k, v in body.model_dump(exclude_unset=True).items():
                setattr(row, k, int(v) if isinstance(v, bool) else v)
            db.commit()
            return _row(row)

    @router.delete(f"/{path}/{{id_}}", status_code=204, name=f"delete_{path}")
    def delete(id_: int, db: Session = Depends(get_db)):
        db.delete(_get(db, model, id_))
        db.commit()


_crud("orders", Order, OrderPatch)
_crud("inquiries", Inquiry, InquiryPatch)
_crud("signups", Signup, None)
_crud("coupons", Coupon, CouponPatch)


@router.get("/stats")
def stats(db: Session = Depends(get_db)):
    pend = lambda m: db.query(m).filter(m.status == "pending").count()      # noqa: E731
    return {"Orders": db.query(Order).count(), "Orders to action": pend(Order),
            "Inquiries to answer": pend(Inquiry), "Sign ups": db.query(Signup).count()}


@router.post("/coupons", status_code=201)
def add_coupon(body: CouponIn, db: Session = Depends(get_db)):
    if body.kind == "percent" and body.value > 100:
        raise HTTPException(400, "A percentage can't be more than 100.")
    if db.query(Coupon).filter(Coupon.code == body.code).first():
        raise HTTPException(409, "That code already exists.")
    c = Coupon(**body.model_dump())
    db.add(c)
    db.commit()
    return _row(c)


# ─── Products: changes are stored as overrides, so restarts keep them ─────
def _admin_view(p: dict) -> dict:
    return {**{k: p[k] for k in ("slug", "name", "label", "price", "was_price", "in_stock", "preorder",
                                 "image", "overridden", "sample", "url")},
            "release_date": p["release_date"].isoformat() if p["release_date"] else None}


def _product(db, slug) -> Product:
    p = db.query(Product).filter(Product.slug == slug).first()
    if not p:
        raise HTTPException(404, "Product not found")
    return p


def _save(db, p: Product, ov: dict) -> dict:
    p.overrides = json.dumps(ov)
    db.commit()
    return _admin_view(view(p))


@router.get("/products")
def products(db: Session = Depends(get_db)):
    return [_admin_view(p) for p in sorted(all_products(db), key=lambda p: p["position"])]


@router.patch("/products/{slug}")
def edit_product(slug: str, body: ProductPatch, db: Session = Depends(get_db)):
    p = _product(db, slug)
    ov = json.loads(p.overrides or "{}")
    for k, v in body.model_dump().items():
        v = int(v) if isinstance(v, bool) else v
        if v == getattr(p, k):
            ov.pop(k, None)                        # same as the spreadsheet
        else:
            ov[k] = v
    return _save(db, p, ov)


@router.post("/products/{slug}/image")
async def upload_image(slug: str, file: UploadFile = File(...), db: Session = Depends(get_db)):
    p = _product(db, slug)
    raw = await file.read(15_000_001)
    if len(raw) > 15_000_000:
        raise HTTPException(400, "That photo is over 15 MB.")
    try:
        img = ImageOps.exif_transpose(Image.open(io.BytesIO(raw)))
        img.thumbnail((1400, 1400))
        img = img.convert("RGBA" if "A" in img.getbands() or "transparency" in img.info else "RGB")
        name = f"{slug}-{uuid.uuid4().hex[:8]}.webp"
        UPLOADS.mkdir(parents=True, exist_ok=True)
        img.save(UPLOADS / name, "WEBP", quality=86)
    except (OSError, ValueError, Image.DecompressionBombError):
        raise HTTPException(400, "That file isn't a photo we can read (use JPG, PNG or WEBP).") from None
    ov = json.loads(p.overrides or "{}")
    ov["images"] = [f"/static/uploads/{name}"]
    return _save(db, p, ov)


@router.delete("/products/{slug}/overrides")
def reset_product(slug: str, db: Session = Depends(get_db)):
    return _save(db, _product(db, slug), {})
