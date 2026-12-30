"""Contact form and newsletter signup."""
from fastapi import APIRouter, BackgroundTasks, Depends
from sqlalchemy.orm import Session

from backend.config import GAMES
from backend.database import get_db
from backend.models import Inquiry, Signup
from backend.schemas import InquiryIn, SignupIn
from backend.services import email
from backend.services.ratelimit import limit_forms

router = APIRouter(dependencies=[Depends(limit_forms)])


@router.post("/contact", status_code=201)
def contact(body: InquiryIn, bg: BackgroundTasks, db: Session = Depends(get_db)):
    db.add(Inquiry(**body.model_dump()))
    db.commit()
    bg.add_task(email.inquiry_emails, body.model_dump())
    return {"ok": True}


@router.post("/newsletter", status_code=201)
def newsletter(body: SignupIn, db: Session = Depends(get_db)):
    addr = body.email.lower()
    row = db.query(Signup).filter(Signup.email == addr).first()
    if not row:                                    # signing up again updates the details
        row = Signup(email=addr)
        db.add(row)
    row.first_name = body.first_name
    row.games = ", ".join(g["name"] for g in GAMES if g["slug"] in body.games)
    db.commit()
    return {"ok": True}
