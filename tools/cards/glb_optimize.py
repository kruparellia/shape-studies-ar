"""Shrink the textures inside a GLB so it loads fast on a phone browser.
Usage: python glb_optimize.py in.glb out.glb [--scale 0.5] [--max 1024]
Every image is scaled by --scale (never above --max px on its long side). Opaque images become JPEG,
images with transparency become palette PNG (fine for flat artwork and pixel-art flipbook frames)."""
import argparse, io, json, struct
from PIL import Image


def optimize(src, dst, scale=0.5, max_px=1024, quality=85):
    b = open(src, 'rb').read()
    jl = struct.unpack('<I', b[12:16])[0]
    j = json.loads(b[20:20 + jl])
    bin0 = 20 + jl + 8
    views = [b[bin0 + v.get('byteOffset', 0): bin0 + v.get('byteOffset', 0) + v['byteLength']] for v in j['bufferViews']]
    for im in j.get('images', []):
        I = Image.open(io.BytesIO(views[im['bufferView']]))
        w, h = I.size
        f = min(scale, max_px / max(w, h))
        if f < 1 and min(w, h) * f >= 4:
            I = I.resize((max(1, round(w * f)), max(1, round(h * f))), Image.LANCZOS)
        out = io.BytesIO()
        has_alpha = I.mode in ('RGBA', 'LA', 'P') and I.convert('RGBA').getextrema()[3][0] < 255
        if has_alpha:
            I.convert('RGBA').quantize(256, method=Image.Quantize.FASTOCTREE).save(out, 'PNG', optimize=True)
            im['mimeType'] = 'image/png'
        else:
            I.convert('RGB').save(out, 'JPEG', quality=quality, optimize=True)
            im['mimeType'] = 'image/jpeg'
        views[im['bufferView']] = out.getvalue()
    blob = bytearray()
    for v, d in zip(j['bufferViews'], views):
        while len(blob) % 4:
            blob.append(0)
        v['byteOffset'] = len(blob); v['byteLength'] = len(d); blob.extend(d)
    while len(blob) % 4:
        blob.append(0)
    j['buffers'] = [{'byteLength': len(blob)}]
    js = json.dumps(j, separators=(',', ':')).encode()
    js += b' ' * (-len(js) % 4)
    total = 12 + 8 + len(js) + 8 + len(blob)
    with open(dst, 'wb') as fo:
        fo.write(struct.pack('<III', 0x46546C67, 2, total))
        fo.write(struct.pack('<II', len(js), 0x4E4F534A)); fo.write(js)
        fo.write(struct.pack('<II', len(blob), 0x004E4942)); fo.write(blob)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('src'); ap.add_argument('dst')
    ap.add_argument('--scale', type=float, default=0.5); ap.add_argument('--max', type=int, default=1024)
    a = ap.parse_args()
    optimize(a.src, a.dst, a.scale, a.max)
