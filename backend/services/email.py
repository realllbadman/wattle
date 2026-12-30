"""Order and inquiry emails. A mail failure is logged and never breaks an order."""
import datetime as dt
import os
from email.message import EmailMessage
from html import escape as e

import aiosmtplib

from backend.config import BUSINESS, env_num, env_str, payment_details

SMTP_HOST = env_str("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(env_num("SMTP_PORT", 587))
SMTP_USER = env_str("SMTP_USER")
_pw = os.getenv("SMTP_PASSWORD", "")
# Gmail shows app passwords with spaces; other providers' passwords are left alone.
SMTP_PASSWORD = _pw.replace(" ", "") if "gmail" in SMTP_HOST.lower() else _pw
OWNER_EMAIL = env_str("OWNER_EMAIL") or SMTP_USER
NAME = BUSINESS["name"]


def _wrap(title: str, body: str) -> str:
    contact = f"Email: {e(BUSINESS['email'])}" if BUSINESS["email"] else ""
    return f"""<!doctype html><html><body style="margin:0;background:#f4f1e4;font-family:Arial,sans-serif;color:#17352a">
<div style="max-width:620px;margin:0 auto;background:#fff">
<div style="background:#17352a;padding:24px 28px;color:#fff"><b style="font-size:20px">{e(NAME)}</b>
<div style="color:#f4c526;margin-top:4px">{e(title)}</div></div>
<div style="padding:26px 28px;font-size:15px;line-height:1.6">{body}</div>
<div style="padding:18px 28px;background:#f4f1e4;font-size:12px;color:#4c6358">{e(NAME)}<br>{contact}</div>
</div></body></html>"""


def _table(rows) -> str:
    return '<table style="font-size:14px;margin:14px 0">' + "".join(
        f'<tr><td style="color:#4c6358;padding:4px 16px 4px 0;vertical-align:top">{e(k)}</td>'
        f'<td style="white-space:pre-line">{e(str(v))}</td></tr>' for k, v in rows if v) + "</table>"


def _order_table(o: dict) -> str:
    td = 'style="padding:8px 6px;border-bottom:1px solid #e2dfcb"'
    tr = 'style="padding:8px 6px;border-bottom:1px solid #e2dfcb;text-align:right"'
    rows = ""
    for i in o["items"]:
        note = ""
        if i["preorder"]:
            d = dt.date.fromisoformat(i["release_date"])
            note = f'<br><small style="color:#a4331f">Pre-order: ships on release ({d.day} {d:%B} {d.year})</small>'
        rows += (f'<tr><td {td}>{e(i["name"])}{note}</td><td {tr}>{i["quantity"]}</td>'
                 f'<td {tr}>${i["line_total"]:,.2f}</td></tr>')
    sums = [("Subtotal", o["subtotal"])]
    if o["discount"]:
        sums.append((o["discount_label"], -o["discount"]))
    sums += [(f"Shipping: {o['shipping_label']}", o["shipping"]), ("Total (AUD)", o["total"])]
    for k, v in sums:
        rows += (f'<tr><td colspan="2" style="padding:6px;text-align:right">{e(k)}</td>'
                 f'<td style="padding:6px;text-align:right"><b>{"-" if v < 0 else ""}${abs(v):,.2f}</b></td></tr>')
    return f'<table style="width:100%;border-collapse:collapse;font-size:14px;margin:16px 0">{rows}</table>'


async def _send(to: str, subject: str, html: str, reply_to: str = "") -> bool:
    if not (SMTP_USER and SMTP_PASSWORD and to):
        print(f"[email] skipped '{subject}' (email sending is not set up in .env)")
        return False
    try:
        msg = EmailMessage()
        msg["From"] = f"{NAME} <{SMTP_USER}>"
        msg["To"] = to
        msg["Subject"] = subject
        if reply_to:
            msg["Reply-To"] = reply_to
        msg.set_content("Please open this message in an email app that shows HTML.")
        msg.add_alternative(html, subtype="html")
        ssl = SMTP_PORT == 465
        await aiosmtplib.send(msg, hostname=SMTP_HOST, port=SMTP_PORT, use_tls=ssl, start_tls=not ssl,
                              username=SMTP_USER, password=SMTP_PASSWORD, timeout=20)
        return True
    except Exception as exc:                       # noqa: BLE001
        print(f"[email] FAILED '{subject}': {exc}")
        return False


def customer_order_html(o: dict) -> str:
    details = payment_details(o["payment_method"])
    if details:
        pay = (f"<p><b>How to pay</b><br>Please pay <b>${o['total']:,.2f}</b> and use "
               f"<b>{e(o['ref'])}</b> as the payment reference.</p>{_table(details.items())}")
    else:
        pay = "<p><b>How to pay</b><br>We'll email you the payment details shortly.</p>"
    pre = "<p>Your order includes a pre-order. It ships when that product is released.</p>" if o["has_preorder"] else ""
    return _wrap("We've got your order", f"""<p>Hi {e(o['first_name'])},</p>
<p>Thanks for your order <b>{e(o['ref'])}</b>. No payment has been taken yet. We'll send it once your payment clears.</p>
{pay}{pre}{_order_table(o)}<p>Sending to:<br>{_address(o)}</p>""")


def _address(o: dict) -> str:
    line = ", ".join(filter(None, [o["suburb"], " ".join(filter(None, [o["state"], o["postcode"]]))]))
    return "<br>".join(e(x) for x in (f"{o['first_name']} {o['last_name']}", o["address"], line, o["country"]))


async def order_emails(o: dict) -> None:
    await _send(o["email"], f"Your order {o['ref']} | {NAME}", customer_order_html(o), BUSINESS["email"])
    who = f"{o['first_name']} {o['last_name']}"
    flag = "<p><b>Contains a pre-order: ships on release.</b></p>" if o["has_preorder"] else ""
    body = (f"<p><b>New order {e(o['ref'])}</b></p>{flag}"
            + _table([("Customer", who), ("Email", o["email"]), ("Phone", o["phone"]),
                      ("Payment", o["payment_method"] or "Not chosen"), ("Notes", o["notes"])])
            + f"<p>{_address(o)}</p>" + _order_table(o))
    await _send(OWNER_EMAIL, f"NEW ORDER {o['ref']}: ${o['total']:,.2f}", _wrap("New order", body), o["email"])


async def inquiry_emails(q: dict) -> None:
    await _send(q["email"], f"We got your message | {NAME}", _wrap(
        "Thanks for getting in touch",
        f"<p>Hi {e(q['name'])},</p><p>We've received your message and will reply by email.</p>"
        + _table([("Topic", q["topic"]), ("Message", q["message"])])), BUSINESS["email"])
    await _send(OWNER_EMAIL, "New website inquiry", _wrap("New inquiry", _table(
        [("Name", q["name"]), ("Email", q["email"]), ("Phone", q["phone"]),
         ("Topic", q["topic"]), ("Message", q["message"])])), q["email"])
