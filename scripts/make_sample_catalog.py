"""Writes the SAMPLE catalog and its drawings, so the pages have something to show.

Run once by the developer. Replace backend/data/products.csv with real products;
this script refuses to overwrite a spreadsheet that holds any real product.
"""
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CSV, ART = ROOT / "backend/data/products.csv", ROOT / "static/images/sample"
FIELDS = ["name", "game", "subcategory", "price", "was_price", "stock", "release_date", "added",
          "bullets", "description", "images", "sample"]

# name, game, subcategory, price, was, stock, release, drawing, colour
ROWS = [
    ("Sample Pokémon Booster Box A", "pokemon", "booster-boxes", 210, "", "yes", "", "box", 150),
    ("Sample Pokémon Elite Trainer Box A", "pokemon", "elite-trainer-boxes", 95, 110, "yes", "", "etb", 285),
    ("Sample One Piece Booster Box", "one-piece", "", 180, "", "yes", "", "box", 5),
    ("Sample Pokémon Pre-order Trainer Box", "pokemon", "elite-trainer-boxes", 99, "", "yes", "2027-02-12", "etb", 200),
    ("Sample Japanese Pokémon Booster Box", "pokemon", "japanese", 120, "", "yes", "", "box", 335),
    ("Sample Magic Play Booster Box", "magic", "", 230, 255, "yes", "", "box", 30),
    ("Sample Yu-Gi-Oh! Booster Box", "yu-gi-oh", "", 125, "", "yes", "", "box", 260),
    ("Sample Lorcana Booster Box", "lorcana", "", 190, "", "yes", "", "box", 225),
    ("Sample One Piece Pre-order Booster Box", "one-piece", "", 185, "", "yes", "2027-03-19", "box", 350),
    ("Sample Pokémon Booster Bundle", "pokemon", "", 45, "", "yes", "", "pack", 95),
    ("Sample Dragon Ball Booster Box", "dragon-ball", "", 140, "", "yes", "", "box", 20),
    ("Sample Pokémon Collector Tin", "pokemon", "", 39.95, "", "no", "", "tin", 185),
    ("Sample Pokémon Sealed Case of 6 Boxes", "pokemon", "booster-boxes", 1190, "", "yes", "", "case", 40),
    ("Sample Magic Collector Booster Box", "magic", "", 420, "", "yes", "", "box", 310),
    ("Sample Yu-Gi-Oh! Pre-order Collection Tin", "yu-gi-oh", "", 49.95, "", "yes", "2027-04-30", "tin", 45),
    ("Sample Lorcana Gift Set", "lorcana", "", 59.95, 69.95, "yes", "", "etb", 170),
]


def puff(x, y, r, o=1):
    """A wattle blossom: a ring of dots round a centre."""
    import math
    dots = "".join(f'<circle cx="{x + r * .72 * math.cos(a):.1f}" cy="{y + r * .72 * math.sin(a):.1f}" r="{r * .3:.1f}"/>'
                   for a in (i * math.pi / 5 for i in range(10)))
    return f'<g fill="#f4c526" opacity="{o}"><circle cx="{x}" cy="{y}" r="{r * .66:.1f}"/>{dots}</g>'


def draw(kind: str, h: int) -> str:
    c, d, lt = f"hsl({h} 48% 42%)", f"hsl({h} 52% 28%)", f"hsl({h} 55% 62%)"
    label = '<text x="{x}" y="{y}" text-anchor="middle" font-family="Arial,sans-serif" font-weight="700" ' \
            'font-size="{s}" letter-spacing="3" fill="#fff">SAMPLE</text>'
    if kind in ("box", "etb", "case"):
        x, y, w, t = {"box": (105, 170, 230, 170), "etb": (125, 115, 190, 235), "case": (80, 150, 270, 200)}[kind]
        if kind == "case":
            c, d, lt = "#c69a63", "#94703f", "#ddb989"
        k = 60
        art = (f'<path d="M{x} {y}l{k} -{k*.6}h{w}l-{k} {k*.6}z" fill="{lt}"/>'
               f'<path d="M{x+w} {y}l{k} -{k*.6}v{t}l-{k} {k*.6}z" fill="{d}"/>'
               f'<rect x="{x}" y="{y}" width="{w}" height="{t}" fill="{c}"/>')
        cx = x + w / 2
        if kind == "case":
            art += f'<rect x="{cx-16}" y="{y}" width="32" height="{t}" fill="#ead2ac"/>'
            art += f'<path d="M{cx-16} {y}l{k} -{k*.6}h32l-{k} {k*.6}z" fill="#f3e2c6"/>'
            art += label.format(x=cx, y=y + t - 26, s=22).replace("#fff", "#5d4524")
        else:
            art += f'<path d="M{x} {y+t*.72}q{w/2} -46 {w} 0v{t*.28}h-{w}z" fill="{d}"/>'
            art += puff(cx, y + t * .36, 34) + puff(cx - 52, y + t * .46, 17, .85) + puff(cx + 50, y + t * .27, 14, .85)
            art += label.format(x=cx, y=y + t - 17, s=20)
    elif kind == "pack":
        art = ""
        for dx, rot in ((-48, -9), (48, 9), (0, 0)):
            art += (f'<g transform="translate({dx} 0) rotate({rot} 220 230)"><rect x="150" y="95" width="140" height="250" rx="5" fill="{c}"/>'
                    f'<rect x="150" y="95" width="140" height="20" fill="{lt}"/><rect x="150" y="325" width="140" height="20" fill="{lt}"/>'
                    f'<path d="M150 270q70 -34 140 0v55h-140z" fill="{d}"/>' + puff(220, 185, 34)
                    + label.format(x=220, y=305, s=17) + "</g>")
    else:
        art = (f'<rect x="125" y="110" width="190" height="240" rx="24" fill="{d}"/><rect x="125" y="100" width="190" height="236" rx="24" fill="{c}"/>'
               f'<rect x="139" y="114" width="162" height="208" rx="15" fill="none" stroke="{lt}" stroke-width="4"/>'
               + puff(220, 190, 38) + puff(176, 226, 15, .85) + label.format(x=220, y=294, s=20))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 440 440"><ellipse cx="225" cy="362" rx="150" ry="13" fill="#000" opacity=".1"/>{art}</svg>')


def main():
    if CSV.exists():
        with CSV.open(encoding="utf-8-sig", newline="") as fh:
            if any((r.get("sample") or "").lower() != "yes" or not (r.get("name") or "").startswith("Sample ")
                   for r in csv.DictReader(fh)):
                sys.exit("products.csv holds your own product list. Not overwriting it.")
    ART.mkdir(parents=True, exist_ok=True)
    with CSV.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, FIELDS)
        w.writeheader()
        for i, (name, game, sub, price, was, stock, rel, kind, hue) in enumerate(ROWS):
            (ART / f"{kind}-{hue}.svg").write_text(draw(kind, hue), encoding="utf-8")
            w.writerow({
                "name": name, "game": game, "subcategory": sub, "price": price, "was_price": was, "stock": stock,
                "release_date": rel, "added": f"2026-12-{28 - i:02d}", "sample": "yes",
                "bullets": "Placeholder product|Contents go here|Language goes here",
                "description": "## What's inside\n\nThis is a placeholder. The real contents will be listed here:\n\n"
                               "- Number of packs\n- Cards per pack\n- Any extras\n\n## Good to know\n\n"
                               "Release date, language and other facts about the product.",
                "images": f"/static/images/sample/{kind}-{hue}.svg",
            })
    (ROOT / "static/images/no-photo.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 440 440">' + puff(220, 190, 60, .55)
        + '<text x="220" y="310" text-anchor="middle" font-family="Arial,sans-serif" font-size="22" fill="#4c6358">Photo coming soon</text></svg>',
        encoding="utf-8")
    (ROOT / "static/favicon.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="16" fill="#17352a"/>'
        + puff(32, 32, 21) + "</svg>", encoding="utf-8")
    print(f"Wrote {len(ROWS)} sample products")


if __name__ == "__main__":
    main()
