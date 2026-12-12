"""Turn a single-mesh 3D character (.glb, e.g. from fal / Rodin) into a Christmas AR piece:
the character standing on the table, a "Merry Christmas" sign floating above it, and looping falling snow.

    python build_character.py CHAR.glb OUT_DIR NAME [--height 0.22] [--title "Merry Christmas"] [--snow 150] [--yaw 0]

Writes OUT_DIR/NAME.usdz (iPhone AR Quick Look, snow is a skinned animation chunked to <=50 joints per skeleton,
keys on whole timecodes) and OUT_DIR/NAME.glb (Android / web, snow as node animation).
The character must be Y-up and face +Z (use --yaw to turn it). Needs: numpy pillow usd-core."""
import argparse, io, json, math, os, random, shutil, struct, tempfile
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FPS, LOOP_S, CHUNK = 24, 6, 50


# ---------------- read the character ----------------
def quat_mat(q):
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]], np.float64)


def read_glb(path):
    b = open(path, 'rb').read()
    jl = struct.unpack('<I', b[12:16])[0]; j = json.loads(b[20:20 + jl]); b0 = 20 + jl + 8
    def view(i):
        v = j['bufferViews'][i]; o = b0 + v.get('byteOffset', 0); return b[o:o + v['byteLength']]
    def acc(i):
        a = j['accessors'][i]; dt = {5126: np.float32, 5125: np.uint32, 5123: np.uint16, 5121: np.uint8}[a['componentType']]
        n = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}[a['type']]
        v = j['bufferViews'][a['bufferView']]; o = b0 + v.get('byteOffset', 0) + a.get('byteOffset', 0)
        return np.frombuffer(b, dt, a['count'] * n, o).reshape(-1, n) if n > 1 else np.frombuffer(b, dt, a['count'], o)
    node = next(n for n in j['nodes'] if 'mesh' in n)
    prim = j['meshes'][node['mesh']]['primitives'][0]
    P = acc(prim['attributes']['POSITION']).astype(np.float64); N = acc(prim['attributes']['NORMAL']).astype(np.float64)
    UV = acc(prim['attributes']['TEXCOORD_0']).astype(np.float64); I = acc(prim['indices']).astype(np.int64)
    R = quat_mat(node.get('rotation', [0, 0, 0, 1])); S = np.array(node.get('scale', [1, 1, 1])); T = np.array(node.get('translation', [0, 0, 0]))
    P = (P * S) @ R.T + T; N = N @ R.T; N /= np.linalg.norm(N, axis=1, keepdims=True) + 1e-12
    mat = j['materials'][prim.get('material', 0)]; pbr = mat.get('pbrMetallicRoughness', {})
    def img(info):
        if not info: return None
        return Image.open(io.BytesIO(view(j['images'][j['textures'][info['index']]['source']]['bufferView'])))
    tex = {'base': img(pbr.get('baseColorTexture')), 'normal': img(mat.get('normalTexture')), 'mr': img(pbr.get('metallicRoughnessTexture'))}
    fac = {'metal': pbr.get('metallicFactor', 1.0 if pbr.get('metallicRoughnessTexture') else 0.0), 'rough': pbr.get('roughnessFactor', 1.0)}
    return P, N, UV, I, tex, fac


# ---------------- the sign ----------------
def title_png(text, out, px=2048):
    font_path = os.path.join(HERE, 'fonts', 'MountainsOfChristmas-Bold.ttf')
    words = text.split(' ', 1) if len(text) > 12 else [text]
    font = ImageFont.truetype(font_path, 330)
    im = Image.new('RGBA', (px, int(px * 0.5)), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    lh = 330; y0 = (im.height - lh * len(words)) // 2 - 40
    for i, w in enumerate(words):
        x = px // 2; y = y0 + i * lh + lh // 2
        d.text((x, y), w, font=font, anchor='mm', fill=(20, 80, 45, 255), stroke_width=44, stroke_fill=(20, 80, 45, 255))
        d.text((x, y), w, font=font, anchor='mm', fill=(255, 255, 255, 255), stroke_width=28, stroke_fill=(255, 255, 255, 255))
        d.text((x, y), w, font=font, anchor='mm', fill=(200, 30, 35, 255))
    bb = im.getbbox(); im = im.crop((max(0, bb[0] - 8), max(0, bb[1] - 8), min(im.width, bb[2] + 8), min(im.height, bb[3] + 8)))
    im.save(out); return im.size


# ---------------- snow ----------------
def icosphere(r):
    t = (1 + 5 ** 0.5) / 2
    v = np.array([[-1, t, 0], [1, t, 0], [-1, -t, 0], [1, -t, 0], [0, -1, t], [0, 1, t], [0, -1, -t], [0, 1, -t],
                  [t, 0, -1], [t, 0, 1], [-t, 0, -1], [-t, 0, 1]], np.float64)
    v = v / np.linalg.norm(v, axis=1, keepdims=True) * r
    f = np.array([[0, 11, 5], [0, 5, 1], [0, 1, 7], [0, 7, 10], [0, 10, 11], [1, 5, 9], [5, 11, 4], [11, 10, 2], [10, 7, 6], [7, 1, 8],
                  [3, 9, 4], [3, 4, 2], [3, 2, 6], [3, 6, 8], [3, 8, 9], [4, 9, 5], [2, 4, 11], [6, 2, 10], [8, 6, 7], [9, 8, 1]])
    return v, f


def snow_paths(n, radius, top, seed=3):
    """Per flake: start position and a position per frame for one seamless loop; vis=0 on the frames it wraps."""
    rnd = random.Random(seed); F = FPS * LOOP_S
    flakes = []
    for k in range(n):
        a = rnd.uniform(0, math.tau); rr = radius * math.sqrt(rnd.uniform(0.02, 1))
        x0, z0 = rr * math.cos(a), rr * math.sin(a)
        laps = rnd.choice([1, 2, 2, 3])                 # falls `laps` times per loop -> different speeds
        ph = rnd.random(); sway = rnd.uniform(0.004, 0.012); sp = rnd.uniform(0, math.tau); size = rnd.uniform(0.6, 1.4)
        pos, vis = [], []
        for f in range(F + 1):
            u = (f / F * laps + ph) % 1.0
            y = top * (1 - u)
            sx = x0 + sway * math.sin(2 * math.pi * 2 * f / F + sp); sz = z0 + sway * math.cos(2 * math.pi * 1 * f / F + sp)
            pos.append((sx, y, sz))
        for f in range(F + 1):
            u0 = (f / F * laps + ph) % 1.0; u1 = ((f + 1) / F * laps + ph) % 1.0; um = ((f - 1) / F * laps + ph) % 1.0
            vis.append(0.0 if (u1 < u0 or u0 < um) else 1.0)   # hide on both keys around a wrap
        flakes.append(dict(pos=np.array(pos), vis=np.array(vis), size=size))
    return flakes


# ---------------- USD ----------------
def write_usdz(out, name, ch, sign, flakes, flake_r, tmp):
    from pxr import Usd, UsdGeom, UsdShade, UsdSkel, Sdf, Gf, Vt, UsdUtils
    usdc = os.path.join(tmp, name + '.usdc')
    st = Usd.Stage.CreateNew(usdc)
    UsdGeom.SetStageUpAxis(st, UsdGeom.Tokens.y); UsdGeom.SetStageMetersPerUnit(st, 1.0)
    F = FPS * LOOP_S
    st.SetStartTimeCode(0); st.SetEndTimeCode(F); st.SetTimeCodesPerSecond(FPS); st.SetFramesPerSecond(FPS)
    root = UsdGeom.Xform.Define(st, '/Root'); st.SetDefaultPrim(root.GetPrim())

    def material(path, tex, rough=0.8, metal=0.0, opacity_tex=False, normal=None, mr=None, emissive=None):
        m = UsdShade.Material.Define(st, path); sh = UsdShade.Shader.Define(st, path + '/S'); sh.CreateIdAttr('UsdPreviewSurface')
        rd = UsdShade.Shader.Define(st, path + '/st'); rd.CreateIdAttr('UsdPrimvarReader_float2'); rd.CreateInput('varname', Sdf.ValueTypeNames.Token).Set('st')
        def tx(n, f, outname, typ):
            t = UsdShade.Shader.Define(st, path + '/' + n); t.CreateIdAttr('UsdUVTexture')
            t.CreateInput('file', Sdf.ValueTypeNames.Asset).Set(f); t.CreateInput('st', Sdf.ValueTypeNames.Float2).ConnectToSource(rd.ConnectableAPI(), 'result')
            t.CreateInput('wrapS', Sdf.ValueTypeNames.Token).Set('repeat'); t.CreateInput('wrapT', Sdf.ValueTypeNames.Token).Set('repeat')
            t.CreateOutput(outname, typ); return t
        b = tx('base', tex, 'rgb', Sdf.ValueTypeNames.Float3)
        sh.CreateInput('diffuseColor', Sdf.ValueTypeNames.Color3f).ConnectToSource(b.ConnectableAPI(), 'rgb')
        if opacity_tex:
            b.CreateOutput('a', Sdf.ValueTypeNames.Float)
            sh.CreateInput('opacity', Sdf.ValueTypeNames.Float).ConnectToSource(b.ConnectableAPI(), 'a')
            sh.CreateInput('opacityThreshold', Sdf.ValueTypeNames.Float).Set(0.5)
        if emissive:
            sh.CreateInput('emissiveColor', Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(*emissive))
        if normal:
            n = tx('nrm', normal, 'rgb', Sdf.ValueTypeNames.Float3)
            n.CreateInput('scale', Sdf.ValueTypeNames.Float4).Set(Gf.Vec4f(2, 2, 2, 1)); n.CreateInput('bias', Sdf.ValueTypeNames.Float4).Set(Gf.Vec4f(-1, -1, -1, 0))
            n.CreateInput('sourceColorSpace', Sdf.ValueTypeNames.Token).Set('raw')
            sh.CreateInput('normal', Sdf.ValueTypeNames.Normal3f).ConnectToSource(n.ConnectableAPI(), 'rgb')
        if mr:
            t = tx('mr', mr, 'g', Sdf.ValueTypeNames.Float); t.CreateOutput('b', Sdf.ValueTypeNames.Float)
            t.CreateInput('sourceColorSpace', Sdf.ValueTypeNames.Token).Set('raw')
            sh.CreateInput('roughness', Sdf.ValueTypeNames.Float).ConnectToSource(t.ConnectableAPI(), 'g')
            sh.CreateInput('metallic', Sdf.ValueTypeNames.Float).ConnectToSource(t.ConnectableAPI(), 'b')
        else:
            sh.CreateInput('roughness', Sdf.ValueTypeNames.Float).Set(rough); sh.CreateInput('metallic', Sdf.ValueTypeNames.Float).Set(metal)
        m.CreateSurfaceOutput().ConnectToSource(sh.ConnectableAPI(), 'surface'); return m

    def mesh(path, P, N, UV, I, mat, double=False):
        me = UsdGeom.Mesh.Define(st, path)
        me.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(P.astype(np.float32)))
        me.CreateFaceVertexCountsAttr(Vt.IntArray.FromNumpy(np.full(len(I) // 3, 3, np.int32)))
        me.CreateFaceVertexIndicesAttr(Vt.IntArray.FromNumpy(I.astype(np.int32)))
        if N is not None:
            me.CreateNormalsAttr(Vt.Vec3fArray.FromNumpy(N.astype(np.float32))); me.SetNormalsInterpolation('vertex')
        if UV is not None:
            pv = UsdGeom.PrimvarsAPI(me).CreatePrimvar('st', Sdf.ValueTypeNames.TexCoord2fArray, UsdGeom.Tokens.vertex)
            pv.Set(Vt.Vec2fArray.FromNumpy(UV.astype(np.float32)))
        me.CreateSubdivisionSchemeAttr('none'); me.CreateDoubleSidedAttr(double)
        me.CreateExtentAttr(Vt.Vec3fArray([Gf.Vec3f(*P.min(0)), Gf.Vec3f(*P.max(0))]))
        UsdShade.MaterialBindingAPI.Apply(me.GetPrim()).Bind(mat); return me

    P, N, UV, I, tex, fac = ch
    cm = material('/Root/Looks/Char', '0/char_base.jpg', fac['rough'], fac['metal'],
                  normal='0/char_normal.png' if tex['normal'] else None, mr='0/char_mr.png' if tex['mr'] else None)
    mesh('/Root/Character', P, N, np.stack([UV[:, 0], 1 - UV[:, 1]], 1), I, cm, double=True)
    # sign: front and back quads (back uses mirrored u so the words read correctly from behind)
    if sign:
     (w, h, cy, z) = sign
     q = np.array([[-w / 2, cy - h / 2, z], [w / 2, cy - h / 2, z], [w / 2, cy + h / 2, z], [-w / 2, cy + h / 2, z]])
     smat = material('/Root/Looks/Sign', '0/sign.png', 0.6, 0.0, opacity_tex=True, emissive=(0.12, 0.12, 0.12))
     mesh('/Root/SignFront', q + [0, 0, 0.0015], np.tile([0, 0, 1.0], (4, 1)), np.array([[0, 0], [1, 0], [1, 1], [0, 1]]), np.array([0, 1, 2, 0, 2, 3]), smat)
     mesh('/Root/SignBack', q - [0, 0, 0.0015], np.tile([0, 0, -1.0], (4, 1)), np.array([[1, 0], [0, 0], [0, 1], [1, 1]]), np.array([0, 2, 1, 0, 3, 2]), smat)
    # snow: skinned flakes, one joint each
    fmat = UsdShade.Material.Define(st, '/Root/Looks/Snow'); fs = UsdShade.Shader.Define(st, '/Root/Looks/Snow/S'); fs.CreateIdAttr('UsdPreviewSurface')
    fs.CreateInput('diffuseColor', Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(1, 1, 1)); fs.CreateInput('emissiveColor', Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(0.55, 0.6, 0.65))
    fs.CreateInput('roughness', Sdf.ValueTypeNames.Float).Set(0.9); fmat.CreateSurfaceOutput().ConnectToSource(fs.ConnectableAPI(), 'surface')
    sv, sf = icosphere(flake_r)
    for c0 in range(0, len(flakes), CHUNK):
        grp = flakes[c0:c0 + CHUNK]; k = len(grp); base = f'/Root/Snow{c0 // CHUNK}'
        UsdSkel.Root.Define(st, base)
        skel = UsdSkel.Skeleton.Define(st, base + '/Skel')
        names = [f'f{i:03d}' for i in range(k)]
        skel.CreateJointsAttr(names)
        rest = [Gf.Matrix4d().SetTranslate(Gf.Vec3d(*map(float, fl['pos'][0]))) for fl in grp]
        skel.CreateBindTransformsAttr(Vt.Matrix4dArray(rest)); skel.CreateRestTransformsAttr(Vt.Matrix4dArray(rest))
        PP, II, JI = [], [], []
        for i, fl in enumerate(grp):
            II.append(sf + len(PP) * 12 if False else sf + i * len(sv)); PP.append(sv * fl['size'] + fl['pos'][0]); JI.append(np.full(len(sv), i))
        PP = np.concatenate(PP); II = np.concatenate(II).ravel(); JI = np.concatenate(JI)
        me = mesh(base + '/Flakes', PP, None, None, II, fmat)
        binding = UsdSkel.BindingAPI.Apply(me.GetPrim())
        binding.CreateSkeletonRel().SetTargets([skel.GetPath()])
        binding.CreateJointIndicesPrimvar(constant=False, elementSize=1).Set(Vt.IntArray.FromNumpy(JI.astype(np.int32)))
        binding.CreateJointWeightsPrimvar(constant=False, elementSize=1).Set(Vt.FloatArray.FromNumpy(np.ones(len(JI), np.float32)))
        binding.CreateGeomBindTransformAttr(Gf.Matrix4d(1))
        anim = UsdSkel.Animation.Define(st, base + '/Skel/Anim'); anim.CreateJointsAttr(names)
        anim.CreateRotationsAttr(Vt.QuatfArray([Gf.Quatf(1, 0, 0, 0)] * k))
        ta = anim.CreateTranslationsAttr(); sa = anim.CreateScalesAttr()
        for f in range(F + 1):
            ta.Set(Vt.Vec3fArray([Gf.Vec3f(*map(float, fl['pos'][f])) for fl in grp]), f)
            sa.Set(Vt.Vec3hArray([Gf.Vec3h(*([float(fl['vis'][f])] * 3)) for fl in grp]), f)
        UsdSkel.BindingAPI.Apply(skel.GetPrim()).CreateAnimationSourceRel().SetTargets([anim.GetPath()])
    st.GetRootLayer().Save()
    if os.path.exists(out): os.remove(out)
    assert UsdUtils.CreateNewUsdzPackage(Sdf.AssetPath(usdc), out)


# ---------------- GLB ----------------
def write_glb(out, ch, sign, flakes, flake_r, tmp):
    P, N, UV, I, tex, fac = ch
    blob = bytearray(); views = []; accs = []
    def view(data, target=None):
        while len(blob) % 4: blob.append(0)
        v = {'buffer': 0, 'byteOffset': len(blob), 'byteLength': len(data)}
        if target: v['target'] = target
        blob.extend(data); views.append(v); return len(views) - 1
    def acc(a, ct, typ, target=None, mm=False):
        a = np.ascontiguousarray(a); d = {'bufferView': view(a.tobytes(), target), 'componentType': ct, 'count': len(a), 'type': typ}
        if mm: d['min'] = a.min(0).tolist() if a.ndim > 1 else [float(a.min())]; d['max'] = a.max(0).tolist() if a.ndim > 1 else [float(a.max())]
        accs.append(d); return len(accs) - 1
    images, textures, materials, meshes, nodes = [], [], [], [], []
    def texture(f, mime):
        images.append({'bufferView': view(open(os.path.join(tmp, f), 'rb').read()), 'mimeType': mime}); textures.append({'source': len(images) - 1, 'sampler': 0}); return len(textures) - 1
    cmat = {'name': 'char', 'doubleSided': True, 'pbrMetallicRoughness': {'baseColorTexture': {'index': texture('0/char_base.jpg', 'image/jpeg')},
            'metallicFactor': fac['metal'], 'roughnessFactor': fac['rough']}}
    if tex['normal']: cmat['normalTexture'] = {'index': texture('0/char_normal.png', 'image/png')}
    if tex['mr']: cmat['pbrMetallicRoughness']['metallicRoughnessTexture'] = {'index': texture('0/char_mr.png', 'image/png')}
    materials.append(cmat)
    def add_mesh(name, P, N, UV, I, mat):
        at = {'POSITION': acc(P.astype(np.float32), 5126, 'VEC3', 34962, True)}
        if N is not None: at['NORMAL'] = acc(N.astype(np.float32), 5126, 'VEC3', 34962)
        if UV is not None: at['TEXCOORD_0'] = acc(UV.astype(np.float32), 5126, 'VEC2', 34962)
        meshes.append({'name': name, 'primitives': [{'attributes': at, 'indices': acc(I.astype(np.uint32), 5125, 'SCALAR', 34963), 'material': mat}]})
        return len(meshes) - 1
    nodes.append({'name': 'Character', 'mesh': add_mesh('Character', P, N, UV, I, 0)})
    if sign:
     sidx = texture('0/sign.png', 'image/png')
     materials.append({'name': 'sign', 'doubleSided': False, 'alphaMode': 'MASK', 'alphaCutoff': 0.5, 'emissiveFactor': [0.12, 0.12, 0.12],
                       'pbrMetallicRoughness': {'baseColorTexture': {'index': sidx}, 'metallicFactor': 0, 'roughnessFactor': 0.6}})
     (w, h, cy, z) = sign
     q = np.array([[-w / 2, cy - h / 2, z], [w / 2, cy - h / 2, z], [w / 2, cy + h / 2, z], [-w / 2, cy + h / 2, z]])
     nodes.append({'name': 'SignFront', 'mesh': add_mesh('SignFront', q + [0, 0, 0.0015], np.tile([0, 0, 1.0], (4, 1)), np.array([[0, 1], [1, 1], [1, 0], [0, 0]]), np.array([0, 1, 2, 0, 2, 3]), 1)})
     nodes.append({'name': 'SignBack', 'mesh': add_mesh('SignBack', q - [0, 0, 0.0015], np.tile([0, 0, -1.0], (4, 1)), np.array([[1, 1], [0, 1], [0, 0], [1, 0]]), np.array([0, 2, 1, 0, 3, 2]), 1)})
    samplers, channels = [], []
    if flakes:
     materials.append({'name': 'snow', 'emissiveFactor': [0.55, 0.6, 0.65], 'pbrMetallicRoughness': {'baseColorFactor': [1, 1, 1, 1], 'metallicFactor': 0, 'roughnessFactor': 0.9}})
     sv, sf = icosphere(flake_r); svn = sv / np.linalg.norm(sv, axis=1, keepdims=True)
     fm = add_mesh('Flake', sv, svn, None, sf.ravel(), len(materials) - 1)
     F = FPS * LOOP_S; times = acc(np.arange(F + 1, dtype=np.float32) / FPS, 5126, 'SCALAR', mm=True)
     for i, fl in enumerate(flakes):
        nodes.append({'name': f'flake{i:03d}', 'mesh': fm, 'translation': fl['pos'][0].tolist(), 'scale': [fl['size']] * 3})
        samplers.append({'input': times, 'output': acc(fl['pos'].astype(np.float32), 5126, 'VEC3'), 'interpolation': 'LINEAR'})
        channels.append({'sampler': len(samplers) - 1, 'target': {'node': len(nodes) - 1, 'path': 'translation'}})
        samplers.append({'input': times, 'output': acc((fl['vis'][:, None] * fl['size'] * np.ones(3)).astype(np.float32), 5126, 'VEC3'), 'interpolation': 'LINEAR'})
        channels.append({'sampler': len(samplers) - 1, 'target': {'node': len(nodes) - 1, 'path': 'scale'}})
    j = {'asset': {'version': '2.0', 'generator': 'build_character.py'}, 'scene': 0, 'scenes': [{'nodes': list(range(len(nodes)))}],
         'nodes': nodes, 'meshes': meshes, 'materials': materials, 'textures': textures, 'images': images,
         'samplers': [{'magFilter': 9729, 'minFilter': 9987, 'wrapS': 10497, 'wrapT': 10497}],
         'accessors': accs, 'bufferViews': views, 'buffers': [{'byteLength': 0}]}
    if channels: j['animations'] = [{'name': 'snow', 'samplers': samplers, 'channels': channels}]
    while len(blob) % 4: blob.append(0)
    j['buffers'][0]['byteLength'] = len(blob)
    js = json.dumps(j, separators=(',', ':')).encode(); js += b' ' * (-len(js) % 4)
    with open(out, 'wb') as fo:
        fo.write(struct.pack('<III', 0x46546C67, 2, 28 + len(js) + len(blob)))
        fo.write(struct.pack('<II', len(js), 0x4E4F534A)); fo.write(js); fo.write(struct.pack('<II', len(blob), 0x004E4942)); fo.write(blob)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('char'); ap.add_argument('out'); ap.add_argument('name')
    ap.add_argument('--height', type=float, default=0.22); ap.add_argument('--title', default='Merry Christmas')
    ap.add_argument('--snow', type=int, default=150); ap.add_argument('--yaw', type=float, default=0.0)
    ap.add_argument('--tex', type=int, default=2048)
    ap.add_argument('--plain', action='store_true', help='model only: no sign, no snow')
    a = ap.parse_args()
    P, N, UV, I, tex, fac = read_glb(a.char)
    if a.yaw:
        c, s = math.cos(math.radians(a.yaw)), math.sin(math.radians(a.yaw)); R = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]]); P = P @ R.T; N = N @ R.T
    lo, hi = P.min(0), P.max(0)
    k = a.height / (hi[1] - lo[1])
    P = (P - [(lo[0] + hi[0]) / 2, lo[1], (lo[2] + hi[2]) / 2]) * k
    lo, hi = P.min(0), P.max(0)
    tmp = tempfile.mkdtemp(); os.makedirs(os.path.join(tmp, '0'))
    def save(img, f, mode):
        if img is None: return
        img = img.convert(mode); img.thumbnail((a.tex, a.tex), Image.LANCZOS)
        img.save(os.path.join(tmp, '0', f), quality=90) if f.endswith('jpg') else img.save(os.path.join(tmp, '0', f), optimize=True)
    save(tex['base'], 'char_base.jpg', 'RGB'); save(tex['normal'], 'char_normal.png', 'RGB'); save(tex['mr'], 'char_mr.png', 'RGB')
    if a.plain:
        sign, flakes, width, a.snow = None, [], 0.0, 0
    else:
        sw, sh = title_png(a.title, os.path.join(tmp, '0', 'sign.png'))
        width = max(0.24, (hi[0] - lo[0]) * 1.15); height = width * sh / sw
        sign = (width, height, a.height + 0.03 + height / 2, 0.0)
        radius = max(0.2, width * 0.75); top = sign[2] + height / 2 + 0.06
        flakes = snow_paths(a.snow, radius, top)
    os.makedirs(a.out, exist_ok=True)
    ch = (P, N, UV, I, tex, fac)
    write_usdz(os.path.join(a.out, a.name + '.usdz'), a.name, ch, sign, flakes, 0.0035, tmp)
    write_glb(os.path.join(a.out, a.name + '.glb'), ch, sign, flakes, 0.0035, tmp)
    if sign: shutil.copy(os.path.join(tmp, '0', 'sign.png'), os.path.join(a.out, a.name + '-sign.png'))
    shutil.rmtree(tmp)
    print(a.name, f'character {a.height*100:.0f} cm, sign {width*100:.0f} cm wide, {a.snow} flakes, {LOOP_S}s loop')


if __name__ == '__main__':
    main()
