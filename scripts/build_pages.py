"""Builds a static, crawlable page for every politician from the Live tab of the sheet.
Writes p/<slug>/index.html, politicians/index.html and sitemap.xml. Run daily by GitHub Actions."""
import csv, html, io, os, re, unicodedata, urllib.request
from collections import OrderedDict
from datetime import date

SHEET = "https://docs.google.com/spreadsheets/d/1c6FUFDYOV6vQJ1mKlvjKr6GXT9YCwy2YHWkzIFEukRA/gviz/tq?tqx=out:csv"
PHOTOS = SHEET + "&sheet=Photos"
SITE = "https://thepoolitics.com"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EYES = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 66 46"><circle cx="16" cy="30" r="13" fill="#e6a861"/>'
        '<circle cx="50" cy="30" r="13" fill="#e6a861"/><circle cx="20" cy="30" r="7" fill="#124e4e"/><circle cx="54" cy="30" r="7" fill="#124e4e"/>'
        '<path d="M6 13 L26 13" fill="none" stroke="#e6a861" stroke-width="5.5" stroke-linecap="round"/>'
        '<path d="M40 9 Q50 0 61 6" fill="none" stroke="#e6a861" stroke-width="5.5" stroke-linecap="round"/></svg>')
CSS = """body{margin:0;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;background:#124e4e;color:#f3f1ea;line-height:1.55}
a{color:#e6a861}.wrap{max-width:960px;margin:0 auto;padding:0 20px}
.bar{border-bottom:1px solid #2a6464;padding:12px 0}.logo{text-decoration:none;display:inline-flex;align-items:baseline;font-weight:900;font-size:2rem;letter-spacing:-.03em;line-height:1}
.logo .p{color:#e6a861}.logo .l{color:#f3f1ea}.logo .eyes{display:inline-block;width:2.5rem;height:1.75rem;margin:0 2px 0 1px;transform:translateY(.12rem)}
h1{font-size:2.2rem;margin:28px 0 4px}.meta{color:#b9d0cc;margin:0 0 20px}.cta{display:inline-block;background:#e6a861;color:#0b3535;font-weight:700;padding:10px 16px;border-radius:10px;text-decoration:none}
.pair{background:#0b3b3b;border:1px solid #2a6464;border-radius:14px;padding:18px;margin:18px 0}.tag{font-weight:700;color:#7fd1c0;font-size:.9rem;text-transform:uppercase;letter-spacing:.04em}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-top:10px}@media(max-width:640px){.grid{grid-template-columns:1fr}}
.clip{border-left:4px solid #e6a861;padding-left:12px}.clip.now{border-color:#7fd1c0}.when{font-size:.85rem;color:#b9d0cc}
ul.people{columns:2;padding-left:18px}footer{color:#b9d0cc;font-size:.9rem;padding:30px 0}"""

def slug(s):
    s = unicodedata.normalize("NFKD", str(s).lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")

def pdate(s):
    s = (s or "").strip()
    m = re.match(r"(\d{4})-(\d{1,2})-(\d{1,2})", s)
    if m: return date(int(m[1]), int(m[2]), int(m[3]))
    m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", s)
    if m: return date(int(m[3]), int(m[1]), int(m[2]))
    # Partial dates ("YYYY-MM" or "YYYY") when the exact day isn't confirmed.
    m = re.fullmatch(r"(\d{4})-(\d{1,2})", s)
    if m: return date(int(m[1]), int(m[2]), 1)
    m = re.fullmatch(r"(\d{4})", s)
    if m: return date(int(m[1]), 1, 1)
    return None

def fmt(d, raw):
    if not d: return html.escape(raw)
    raw = (raw or "").strip()
    if re.fullmatch(r"\d{4}", raw): return d.strftime("%Y")
    if re.fullmatch(r"\d{4}-\d{1,2}", raw): return d.strftime("%b %Y")
    return d.strftime("%b %-d, %Y")
e = lambda s: html.escape(s or "", quote=True)

def page(title, desc, path, body):
    url = SITE + path
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title><meta name="description" content="{e(desc)}"><link rel="canonical" href="{url}">
<meta property="og:type" content="website"><meta property="og:site_name" content="Poolitics"><meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(desc)}"><meta property="og:url" content="{url}"><meta property="og:image" content="{SITE}/og-image.png">
<meta name="twitter:card" content="summary_large_image"><meta name="theme-color" content="#124e4e"><style>{CSS}</style></head><body>
<div class="bar"><div class="wrap"><a class="logo" href="/"><span class="p">P</span><span class="eyes">{EYES}</span><span class="l">litics</span></a></div></div>
<main class="wrap">{body}</main><footer class="wrap">Poolitics is an independent, curated archive. Every entry links to its original source, and the same rules apply to every party.
<a href="/politicians/">All politicians</a></footer></body></html>"""

def main():
    raw = urllib.request.urlopen(SHEET, timeout=60).read().decode("utf-8")
    rows = [r for r in csv.DictReader(io.StringIO(raw)) if (r.get("politician") or "").strip()]
    if raw.lstrip().startswith("<") or len(rows) < 2:
        raise SystemExit("Sheet returned no usable rows; keeping the existing pages and snapshot.")
    # Merge the Photos tab (one row per politician) into every Live row.
    photos = {}
    try:
        praw = urllib.request.urlopen(PHOTOS, timeout=60).read().decode("utf-8")
        for pr in csv.DictReader(io.StringIO(praw)):
            n = (pr.get("politician") or "").strip()
            if n and (pr.get("photo_url") or "").startswith("https://"):
                credit = ", ".join(x for x in [(pr.get("credit") or "").strip(), (pr.get("license") or "").strip()] if x)
                photos[n] = (pr["photo_url"].strip(), credit)
    except Exception as ex:
        print("Photos tab not read:", ex)
    fields = list(rows[0].keys())
    if "photo_credit" not in fields: fields.append("photo_credit")
    for r in rows:
        ph = photos.get(r["politician"].strip())
        if ph: r["photo_url"], r["photo_credit"] = ph
        else: r.setdefault("photo_credit", "")
    buf = io.StringIO(); w = csv.DictWriter(buf, fieldnames=fields, extrasaction="ignore"); w.writeheader(); w.writerows(rows)
    open(os.path.join(ROOT, "data.csv"), "w").write(buf.getvalue())
    people = OrderedDict()
    for r in rows:
        people.setdefault(r["politician"].strip(), []).append(r)
    urls = [SITE + "/", SITE + "/politicians/"]
    index_items = []
    for name in sorted(people, key=lambda n: n.split()[-1]):
        rs = people[name]; s = slug(name)
        party, role = rs[0].get("party", ""), rs[0].get("role", "")
        pairs = OrderedDict()
        for r in rs:
            pairs.setdefault((r.get("tag", ""), r.get("pair_id", "")), []).append(r)
        blocks = []
        for (tag, _), clips in pairs.items():
            clips.sort(key=lambda r: pdate(r.get("date")) or date.min)
            if len(clips) < 2: continue
            cells = []
            for label, cls, r in (("Then", "clip", clips[0]), ("Now", "clip now", clips[-1])):
                src = f' <a href="{e(r.get("link"))}" rel="nofollow noopener" target="_blank">Source: {e(r.get("source") or "link")}</a>' if r.get("link") else ""
                cells.append(f'<div class="{cls}"><div class="when">{label} · {fmt(pdate(r.get("date")), r.get("date", ""))}</div><p>{e(r.get("summary"))}</p>{src}</div>')
            blocks.append(f'<section class="pair"><div class="tag">{e(tag)}</div><div class="grid">{"".join(cells)}</div></section>')
        if not blocks: continue
        n = len(blocks)
        title = f"{name} U-turns and flip-flops, with sources | Poolitics"
        desc = f"{n} documented U-turn{'s' if n != 1 else ''} by {name} ({party}, {role}): what they said then and now, side by side, with sources."
        photo, credit = rs[0].get("photo_url", ""), rs[0].get("photo_credit", "")
        img = (f'<img src="{e(photo)}" alt="Official portrait of {e(name)}" width="112" height="112" style="width:112px;height:112px;border-radius:50%;object-fit:cover;object-position:center 20%;float:left;margin:28px 18px 8px 0">' if photo else "")
        cred = f'<p class="when" style="clear:both">Photo: {e(credit)}</p>' if photo and credit else '<div style="clear:both"></div>'
        body = (img + f'<h1>{e(name)}</h1><p class="meta">{e(party)} · {e(role)} · {n} U-turn{"s" if n != 1 else ""} on record</p>' + cred +
                f'<a class="cta" href="/#/p/{s}">Open the interactive profile</a>' + "".join(blocks))
        os.makedirs(os.path.join(ROOT, "p", s), exist_ok=True)
        open(os.path.join(ROOT, "p", s, "index.html"), "w").write(page(title, desc, f"/p/{s}/", body))
        urls.append(f"{SITE}/p/{s}/")
        index_items.append(f'<li><a href="/p/{s}/">{e(name)}</a> <span class="when">({e(party)}, {n})</span></li>')
    body = f'<h1>All politicians</h1><p class="meta">{len(index_items)} politicians on record, in alphabetical order by last name.</p><ul class="people">{"".join(index_items)}</ul>'
    os.makedirs(os.path.join(ROOT, "politicians"), exist_ok=True)
    open(os.path.join(ROOT, "politicians", "index.html"), "w").write(page("All politicians | Poolitics", "Every politician on Poolitics, with their documented U-turns and sources.", "/politicians/", body))
    today = date.today().isoformat()
    sm = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "".join(f"  <url><loc>{u}</loc><lastmod>{today}</lastmod></url>\n" for u in urls) + "</urlset>\n"
    open(os.path.join(ROOT, "sitemap.xml"), "w").write(sm)
    open(os.path.join(ROOT, "sitemap.txt"), "w").write("\n".join(urls) + "\n")
    print(f"Built {len(index_items)} politician pages")

if __name__ == "__main__":
    main()
