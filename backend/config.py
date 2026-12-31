"""All settings, read from .env. Imported by routes and services."""
import datetime as dt
import os
import re
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

load_dotenv()



def env_str(key: str, default: str = "") -> str:
    """Read a setting, dropping quotes and a trailing `# comment`.

    systemd's EnvironmentFile keeps inline comments that python-dotenv strips,
    so the same .env could otherwise behave differently on the server.
    A # with no space before it is part of the value (passwords use it).
    """
    raw = os.getenv(key)
    if raw is None:
        raw = default
    return re.split(r"(?:^|\s)#", raw, maxsplit=1)[0].strip().strip("\"'")


# The shop's own clock: decides when sales end and pre-orders release.
TZ = ZoneInfo(env_str("TIMEZONE") or "Australia/Sydney")
STATES = "NSW VIC QLD WA SA TAS ACT NT".split()


def env_num(key: str, default: float = 0) -> float:
    try:
        return float(env_str(key, str(default)))
    except ValueError:
        return float(default)


def env_list(key: str, default: str = "") -> list[str]:
    return [p.strip() for p in env_str(key, default).split(",") if p.strip()]


def today() -> dt.date:
    """Today's date in the shop's time zone, wherever the server is."""
    return dt.datetime.now(TZ).date()


def _digits(s: str) -> str:
    return "".join(ch for ch in s if ch.isdigit())


BUSINESS = {
    "name": env_str("BUSINESS_NAME", "Wattle Poke Co"),
    "email": env_str("BUSINESS_EMAIL"),
    "since": env_str("BUSINESS_SINCE"),
    "location": env_str("BUSINESS_LOCATION"),
    "hours": env_str("BUSINESS_HOURS"),
    "whatsapp": _digits(env_str("WHATSAPP")),
    "smartsupp_key": env_str("SMARTSUPP_KEY"),
    "url": env_str("SITE_URL").rstrip("/"),
    "dispatch": env_str("DISPATCH_TIME"),
}

THEMES = ("grove", "banksia", "reef")
THEME = env_str("THEME", "grove") if env_str("THEME", "grove") in THEMES else "grove"

MIN_ORDER = env_num("MIN_ORDER", 0)
PAYMENT_METHODS = env_list("PAYMENT_METHODS")
BANK = {k: v for k, v in {
    "Account name": env_str("BANK_ACCOUNT_NAME"),
    "BSB": env_str("BANK_BSB"),
    "Account number": env_str("BANK_ACCOUNT_NUMBER"),
}.items() if v}


def _shipping() -> dict:
    """Shipping options that have a price set in .env; blank = not offered."""
    out = {}
    for key, label, intl in (("standard", "Standard", False), ("express", "Express", False),
                             ("international", "International", True)):
        up = f"SHIP_{key.upper()}"
        if env_str(up):
            out[key] = {"key": key, "label": env_str(f"{up}_LABEL", label), "price": env_num(up),
                        "time": env_str(f"{up}_TIME"), "international": intl}
    if not out:
        out["tbc"] = {"key": "tbc", "label": "Shipping confirmed with you before payment",
                      "price": 0.0, "time": "", "international": False}
    return out


SHIPPING = _shipping()


def payment_details(method: str) -> dict:
    """What a customer needs to pay by their chosen method (may be empty).

    "PayID" reads PAY_PAYID from .env, "Bitcoin" reads PAY_BITCOIN, and so on.
    Osko is a fast payment to a PayID or bank account, so it falls back to those.
    """
    m = (method or "").strip()
    if "bank" in m.lower():
        return BANK
    value = env_str("PAY_" + "_".join(m.upper().split())) if m in PAYMENT_METHODS else ""
    if m == "Osko" and m in PAYMENT_METHODS and not value:
        payid = env_str("PAY_PAYID")
        return {"PayID": payid} if payid else BANK
    return {m: value} if value else {}


def sale() -> dict | None:
    """The storewide sale, or None when it isn't set up or has ended."""
    pct = env_num("SALE_PERCENT", 0)
    try:
        end = dt.date.fromisoformat(env_str("SALE_END"))
    except ValueError:
        return None
    left = (end - today()).days
    if not 0 < pct < 100 or left < 0:
        return None
    return {
        "name": env_str("SALE_NAME", "Sale"),
        "percent": pct,
        "threshold": env_num("SALE_THRESHOLD", 0),
        "link": env_str("SALE_LINK", "/shop"),
        "days_left": left,
        "ends": "Ends today" if left == 0 else f"Ends in {left} day{'s' if left != 1 else ''}",
    }


# ─── Games and sub-categories ─────────────────────────────────────
# A game only appears on the site when it has at least one product.
GAMES = [
    {"slug": "pokemon", "name": "Pokémon", "subs": [
        {"slug": "booster-boxes", "name": "Booster boxes"},
        {"slug": "elite-trainer-boxes", "name": "Elite Trainer Boxes"},
        {"slug": "japanese", "name": "Japanese"},
        {"slug": "chinese", "name": "Chinese"},
    ]},
    {"slug": "one-piece", "name": "One Piece", "subs": []},
    {"slug": "magic", "name": "Magic: The Gathering", "short": "Magic", "subs": []},
    {"slug": "yu-gi-oh", "name": "Yu-Gi-Oh!", "subs": []},
    {"slug": "lorcana", "name": "Disney Lorcana", "short": "Lorcana", "subs": []},
    {"slug": "dragon-ball", "name": "Dragon Ball", "subs": []},
    {"slug": "riftbound", "name": "Riftbound", "subs": []},
    {"slug": "gundam", "name": "Gundam", "subs": []},
    {"slug": "anime", "name": "Anime card games", "short": "Anime", "subs": []},
    {"slug": "accessories", "name": "Accessories", "subs": []},
]
GAME_BY_SLUG = {g["slug"]: g for g in GAMES}
