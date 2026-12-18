"""Build personalised Outlook copy-and-paste cards from a gift grid.

The grid is an .xlsx whose first sheet has a header row and three columns:
  A  Greeting Line       -> "Dear <A>,"
  B  Team on Card        -> the signature under "Yours in gratitude and peace,"
  C  Responsible Office  -> the first part of each file name ("<C>_<A>.html")

Each card is the phone-artwork paste layout (see ../outlook-paste-phone.html): every visible pixel
is an image, so mail-app dark modes have nothing to recolour. Two text panels are unique per card
(greeting + letter, and closing + signature + logos); the animated borders, the side fillers and the
call to action are shared files that are already hosted.

Two steps, because the panel links must point at a pushed commit:
  python3 build_cards.py render <grid.xlsx> <workdir> [--only NAME ...]
      renders each card's panels into email/cards/<slug>/ and writes <workdir>/manifest.json
  (commit and push email/cards, then)
  python3 build_cards.py html <workdir> <panel_base_url> <outdir>
      writes one HTML per card plus a summary CSV into <outdir> and zips it
"""
import csv, html, json, os, re, subprocess, sys, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
EMAIL = os.path.dirname(HERE)
CARDS = os.path.join(EMAIL, "cards")
CDN = "https://fcetioh.stripocdn.email/content/guids/CABINET_00a0d6fecd8da9bb60e76471b2620e7f6abd9579eed82ce5074ff3a0ddf4182b/images/"
FILL = CDN + "hol26_card_bg.png"   # solid #150928
# The call to action is the same on every card; it is the panel already used by outlook-paste-phone.html.
CTA = "https://raw.githubusercontent.com/oscarbojorquez/holiday_gift_2025_v2/1ffdf37/email/images/hol26_paste_m_cta.png"

# Corrections to grid text, confirmed with the sender.
CORRECTIONS = {"Kate Child-Jones": "Kate Childs-Jones"}
# Rows whose greeting is shared with another row get their own file-name label, keyed by (greeting, signature).
LABELS = {
    ("Todd", "Craig Gering, Bryan Lourd, Joe Cohen, Mina Ross, and Maia Paterno"): "Todd Field",
    ("Todd", "Craig Gering"): "Todd Haynes",
}


def read_grid(path):
    import openpyxl
    ws = openpyxl.load_workbook(path, read_only=True, data_only=True).worksheets[0]
    rows = []
    for i, r in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if not r or not any(v not in (None, "") for v in r[:3]):
            continue
        greet, team, office = (str(v).strip() if v is not None else "" for v in r[:3])
        if not (greet and team and office):
            sys.exit(f"Row {i} is missing a value: {r[:3]}")
        for a, b in CORRECTIONS.items():
            team = team.replace(a, b)
        rows.append({"row": i, "greeting": greet, "team": team, "office": office})
    return rows


def split_names(team):
    """'A, B, and C' / 'A and B' / 'A' -> list of names, checked to rebuild the exact text."""
    names = [n.strip() for n in re.split(r",\s*and\s+|,\s*|\s+and\s+", team) if n.strip()]
    if join_plain(names) != team:
        sys.exit(f"Cannot parse the signature list: {team!r}")
    return names


def join_plain(names):
    if len(names) == 1:
        return names[0]
    if len(names) == 2:
        return f"{names[0]} and {names[1]}"
    return ", ".join(names[:-1]) + ", and " + names[-1]


def join_html(names):
    """Each name stays on one line, and the last two names stay together so no line holds a lone name."""
    nw = lambda s: f'<span style="white-space:nowrap">{s}</span>'
    esc = [html.escape(n).replace(" ", "&nbsp;") for n in names]
    if len(esc) == 1:
        return nw(esc[0])
    tail = nw(esc[-2] + ("&nbsp;and&nbsp;" if len(esc) == 2 else ",&nbsp;and&nbsp;") + esc[-1])
    return ", ".join(nw(n) for n in esc[:-2]) + (", " if len(esc) > 2 else "") + tail


def file_label(r):
    label = LABELS.get((r["greeting"], r["team"]), r["greeting"])
    clean = lambda s: re.sub(r"\s+", " ", re.sub(r"[^A-Za-z0-9 .\-]", " ", s)).strip()
    return f"{clean(r['office'])}_{clean(label)}"


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def filled_html(r):
    src = open(os.path.join(EMAIL, "index.html"), encoding="utf-8").read()
    g, t = 'mc:edit="greeting_line"></span>', 'mc:edit="team_on_card"></span>'
    assert src.count(g) == 1 and src.count(t) == 1, "index.html no longer has the empty Mandrill regions"
    src = src.replace(g, 'mc:edit="greeting_line">Dear ' + html.escape(r["greeting"]) + ",</span>")
    return src.replace(t, 'mc:edit="team_on_card">' + join_html(split_names(r["team"])) + "</span>")


def pad_even(path, out):
    """Pad a panel to even dimensions (so it is a whole pixel at 1x) with the card colour, 790px wide."""
    from PIL import Image
    im = Image.open(path).convert("RGB")
    w, h = 790, im.height + (im.height % 2)
    if im.width > w:
        sys.exit(f"Panel wider than expected: {path} {im.size}")
    c = Image.new("RGB", (w, h), (21, 9, 40))
    c.paste(im, (0, 0))
    c.save(out, optimize=True)
    return h // 2


def cmd_render(grid, work, only):
    os.makedirs(work, exist_ok=True)
    cards, seen = [], set()
    for r in read_grid(grid):
        name = file_label(r)
        if name in seen:
            sys.exit(f"Two rows would both be named {name!r}: add a label for one of them in LABELS")
        seen.add(name)
        if only and r["greeting"] not in only and name not in only:
            continue
        s = slug(name)
        tmp = os.path.join(work, s)
        os.makedirs(tmp, exist_ok=True)
        page = os.path.join(tmp, "filled.html")
        open(page, "w", encoding="utf-8").write(filled_html(r))
        subprocess.run(["node", os.path.join(HERE, "render_panels.js"), page, tmp], check=True, capture_output=True)
        dest = os.path.join(CARDS, s)
        os.makedirs(dest, exist_ok=True)
        h1 = pad_even(os.path.join(tmp, "text_1.png"), os.path.join(dest, "text_1.png"))
        h2 = pad_even(os.path.join(tmp, "text_2.png"), os.path.join(dest, "text_2.png"))
        cards.append({**r, "file": name + ".html", "slug": s, "h1": h1, "h2text": h2})
        print(f"rendered {name}: panels {h1} / {h2} px")
    json.dump(cards, open(os.path.join(work, "manifest.json"), "w"), indent=1)


def img(src, w, h, alt=""):
    return (f'<img src="{src}" width="{w}" height="{h}" alt="{html.escape(alt)}" '
            f'style="display:block;width:{w}px;height:{h}px;border:0;outline:none;text-decoration:none">')


TD = 'valign="top" style="padding:0;margin:0;font-size:0;line-height:0;mso-line-height-rule:exactly'


def side(w, H, vine, vh, align):
    gap = H - vh
    if gap < 0:
        sys.exit("A section is shorter than its vine; the layout needs revisiting")
    top = gap // 2 if align == "middle" else gap
    parts = ([img(FILL, w, top)] if top else []) + [img(CDN + vine, w, vh)] + ([img(FILL, w, gap - top)] if gap - top else [])
    rows = "".join(f'<tr><td {TD}">{p}</td></tr>' for p in parts)
    return (f'<td width="{w}" {TD};width:{w}px"><table role="presentation" width="{w}" cellpadding="0" cellspacing="0" '
            f'border="0" bgcolor="#150928" style="width:{w}px;background-color:#150928;border-collapse:collapse;'
            f'mso-table-lspace:0pt;mso-table-rspace:0pt">{rows}</table></td>')


def card_html(c, base):
    H1, H2 = c["h1"], c["h2text"] + 57
    p1, p2 = f"{base}{c['slug']}/text_1.png", f"{base}{c['slug']}/text_2.png"
    alt1 = (f"Dear {c['greeting']}, As another year comes to a close, the holidays return with their familiar comforts. "
            "A time to reflect, share a meal, and make room at the table for those we hold dear. "
            "But for millions of people, the comfort of knowing where their next meal will come from is far from certain. "
            "This holiday season, we are proud to make a donation in your name to the World Food Programme and Feeding America, "
            "two organizations working to bring nourishment and care to those who need it most. "
            "Because of your goodness, this season, there is Hope on the Table.")
    alt2 = ("Because of you, more families near and far will have the chance to gather over a meal and feel the warmth of others. "
            f"Happy Holidays. Yours in gratitude and peace, {c['team']}. "
            "Feeding America, the World Food Programme, and CAA Community & Impact.")
    return f'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Hope on the Table</title>
<!-- Outlook copy-and-paste card for {html.escape(c['greeting'])} (gift grid row {c['row']}).
     Open in a browser, press Ctrl+A (Cmd+A), Ctrl+C (Cmd+C), and paste into a new Outlook message.
     Generated by email/batch/build_cards.py; layout as email/outlook-paste-phone.html. -->
</head>
<body style="margin:0;padding:0">
<table role="presentation" width="600" cellpadding="0" cellspacing="0" border="0" align="center" bgcolor="#150928" style="width:600px;background-color:#150928;border-collapse:collapse;mso-table-lspace:0pt;mso-table-rspace:0pt;margin:0 auto">
 <tr>
  <td colspan="3" {TD}">{img(CDN + "hol26_border_m_top.gif", 600, 121)}</td>
 </tr>
 <tr>
  {side(110, H1, "hol26_border_m_upper_left.gif", 624, "middle")}
  <td width="395" {TD};width:395px">{img(p1, 395, H1, alt1)}</td>
  {side(95, H1, "hol26_border_m_upper_right.gif", 628, "middle")}
 </tr>
 <tr>
  <td colspan="3" {TD}">{img(CDN + "hol26_border_m_centre.gif", 600, 91)}</td>
 </tr>
 <tr>
  {side(110, H2, "hol26_border_m_lower_left_v2.gif", 486, "bottom")}
  <td width="395" {TD};width:395px">{img(p2, 395, c["h2text"], alt2)}<a href="https://holiday.caa.com/" target="_blank" style="display:block;text-decoration:none;border:0">{img(CTA, 395, 57, "To see your gift in action, click here")}</a></td>
  {side(95, H2, "hol26_border_m_lower_right_v2.gif", 490, "bottom")}
 </tr>
 <tr>
  <td colspan="3" {TD}">{img(CDN + "hol26_border_m_bottom_v2.gif", 600, 117)}</td>
 </tr>
</table>
</body>
</html>
'''


def cmd_html(work, base, out):
    cards = json.load(open(os.path.join(work, "manifest.json")))
    os.makedirs(out, exist_ok=True)
    for c in cards:
        open(os.path.join(out, c["file"]), "w", encoding="utf-8").write(card_html(c, base))
    with open(os.path.join(out, "summary.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["File", "Grid row", "Greeting", "Team on Card", "Responsible Office"])
        for c in cards:
            w.writerow([c["file"], c["row"], f"Dear {c['greeting']},", c["team"], c["office"]])
    zpath = out.rstrip("/") + ".zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for n in sorted(os.listdir(out)):
            z.write(os.path.join(out, n), os.path.join(os.path.basename(out.rstrip("/")), n))
    print(f"wrote {len(cards)} cards to {out} and {zpath}")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["render"]:
        only = a[a.index("--only") + 1:] if "--only" in a else []
        cmd_render(a[1], a[2], only)
    elif a[:1] == ["html"]:
        cmd_html(a[1], a[2], a[3])
    else:
        sys.exit(__doc__)
