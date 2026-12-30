# Wattle Poke Co store

An online trading-card shop. Customers place an order, choose how to pay, and the owner
confirms the payment before shipping. The website never takes card details.

## Run it on this computer

```
./run.sh bg       start, then open http://127.0.0.1:8014
./run.sh stop     stop
./run.sh status   is it running?
```

The admin panel is at http://127.0.0.1:8014/admin. The username and password are in `.env`.

## Where to change things

| To change | Edit |
|---|---|
| Products | `backend/data/products.csv` (a spreadsheet) |
| Product photos | put files in `static/images/products/`, named as in `photo-list.csv` (extra photos: `_2`, `_3`), then restart. `scripts/check_catalog.py --photos` refreshes that list |
| Price, sale price, stock, release date or photo, straight away | Admin, Products tab |
| Email, WhatsApp, payment, shipping, minimum order, sale, colours | `.env` |
| Wording on the home, shop and about pages, and the FAQ | `content/site.json` |
| Terms and privacy | `content/terms.md`, `content/privacy.md` |
| Blog posts | one file each in `content/blog/` |

Restart after editing the spreadsheet or `.env`. Wording and blog changes show straight away.

## The product spreadsheet

One row per product. Only `name`, `game` and `price` are required.

| Column | What goes in it |
|---|---|
| `name` | Product name. The web address is made from it, so changing it changes the link |
| `slug` | Optional column: a fixed web address, such as `my-booster-box` |
| `game` | `pokemon`, `one-piece`, `magic`, `yu-gi-oh`, `lorcana`, `dragon-ball`, `riftbound`, `gundam` or `anime` |
| `subcategory` | Pokémon only: `booster-boxes`, `elite-trainer-boxes`, `japanese` or `chinese` |
| `price` / `was_price` | AUD. Fill `was_price` to show a sale |
| `stock` | `yes` or `no` |
| `release_date` | `2027-03-19` or `19/03/2027` (day first). A future date makes it a pre-order until that day (Sydney time unless you set `TIMEZONE` in `.env`) |
| `added` | Date added, used by "Newest" and the home page. The shop's "Featured" order is the spreadsheet order |
| `bullets` | Short facts separated by `\|` |
| `description` | Full description |
| `images` | Photo file names separated by `\|` |
| `sample` | `yes` marks a placeholder. Leave blank for real products |

Check it before restarting: `.venv/bin/python scripts/check_catalog.py`. If it has a mistake, the
shop keeps showing the last good list.

While any sample product remains, the site asks search engines to stay away.

## Rules the server enforces

- Prices, shipping, minimum order and discounts are always worked out by the server.
- The storewide sale and coupons don't add together; the larger discount applies.
- Admin changes to a product win over the spreadsheet until you press Reset.

## For developers

FastAPI, Jinja2, SQLAlchemy with SQLite, plain JavaScript. `backend/services/pricing.py` prices every
cart and order; `backend/catalog.py` loads the spreadsheet; pages are routed in `backend/main.py`.

```
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
```

Going live: see [DEPLOY.md](DEPLOY.md).
