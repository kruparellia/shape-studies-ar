"""Draw the universal Christmas sheet marker: a busy, non-repeating festive pattern (so the phone can track it)
with the QR code to the base site in a white panel in the middle.
Usage: python make_marker.py URL out.png [--px 2000] [--seed 7]"""
import argparse, math, random
from PIL import Image, ImageDraw, ImageFilter
import qrcode

GREEN, DARK, RED, GOLD, WHITE, CREAM = (24, 86, 52), (14, 52, 32), (190, 38, 30), (236, 178, 48), (255, 255, 255), (250, 244, 228)


def snowflake(d, x, y, r, a0, w, col):
    for k in range(6):
        a = a0 + math.pi / 3 * k
        ex, ey = x + r * math.cos(a), y + r * math.sin(a)
        d.line([(x, y), (ex, ey)], fill=col, width=w)
        for s in (0.45, 0.7):
            bx, by = x + r * s * math.cos(a), y + r * s * math.sin(a)
            for sg in (-1, 1):
                b = a + sg * math.pi / 4
                d.line([(bx, by), (bx + r * 0.28 * math.cos(b), by + r * 0.28 * math.sin(b))], fill=col, width=max(1, w - 1))


def star(d, x, y, r, a0, col, pts=5):
    p = []
    for k in range(pts * 2):
        rr = r if k % 2 == 0 else r * 0.45
        a = a0 + math.pi * k / pts
        p.append((x + rr * math.cos(a), y + rr * math.sin(a)))
    d.polygon(p, fill=col)


def ornament(d, x, y, r, col, rnd):
    d.ellipse([x - r, y - r, x + r, y + r], fill=col)
    d.rectangle([x - r * 0.3, y - r * 1.25, x + r * 0.3, y - r * 0.9], fill=GOLD)
    band = rnd.choice([WHITE, GOLD, DARK])
    d.chord([x - r, y - r * 0.25, x + r, y + r * 0.25], 0, 360, fill=band)
    d.ellipse([x - r * 0.55, y - r * 0.7, x - r * 0.2, y - r * 0.35], fill=WHITE)


def holly(d, x, y, r, a0):
    for sg in (-1, 1):
        a = a0 + sg * 0.6
        cx, cy = x + r * 0.6 * math.cos(a), y + r * 0.6 * math.sin(a)
        p = []
        for k in range(12):
            t = k / 12 * 2 * math.pi
            rr = r * (0.62 if k % 2 else 0.5)
            p.append((cx + rr * math.cos(t) * 1.0 * math.cos(a) - rr * 0.45 * math.sin(t) * math.sin(a),
                      cy + rr * math.cos(t) * math.sin(a) + rr * 0.45 * math.sin(t) * math.cos(a)))
        d.polygon(p, fill=(60, 150, 80))
    for k in range(3):
        a = a0 + math.pi + (k - 1) * 0.7
        bx, by = x + r * 0.22 * math.cos(a), y + r * 0.22 * math.sin(a)
        d.ellipse([bx - r * 0.17, by - r * 0.17, bx + r * 0.17, by + r * 0.17], fill=RED)


def candy(d, x, y, r, a0, w):
    pts = [(x + r * 0.4 * math.cos(a0 + math.pi * t / 8) - r * math.cos(a0 + 1.57) * 0, y) for t in range(0)]
    # straight shaft + hook, drawn as thick segments with red/white stripes
    seg = []
    for k in range(10):
        seg.append((x + math.cos(a0) * r * (k / 9 - 0.5) * 2, y + math.sin(a0) * r * (k / 9 - 0.5) * 2))
    cx, cy = seg[-1][0] + math.cos(a0 + math.pi / 2) * r * 0.35, seg[-1][1] + math.sin(a0 + math.pi / 2) * r * 0.35
    for k in range(1, 7):
        t = a0 - math.pi / 2 + math.pi * k / 6
        seg.append((cx + math.cos(t) * r * 0.35, cy + math.sin(t) * r * 0.35))
    for i in range(len(seg) - 1):
        d.line([seg[i], seg[i + 1]], fill=RED if i % 2 else WHITE, width=w)


def make(url, out, px=2000, seed=7):
    rnd = random.Random(seed)
    im = Image.new('RGB', (px, px), GREEN)
    # mottled background so even the "empty" areas have texture to track
    noise = Image.effect_noise((px // 8, px // 8), 60).resize((px, px), Image.BICUBIC).filter(ImageFilter.GaussianBlur(6))
    im = Image.composite(Image.new('RGB', (px, px), (32, 104, 64)), im, noise.point(lambda v: max(0, v - 110) * 2))
    d = ImageDraw.Draw(im)
    panel = px * 0.40
    c0, c1 = (px - panel) / 2, (px + panel) / 2
    placed = []
    def free(x, y, r):
        if c0 - r - px * 0.02 < x < c1 + r + px * 0.02 and c0 - r - px * 0.02 < y < c1 + r + px * 0.02:
            return False
        return all((x - a) ** 2 + (y - b) ** 2 > (r + c + px * 0.008) ** 2 for a, b, c in placed)
    kinds = ['flake', 'star', 'orn', 'holly', 'candy', 'dot']
    tries = 0
    while tries < 20000 and len(placed) < 260:
        tries += 1
        r = px * rnd.choice([0.018, 0.024, 0.032, 0.042, 0.055, 0.07])
        x, y = rnd.uniform(r * 0.6, px - r * 0.6), rnd.uniform(r * 0.6, px - r * 0.6)
        if not free(x, y, r):
            continue
        placed.append((x, y, r)); k = rnd.choice(kinds); a = rnd.uniform(0, math.tau)
        if k == 'flake': snowflake(d, x, y, r, a, max(3, int(r / 9)), rnd.choice([WHITE, CREAM]))
        elif k == 'star': star(d, x, y, r, a, rnd.choice([GOLD, WHITE, GOLD]))
        elif k == 'orn': ornament(d, x, y, r * 0.8, rnd.choice([RED, GOLD, (40, 90, 170), RED]), rnd)
        elif k == 'holly': holly(d, x, y, r, a)
        elif k == 'candy': candy(d, x, y, r * 0.85, a, max(5, int(r / 4.5)))
        else: d.ellipse([x - r * 0.35, y - r * 0.35, x + r * 0.35, y + r * 0.35], fill=rnd.choice([WHITE, GOLD, RED]))
    # white rounded panel with QR
    d.rounded_rectangle([c0, c0, c1, c1], radius=px * 0.025, fill=WHITE, outline=GOLD, width=int(px * 0.008))
    q = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=10, border=0); q.add_data(url); q.make()
    qi = q.make_image(fill_color=(20, 30, 24), back_color='white').convert('RGB')
    qs = int(panel * 0.80)
    im.paste(qi.resize((qs, qs), Image.NEAREST), (int(px / 2 - qs / 2), int(px / 2 - qs / 2)))
    im.save(out)
    return out


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('url'); ap.add_argument('out')
    ap.add_argument('--px', type=int, default=2000); ap.add_argument('--seed', type=int, default=7)
    a = ap.parse_args(); make(a.url, a.out, a.px, a.seed)
