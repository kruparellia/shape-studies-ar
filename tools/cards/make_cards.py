"""Build the one-QR Christmas card system.

    python tools/cards/make_cards.py            # sheet (if missing) + every piece in specs/
    python tools/cards/make_cards.py --sheet    # also redraw the printed sheet and its tracking target
    python tools/cards/make_cards.py nike       # just one piece

One printed sheet for everyone: greeting + a festive pattern with the QR code in the middle. The QR opens the base
site (cards/index.html), where you pick a piece; the AR page (cards/ar.html) tracks the pattern and the piece rises
out of the paper and follows it. Adding a piece never changes the printed sheet.

Writes:  cards/sheet/  christmas-card-a4.pdf, christmas-card-letter.pdf, marker.jpg, target.mind, sheet.json, preview.png
         cards/p/<id>/ model.glb (lighter, for the browser), card.usdz (iPhone Quick Look backup), thumb.jpg
         cards/pieces.json  (the list the base site and AR page read)
Spec keys (specs/<id>.json, paths relative to the spec or absolute):
  id, title, blurb, thumb (image for the menu), model_glb, model_usdz,
  art_width_m (artwork width inside the model, metres), display_width_cm (default 13), stand_at (default 0.9),
  order (menu position), texture_scale (default 0.5),
  free_only (true: just table AR, skip card-tracking files), site_usdz / site_glb / site_page (the piece's normal table-AR files and page on the site, relative to cards/)
Needs: pillow reportlab qrcode usd-core, node + playwright chromium.
"""
import json, os, subprocess, sys, shutil, tempfile, zipfile, math
from PIL import Image
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4, LETTER
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
CARDS = os.path.join(REPO, 'cards')
SITE = 'https://kruparellia.github.io/shape-studies-ar/cards/'
SHEET = dict(greeting='Merry Christmas', subline='and a very happy New Year', print_width_cm=16, seed=7)
RED, GREEN, INK, SOFT = (0.70, 0.15, 0.12), (0.12, 0.36, 0.23), (0.12, 0.16, 0.13), (0.36, 0.42, 0.38)
sys.path.insert(0, HERE)
import glb_optimize, make_marker

for name, f in [('Fraunces', 'Fraunces-SemiBold.ttf'), ('Work', 'WorkSans-Regular.ttf'), ('WorkSB', 'WorkSans-SemiBold.ttf')]:
    pdfmetrics.registerFont(TTFont(name, os.path.join(HERE, 'fonts', f)))


def snowflake(c, x, y, r):
    c.setStrokeColorRGB(*RED); c.setLineWidth(0.9); c.setLineCap(1)
    for k in range(6):
        a = math.pi / 3 * k
        c.line(x, y, x + r * math.cos(a), y + r * math.sin(a))
        bx, by = x + r * 0.55 * math.cos(a), y + r * 0.55 * math.sin(a)
        for d in (-1, 1):
            b = a + d * math.pi / 4
            c.line(bx, by, bx + r * 0.3 * math.cos(b), by + r * 0.3 * math.sin(b))


def draw_sheet(path, size, marker_jpg, width_cm):
    W, H = size
    c = canvas.Canvas(path, pagesize=size); c.setTitle('Christmas AR card')
    aw = width_cm * 10 * mm; ah = aw
    block = 29 * mm + ah + 10 * mm + 20 * mm
    top = H - (H - block) / 2; x0 = (W - aw) / 2
    c.setStrokeColorRGB(*GREEN); c.setLineWidth(0.8); c.roundRect(9 * mm, 9 * mm, W - 18 * mm, H - 18 * mm, 5 * mm)
    for fx, fy in [(9, 9), (W / mm - 9, 9), (9, H / mm - 9), (W / mm - 9, H / mm - 9)]:
        c.setFillColorRGB(1, 1, 1); c.circle(fx * mm, fy * mm, 4.5 * mm, stroke=0, fill=1); snowflake(c, fx * mm, fy * mm, 3.6 * mm)
    c.setFillColorRGB(*RED); c.setFont('Fraunces', 36); c.drawCentredString(W / 2, top - 13 * mm, SHEET['greeting'])
    c.setFillColorRGB(*SOFT); c.setFont('Work', 11.5); c.drawCentredString(W / 2, top - 21 * mm, SHEET['subline'])
    ay = top - 29 * mm - ah
    c.drawImage(marker_jpg, x0, ay, aw, ah)
    fy = ay - 10 * mm
    c.setFillColorRGB(*INK); c.setFont('WorkSB', 11.5); c.drawString(x0, fy, 'Scan the code, pick a surprise, then point your phone at this card')
    c.setFont('Work', 9.5); c.setFillColorRGB(*SOFT)
    c.drawString(x0, fy - 5.5 * mm, 'It pops up on the paper. Tilt or slide the card and it follows.')
    c.setFillColorRGB(*INK); c.setFont('Work', 10); c.setStrokeColorRGB(*SOFT); c.setLineWidth(0.5)
    for i, lab in enumerate(['To', 'From']):
        lx = x0 + i * (aw / 2 + 4 * mm); yy = fy - 16 * mm
        c.drawString(lx, yy, lab); c.line(lx + (8 if i == 0 else 12) * mm, yy - 1, lx + aw / 2 - 4 * mm, yy - 1)
    c.setFont('Work', 6.5); c.setFillColorRGB(0.6, 0.6, 0.6)
    c.drawRightString(x0 + aw, 12 * mm, f'Print at 100% (actual size). The pattern square should measure {width_cm:g} cm across.')
    c.showPage(); c.save()


def build_sheet():
    out = os.path.join(CARDS, 'sheet'); os.makedirs(out, exist_ok=True)
    big = os.path.join(out, '_marker.png')
    make_marker.make(SITE, big, 2000, SHEET['seed'])
    full = os.path.join(out, '_marker.jpg'); Image.open(big).convert('RGB').save(full, quality=93)
    m = Image.open(big).convert('RGB'); m.thumbnail((1000, 1000), Image.LANCZOS); m.save(os.path.join(out, 'marker.jpg'), quality=90)
    subprocess.run(['node', os.path.join(HERE, 'compile_target.mjs'), os.path.join(out, 'marker.jpg'), os.path.join(out, 'target.mind')], check=True)
    for name, size in [('christmas-card-a4.pdf', A4), ('christmas-card-letter.pdf', LETTER)]:
        draw_sheet(os.path.join(out, name), size, full, SHEET['print_width_cm'])
    subprocess.run(['pdftoppm', '-r', '60', '-png', '-singlefile', os.path.join(out, 'christmas-card-a4.pdf'), os.path.join(out, 'preview')], check=True)
    os.remove(big); os.remove(full)
    json.dump({'target': 'sheet/target.mind', 'aspect': 1.0, 'print_width_cm': SHEET['print_width_cm'], 'url': SITE},
              open(os.path.join(out, 'sheet.json'), 'w'), indent=1)


def make_usdz(src, dst, scale_m, stand_at, width_cm, marker):
    """Model anchored to the printed pattern for AR Quick Look (backup; may not follow a moving card)."""
    from pxr import Usd, UsdGeom, Sdf, Gf, UsdUtils
    tmp = tempfile.mkdtemp()
    with zipfile.ZipFile(src) as z:
        z.extractall(tmp); root = z.namelist()[0]
    st = Usd.Stage.Open(os.path.join(tmp, root)); art = st.GetDefaultPrim()
    bb = UsdGeom.BBoxCache(Usd.TimeCode.Default(), ['default', 'render']).ComputeWorldBound(art).ComputeAlignedRange()
    shutil.copy(marker, os.path.join(tmp, 'card_marker.jpg'))
    art.AddAppliedSchema('Preliminary_AnchoringAPI')
    art.CreateAttribute('preliminary:anchoring:type', Sdf.ValueTypeNames.Token, variability=Sdf.VariabilityUniform).Set('image')
    rp = st.DefinePrim(art.GetPath().AppendChild('CardImage'), 'Preliminary_ReferenceImage')
    rp.CreateAttribute('image', Sdf.ValueTypeNames.Asset, variability=Sdf.VariabilityUniform).Set(Sdf.AssetPath('card_marker.jpg'))
    rp.CreateAttribute('physicalWidth', Sdf.ValueTypeNames.Double, variability=Sdf.VariabilityUniform).Set(float(width_cm))
    art.CreateRelationship('preliminary:imageAnchoring:referenceImage').SetTargets([rp.GetPath()])
    back = -(width_cm / 100 / 2) * stand_at                  # image top is -Z on the anchor
    x = UsdGeom.Xformable(art)
    x.AddTranslateOp(opSuffix='card').Set(Gf.Vec3d(0, 0, back - bb.GetMin()[2] * scale_m))
    x.AddScaleOp(opSuffix='card').Set(Gf.Vec3f(scale_m, scale_m, scale_m))
    st.GetRootLayer().Save()
    if os.path.exists(dst): os.remove(dst)
    assert UsdUtils.CreateNewUsdzPackage(Sdf.AssetPath(os.path.join(tmp, root)), dst)
    shutil.rmtree(tmp)


def build_piece(spec_path):
    spec = json.load(open(spec_path))
    rel = lambda p: p if os.path.isabs(p) else os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(spec_path)), p))
    width_cm = SHEET['print_width_cm']
    out = os.path.join(CARDS, 'p', spec['id']); os.makedirs(out, exist_ok=True)
    disp = spec.get('display_width_cm', 13)
    scale_m = (disp / 100) / spec['art_width_m'] if 'art_width_m' in spec else 1.0               # model metres -> real metres
    t = Image.open(rel(spec['thumb'])).convert('RGB'); t.thumbnail((600, 600), Image.LANCZOS); t.save(os.path.join(out, 'thumb.jpg'), quality=85)
    if spec.get('free_only'):   # table AR only (no printed-card tracking files)
        print('built piece', spec['id'])
        return {'id': spec['id'], 'title': spec['title'], 'blurb': spec.get('blurb', ''), 'order': spec.get('order', 100),
                'thumb': f"p/{spec['id']}/thumb.jpg", 'free_usdz': spec['site_usdz'], 'free_glb': spec['site_glb'], 'page': spec.get('site_page', '')}
    glb_optimize.optimize(rel(spec['model_glb']), os.path.join(out, 'model.glb'), spec.get('texture_scale', 0.5), 1024)
    make_usdz(rel(spec['model_usdz']), os.path.join(out, 'card.usdz'), scale_m, spec.get('stand_at', 0.9), width_cm,
              os.path.join(CARDS, 'sheet', 'marker.jpg'))
    print('built piece', spec['id'])
    return {'id': spec['id'], 'title': spec['title'], 'blurb': spec.get('blurb', ''), 'order': spec.get('order', 100),
            'thumb': f"p/{spec['id']}/thumb.jpg", 'model': f"p/{spec['id']}/model.glb", 'usdz': f"p/{spec['id']}/card.usdz",
            'scale': round(scale_m * 100 / width_cm, 5),           # anchor units (marker widths) per model metre
            'standAt': spec.get('stand_at', 0.9),
            # free placement (AR Quick Look / Scene Viewer on a table, move + pinch to scale): paths relative to cards/
            'free_usdz': spec.get('site_usdz', f"p/{spec['id']}/card.usdz"), 'free_glb': spec.get('site_glb', f"p/{spec['id']}/model.glb"),
            'page': spec.get('site_page', '')}


def main(args):
    if '--sheet' in args or not os.path.exists(os.path.join(CARDS, 'sheet', 'target.mind')):
        build_sheet()
    names = [a for a in args if not a.startswith('--')]
    pj = os.path.join(CARDS, 'pieces.json')
    pieces = {p['id']: p for p in (json.load(open(pj)) if os.path.exists(pj) else [])}
    for f in sorted(os.listdir(os.path.join(HERE, 'specs'))):
        if f.endswith('.json') and (not names or f[:-5] in names):
            p = build_piece(os.path.join(HERE, 'specs', f)); pieces[p['id']] = p
    json.dump(sorted(pieces.values(), key=lambda p: (p['order'], p['title'])), open(pj, 'w'), indent=1)


if __name__ == '__main__':
    main(sys.argv[1:])
