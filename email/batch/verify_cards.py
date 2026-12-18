"""Check generated cards against the gift grid, two independent ways.

  python3 verify_cards.py <grid.xlsx> <workdir> <outdir>

1. DATA: re-reads the grid on its own (not through build_cards) and checks, for every row, that exactly
   one HTML exists with the expected file name, that its alt text carries that row's greeting and
   signature, and that its two panel links point at that card's own images (no cross-wiring).
2. IMAGES: runs text recognition (tesseract) on each card's rendered panels and checks that the
   greeting line and the full signature read back as the grid says.
Prints one line per card and a final count; exits non-zero if anything fails.
"""
import html, json, os, re, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
CARDS = os.path.join(os.path.dirname(HERE), "cards")
EXPECTED_CORRECTIONS = {"Kate Child-Jones": "Kate Childs-Jones"}
EXPECTED_NAMES = {("Todd", "Craig Gering"): "Craig Gering_Todd Haynes.html",
                  ("Todd", "Craig Gering, Bryan Lourd, Joe Cohen, Mina Ross, and Maia Paterno"): "Craig Gering_Todd Field.html"}


def grid_rows(path):
    import openpyxl
    ws = openpyxl.load_workbook(path, read_only=True, data_only=True).worksheets[0]
    out = []
    for i, r in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if r and any(r[:3]):
            g, t, o = (str(v).strip() for v in r[:3])
            for a, b in EXPECTED_CORRECTIONS.items():
                t = t.replace(a, b)
            name = EXPECTED_NAMES.get((g, t), f"{o}_{re.sub(r' +', ' ', re.sub(r'[^A-Za-z0-9 .-]', ' ', g)).strip()}.html")
            out.append({"row": i, "greeting": g, "team": t, "office": o, "file": name})
    return out


def norm(s):
    s = s.replace("\u2019", "'").replace("|", "I")
    return re.sub(r"\s+", " ", s).strip()


def ocr(png, crop=None):
    from PIL import Image, ImageOps
    im = Image.open(png).convert("L")
    if crop:
        im = im.crop(crop)
    im = ImageOps.invert(im).resize((im.width * 2, im.height * 2))
    with tempfile.NamedTemporaryFile(suffix=".png") as f:
        im.save(f.name)
        return subprocess.run(["tesseract", f.name, "-", "--psm", "6"], capture_output=True, text=True).stdout


def main(grid, work, out):
    rows = grid_rows(grid)
    manifest = {c["file"]: c for c in json.load(open(os.path.join(work, "manifest.json")))}
    files = sorted(f for f in os.listdir(out) if f.endswith(".html"))
    fails = []
    if len(files) != len(rows) or len({r["file"] for r in rows}) != len(rows):
        fails.append(f"COUNT: {len(rows)} grid rows, {len({r['file'] for r in rows})} distinct names, {len(files)} HTML files")
    extra = set(files) - {r["file"] for r in rows}
    if extra:
        fails.append(f"UNEXPECTED FILES: {sorted(extra)}")
    for r in rows:
        bad = []
        path = os.path.join(out, r["file"])
        if not os.path.exists(path):
            fails.append(f"row {r['row']} {r['file']}: MISSING")
            continue
        h = html.unescape(open(path, encoding="utf-8").read())
        c = manifest.get(r["file"], {})
        # 1. Data
        if c.get("greeting") != r["greeting"] or c.get("team") != r["team"] or c.get("row") != r["row"]:
            bad.append("manifest differs from grid")
        if f'alt="Dear {r["greeting"]}, As another year' not in h:
            bad.append("greeting alt text")
        if f"Yours in gratitude and peace, {r['team']}. " not in h:
            bad.append("signature alt text")
        srcs = re.findall(r'src="[^"]*/cards/([^/"]+)/(text_[12])\.png"', h)
        if sorted(srcs) != [(c.get("slug"), "text_1"), (c.get("slug"), "text_2")]:
            bad.append(f"panel links {srcs}")
        # 2. Images
        d = os.path.join(CARDS, c.get("slug", "?"))
        g_text = norm(ocr(os.path.join(d, "text_1.png"), (0, 0, 790, 160)))
        if f"Dear {r['greeting']}," not in g_text:
            bad.append(f"greeting reads {g_text!r}")
        t_text = norm(ocr(os.path.join(d, "text_2.png")))
        m = re.search(r"Yours in gratitude and peace, (.*)", t_text)
        sig = m.group(1) if m else ""
        if not sig.startswith(r["team"]):
            bad.append(f"signature reads {sig[:len(r['team']) + 20]!r}")
        status = "OK  " if not bad else "FAIL"
        print(f"{status} row {r['row']:>2}  {r['file']}  |  Dear {r['greeting']},  |  {r['team']}" + ("" if not bad else "\n      " + "; ".join(bad)))
        if bad:
            fails.append(r["file"])
    print(f"\n{len(rows) - len([f for f in fails if f.endswith('.html')])} of {len(rows)} cards pass both checks")
    for f in fails:
        if not f.endswith(".html"):
            print(f)
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main(*sys.argv[1:4])
