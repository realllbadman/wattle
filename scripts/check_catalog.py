"""Checks backend/data/products.csv and explains any mistakes.

    .venv/bin/python scripts/check_catalog.py            check for mistakes
    .venv/bin/python scripts/check_catalog.py --live     also refuse sample products
    .venv/bin/python scripts/check_catalog.py --photos   write photo-list.csv: the file name each photo needs
"""
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from backend.catalog import CatalogError, load_csv  # noqa: E402

try:
    rows = load_csv()
except CatalogError as exc:
    sys.exit(f"Please fix these rows in products.csv:\n{exc}")
samples = sum(r["sample"] for r in rows)
no_photo = [r["name"] for r in rows if r["images"] == "[]" or "/images/sample/" in r["images"]]
print(f"OK: {len(rows)} products, {samples} of them samples, {len(no_photo)} without a photo")
for n in no_photo[:10]:
    print("  no photo:", n)
if len(no_photo) > 10:
    print(f"  ...and {len(no_photo) - 10} more")
if "--photos" in sys.argv:
    with open("photo-list.csv", "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["product", "save photo as", "photo added"])
        w.writerows([r["name"], r["slug"] + ".jpg", "no" if r["name"] in no_photo else "yes"] for r in rows)
    print("Wrote photo-list.csv")
if "--live" in sys.argv and (samples or not rows):
    sys.exit("Not ready to go live: replace the sample products first.")
