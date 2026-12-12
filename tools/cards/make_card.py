"""Build one AR Christmas card from a spec file.

    python tools/cards/make_card.py tools/cards/specs/nike.json

Writes cards/<id>/ in this repo: the printable card (card-a4.pdf, card-letter.pdf, card-preview.png), its QR code,
the phone page (index.html), the image target the phone tracks (target.mind), a lighter model for the browser
(model.glb), and an iPhone AR Quick Look backup anchored to the printed picture (card.usdz).
Then rebuilds the cards/index.html gallery. Needs: pillow reportlab qrcode usd-core, node + playwright.

Spec keys (paths are relative to the spec file, or absolute):
  id, title, greeting, subline, art (flat artwork image = what gets printed and tracked),
  model_glb, model_usdz, art_width_m (artwork width inside the model, metres),
  print_width_cm (default 15), stand_at (0 centre .. 1 top edge of art, default 0.9), base_url (optional)
"""
import html as htmlmod, json, os, subprocess, sys, shutil, tempfile, zipfile, io
from PIL import Image
import qrcode
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4, LETTER
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
BASE_URL = 'https://kruparellia.github.io/shape-studies-ar/cards/'
RED, GREEN, INK, SOFT = (0.70, 0.15, 0.12), (0.12, 0.36, 0.23), (0.12, 0.16, 0.13), (0.36, 0.42, 0.38)

for name, f in [('Fraunces', 'Fraunces-SemiBold.ttf'), ('Work', 'WorkSans-Regular.ttf'), ('WorkSB', 'WorkSans-SemiBold.ttf')]:
    pdfmetrics.registerFont(TTFont(name, os.path.join(HERE, 'fonts', f)))


def snowflake(c, x, y, r, color):
    import math
    c.setStrokeColorRGB(*color); c.setLineWidth(0.9); c.setLineCap(1)
    for k in range(6):
        a = math.pi / 3 * k; ex, ey = x + r * math.cos(a), y + r * math.sin(a)
        c.line(x, y, ex, ey)
        for s in (0.55,):
            bx, by = x + r * s * math.cos(a), y + r * s * math.sin(a)
            for d in (-1, 1):
                b = a + d * math.pi / 4
                c.line(bx, by, bx + r * 0.3 * math.cos(b), by + r * 0.3 * math.sin(b))


def draw_card(path, size, spec, art_path, qr_img):
    W, H = size
    c = canvas.Canvas(path, pagesize=size)
    c.setTitle(f"{spec['title']} AR Christmas card"); c.setAuthor('AR Christmas cards')
    art = Image.open(art_path)
    aw = spec.get('print_width_cm', 15) * 10 * mm
    ah = aw * art.height / art.width
    qr = 26 * mm
    block = 20 * mm + 9 * mm + ah + 9 * mm + qr        # greeting, subline gap, art, gap, footer
    top = H - (H - block) / 2
    x0 = (W - aw) / 2
    # thin festive frame
    c.setStrokeColorRGB(*GREEN); c.setLineWidth(0.8); c.roundRect(9 * mm, 9 * mm, W - 18 * mm, H - 18 * mm, 5 * mm)
    for (fx, fy) in [(9, 9), (W / mm - 9, 9), (9, H / mm - 9), (W / mm - 9, H / mm - 9)]:
        c.setFillColorRGB(1, 1, 1); c.circle(fx * mm, fy * mm, 4.5 * mm, stroke=0, fill=1)
        snowflake(c, fx * mm, fy * mm, 3.6 * mm, RED)
    # greeting
    c.setFillColorRGB(*RED); c.setFont('Fraunces', 34)
    c.drawCentredString(W / 2, top - 13 * mm, spec['greeting'])
    if spec.get('subline'):
        c.setFillColorRGB(*SOFT); c.setFont('Work', 11.5)
        c.drawCentredString(W / 2, top - 21 * mm, spec['subline'])
    # the artwork (this is what the phone tracks: print at 100%)
    ay = top - 29 * mm - ah
    c.drawImage(art_path, x0, ay, aw, ah)
    # footer: QR, how-to, to/from
    fy = ay - 9 * mm - qr
    c.drawImage(ImageReader(qr_img), x0 - 1.5 * mm, fy, qr, qr)
    tx = x0 + qr + 3 * mm
    c.setFillColorRGB(*INK); c.setFont('WorkSB', 11.5); c.drawString(tx, fy + qr - 5 * mm, 'Scan me, then point your phone at the picture')
    c.setFont('Work', 9.2); c.setFillColorRGB(*SOFT)
    for i, line in enumerate(['1. Open the camera and scan this code.',
                              '2. Tap Start and point at the picture above.',
                              '3. Watch it pop up. Move the card, it follows.']):
        c.drawString(tx, fy + qr - 11 * mm - i * 4.6 * mm, line)
    lx = x0 + aw - 34 * mm
    c.setFillColorRGB(*INK); c.setFont('Work', 10); c.setStrokeColorRGB(*SOFT); c.setLineWidth(0.5)
    for i, lab in enumerate(['To', 'From']):
        yy = fy + qr - 11 * mm - i * 9 * mm
        c.drawString(lx, yy, lab); c.line(lx + 10 * mm, yy - 1, x0 + aw, yy - 1)
    c.setFont('Work', 6.5); c.setFillColorRGB(0.6, 0.6, 0.6)
    c.drawRightString(x0 + aw, 12 * mm, f"Print at 100% (actual size). The picture should measure {spec.get('print_width_cm', 15):g} cm across.")
    c.showPage(); c.save()


def make_usdz(src, dst, spec, aspect):
    """Copy of the model with an image anchor on the printed art (AR Quick Look backup)."""
    from pxr import Usd, UsdGeom, Sdf, Gf, UsdUtils
    width_cm = spec.get('print_width_cm', 15)
    tmp = tempfile.mkdtemp()
    with zipfile.ZipFile(src) as z:
        z.extractall(tmp); root = z.namelist()[0]
    st = Usd.Stage.Open(os.path.join(tmp, root))
    art = st.GetDefaultPrim()
    bbox = UsdGeom.BBoxCache(Usd.TimeCode.Default(), ['default', 'render']).ComputeWorldBound(art).ComputeAlignedRange()
    s = (width_cm / 100) / spec['art_width_m']
    back = -(aspect * width_cm / 100 / 2) * spec.get('stand_at', 0.9)        # image top is -Z on the anchor
    marker = os.path.join(tmp, 'card_marker.jpg')
    im = Image.open(spec['_art']).convert('RGB'); im.thumbnail((1500, 1500)); im.save(marker, quality=90)
    art.AddAppliedSchema('Preliminary_AnchoringAPI')
    art.CreateAttribute('preliminary:anchoring:type', Sdf.ValueTypeNames.Token, variability=Sdf.VariabilityUniform).Set('image')
    rp = st.DefinePrim(art.GetPath().AppendChild('CardImage'), 'Preliminary_ReferenceImage')
    rp.CreateAttribute('image', Sdf.ValueTypeNames.Asset, variability=Sdf.VariabilityUniform).Set(Sdf.AssetPath('card_marker.jpg'))
    rp.CreateAttribute('physicalWidth', Sdf.ValueTypeNames.Double, variability=Sdf.VariabilityUniform).Set(float(width_cm))
    art.CreateRelationship('preliminary:imageAnchoring:referenceImage').SetTargets([rp.GetPath()])
    x = UsdGeom.Xformable(art)
    x.AddTranslateOp(opSuffix='card').Set(Gf.Vec3d(0, 0, back - bbox.GetMin()[2] * s))
    x.AddScaleOp(opSuffix='card').Set(Gf.Vec3f(s, s, s))
    st.GetRootLayer().Save()
    if os.path.exists(dst): os.remove(dst)
    assert UsdUtils.CreateNewUsdzPackage(Sdf.AssetPath(os.path.join(tmp, root)), dst)
    shutil.rmtree(tmp)


def gallery():
    cards = []
    for f in sorted(os.listdir(os.path.join(HERE, 'specs'))):
        if f.endswith('.json'):
            cards.append(json.load(open(os.path.join(HERE, 'specs', f))))
    items = '\n'.join(f'''  <li><a href="{c['id']}/"><img src="{c['id']}/card-preview.png" alt="{c['title']} card"></a>
    <strong>{c['title']}</strong><span><a href="{c['id']}/card-a4.pdf">Print A4</a> · <a href="{c['id']}/card-letter.pdf">Print Letter</a> · <a href="{c['id']}/">Open AR</a></span></li>''' for c in cards)
    html = f'''<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>AR Christmas cards</title><style>
body{{margin:0;background:#f6f1e7;color:#1f2a22;font:16px/1.5 system-ui,sans-serif}}.w{{max-width:960px;margin:0 auto;padding:32px 20px}}
h1{{font:600 36px Georgia,serif;color:#b3261e;margin:0 0 4px}}p{{color:#5d6a60;margin:0 0 24px}}
ul{{list-style:none;padding:0;display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:24px}}
li img{{width:100%;border-radius:6px;box-shadow:0 8px 24px rgba(0,0,0,.15);background:#fff}}li strong{{display:block;margin-top:10px}}li span{{font-size:14px}}a{{color:#1f5c3a}}
</style></head><body><div class="w"><h1>AR Christmas cards</h1><p>Print a card at 100%, scan its code, and point the phone at the picture.</p>
<ul>
{items}
</ul></div></body></html>'''
    open(os.path.join(REPO, 'cards', 'index.html'), 'w').write(html)


def main(spec_path):
    spec = json.load(open(spec_path))
    rel = lambda p: p if os.path.isabs(p) else os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(spec_path)), p))
    spec['_art'] = rel(spec['art'])
    out = os.path.join(REPO, 'cards', spec['id']); os.makedirs(out, exist_ok=True)
    url = spec.get('base_url', BASE_URL) + spec['id'] + '/'
    art = Image.open(spec['_art']).convert('RGB')
    aspect = art.height / art.width
    # 1. tracked image (MindAR likes ~1000 px) + page thumbnail
    t = art.copy(); t.thumbnail((1000, 1000), Image.LANCZOS); t.save(os.path.join(out, 'art.jpg'), quality=88)
    subprocess.run(['node', os.path.join(HERE, 'compile_target.mjs'), os.path.join(out, 'art.jpg'), os.path.join(out, 'target.mind')], check=True)
    # 2. lighter model for the browser
    sys.path.insert(0, HERE); import glb_optimize
    glb_optimize.optimize(rel(spec['model_glb']), os.path.join(out, 'model.glb'), spec.get('texture_scale', 0.5), 1024)
    # 3. iPhone Quick Look backup
    make_usdz(rel(spec['model_usdz']), os.path.join(out, 'card.usdz'), spec, aspect)
    # 4. QR + printable cards
    q = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=20, border=2); q.add_data(url); q.make()
    qimg = q.make_image(fill_color=(31, 42, 34), back_color='white').convert('RGB'); qimg.save(os.path.join(out, 'qr.png'))
    printable = os.path.join(out, '_print.jpg'); art.save(printable, quality=95)
    for name, size in [('card-a4.pdf', A4), ('card-letter.pdf', LETTER)]:
        draw_card(os.path.join(out, name), size, spec, printable, qimg)
    os.remove(printable)
    subprocess.run(['pdftoppm', '-r', '60', '-png', '-singlefile', os.path.join(out, 'card-a4.pdf'), os.path.join(out, 'card-preview')], check=True)
    # 5. phone page
    cfg = {'target': 'target.mind', 'model': 'model.glb', 'artWidthM': spec['art_width_m'], 'artAspect': round(aspect, 5), 'standAt': spec.get('stand_at', 0.9)}
    html = open(os.path.join(HERE, 'template.html')).read()
    for k, v in {"title": htmlmod.escape(spec["title"]), "greeting": htmlmod.escape(spec["greeting"]), "subline": htmlmod.escape(spec.get("subline", "")), 'config': json.dumps(cfg)}.items():
        html = html.replace('{{' + k + '}}', v)
    open(os.path.join(out, 'index.html'), 'w').write(html)
    gallery()
    print('built', out, '->', url)


if __name__ == '__main__':
    for p in sys.argv[1:]:
        main(p)
