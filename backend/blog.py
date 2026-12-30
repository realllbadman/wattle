"""Blog posts: one Markdown file each in content/blog/.

File name = web address. The file starts with `title:`, `date:` and `summary:`
lines, then a blank line, then the post.
"""
import datetime as dt

import markdown

from backend.catalog import ROOT


def posts() -> list[dict]:
    out = []
    for f in (ROOT / "content" / "blog").glob("*.md"):
        head, _, body = f.read_text(encoding="utf-8").partition("\n\n")
        meta = {k.strip().lower(): v.strip() for k, _, v in (ln.partition(":") for ln in head.splitlines())}
        try:
            date = dt.date.fromisoformat(meta["date"])
        except (KeyError, ValueError):
            print(f"[blog] {f.name} skipped: it needs a line like 'date: 2027-01-15'")
            continue
        out.append({"slug": f.stem, "title": meta.get("title", f.stem), "date": date,
                    "summary": meta.get("summary", ""),
                    "html": markdown.markdown(body, extensions=["tables", "sane_lists"])})
    return sorted(out, key=lambda p: p["date"], reverse=True)
