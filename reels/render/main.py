import sys, os, subprocess, math, json
import cv2, numpy as np
sys.path.insert(0, os.path.dirname(__file__))
from lib import *
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from clean import clean

A = 'assets/'
NFR = 1846
rng = np.random.default_rng(3)
YY, XX = np.mgrid[0:H, 0:W].astype(np.float32)

# ---------------- grade (talking head) ----------------
x = np.arange(256) / 255.0
s = x * x * (3 - 2 * x)
c = x * 0.72 + s * 0.28
c = np.clip((c - 0.012) / 0.985, 0, 1)
LUT_B = np.clip(c * 0.955 * 255, 0, 255).astype(np.uint8)
LUT_G = np.clip((c * 0.995 + 0.004) * 255, 0, 255).astype(np.uint8)
LUT_R = np.clip((c * 1.035 + 0.006) * 255, 0, 255).astype(np.uint8)
def grade(f):
    b, g, r = cv2.split(f)
    out = cv2.merge([cv2.LUT(b, LUT_B), cv2.LUT(g, LUT_G), cv2.LUT(r, LUT_R)])
    # gentle saturation trim to avoid neon greens
    hsv = cv2.cvtColor(out, cv2.COLOR_BGR2HSV).astype(np.float32)
    hsv[..., 1] *= 0.94
    return cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)

VIGN = None
def vignette():
    global VIGN
    if VIGN is None:
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        d = np.sqrt(((xx - W / 2) / (W * 0.75)) ** 2 + ((yy - H * 0.45) / (H * 0.7)) ** 2)
        VIGN = (1 - 0.28 * np.clip(d - 0.35, 0, 1) ** 1.5)[..., None].astype(np.float32)
    return VIGN
GRAIN = [cv2.GaussianBlur(rng.normal(0, 1, (H, W)).astype(np.float32), (0, 0), 0.7)[..., None] * 0.012 for _ in range(6)]

# ---------------- assets ----------------
def load_rgba(p):
    im = cv2.imread(p, cv2.IMREAD_UNCHANGED).astype(np.float32) / 255
    return im
SCREW = {n: load_rgba(A + f'{n}_hi.png') for n in ['black', 'yellow', 'silver']}
def _planks():
    cap = cv2.VideoCapture('src.mov'); cap.set(cv2.CAP_PROP_POS_FRAMES, 3); ok, f = cap.read()
    out = []
    for x0 in (826, 926):
        p = f[430:1900, x0:x0 + 68]
        p = cv2.rotate(p, cv2.ROTATE_90_CLOCKWISE).astype(np.float32) / 255
        out.append(p)
    return out
def proc_wood(h, seed, bright):
    r = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:W].astype(np.float32)
    warp = cv2.resize(r.normal(0, 1, (6, 12)).astype(np.float32), (W, h), interpolation=cv2.INTER_CUBIC) * 8
    warp += cv2.resize(r.normal(0, 1, (20, 40)).astype(np.float32), (W, h), interpolation=cv2.INTER_CUBIC) * 3
    yw = yy + warp
    per = 15 + 5 * np.sin(yw / 47.0)
    g = 0.5 + 0.5 * np.sin(yw * 2 * np.pi / per)
    g = g ** 8.0                          # thin dark late-wood lines
    fib = cv2.GaussianBlur(r.normal(0, 1, (h, W)).astype(np.float32), (0, 0), sigmaX=30, sigmaY=0.7)
    light = np.array([110, 168, 214], np.float32) / 255   # BGR pine
    dark = np.array([52, 96, 150], np.float32) / 255
    k = np.clip(g * 0.5 + 0.12 + fib * 0.08, 0, 1)[..., None]
    img = light * (1 - k) + dark * k
    img *= (1 + fib[..., None] * 0.07)
    # soft top light
    img *= (1.05 - 0.15 * (yy / h))[..., None]
    return np.clip(img * bright, 0, 1).astype(np.float32)
TEX = {k: cv2.imread(A + f'tex_{k}.png').astype(np.float32) / 255 for k in ['gypsum', 'paper', 'steel', 'wood']}

# --------------- source reader ----------------
class Src:
    def __init__(self, start=0):
        self.p = subprocess.Popen(['ffmpeg', '-v', 'error', '-ss', f'{start / 60:.4f}', '-i', 'src.mov', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-'], stdout=subprocess.PIPE)
        self.i = start - 1; self.cache = {}
    def get(self, n):
        n = max(0, min(NFR - 1, n))
        while self.i < n:
            buf = self.p.stdout.read(W * H * 3)
            if len(buf) < W * H * 3: break
            self.i += 1
            f = np.frombuffer(buf, np.uint8).reshape(H, W, 3)
            if self.i < 262 or self.i >= 1436:
                f, _ = clean(f)
                f = grade(f)
            self.cache[self.i] = f
            for k in list(self.cache):
                if k < self.i - 30: del self.cache[k]
        return self.cache.get(n, self.cache[max(self.cache)])
SRC = None
def src_frame(t):
    return SRC.get(int(round(t * FPS))).astype(np.float32) / 255

# ---------------- background ----------------
BG_CACHE = {}
def studio_bg(cx=540, cy=860, warm=0.0):
    k = (int(cx), int(cy), round(warm, 2))
    if k not in BG_CACHE:
        if len(BG_CACHE) > 60: BG_CACHE.clear()
        inner = bgr(52, 52, 56) * (1 - warm) + bgr(70, 62, 50) * warm
        BG_CACHE[k] = radial_bg(cx, cy, inner, bgr(10, 10, 12), 1250)
    return BG_CACHE[k].copy()

# ---------------- UI elements ----------------
def wordmark_small(dst, op):
    t = text_rgba((('AISULTAN ', 'w'), ('STROY', 'g')), 'black', 30, tracking=6)
    over_center(dst, t, W / 2, 120, op * 0.9)

def title_plate(dst, lt, line1, line2, out_t=None):
    """lt local time since plate start. line1 runs tuple, line2 str"""
    if lt < 0: return
    op = 1.0
    if out_t is not None and lt > out_t: op = 1 - clamp((lt - out_t) / 0.15)
    t1 = text_rgba(line1, 'black', 92, tracking=1)
    t2 = text_rgba((('— ' + line2, 'w85'),), 'semi', 46, tracking=5, upper=True)
    pw = max(t1.shape[1], t2.shape[1]) + 110
    ph = t1.shape[0] + t2.shape[0] + 70
    x0 = 70; y0 = 205
    p = ease_out_expo(lt / 0.45)
    wv = max(2, int(pw * p))
    panel = rounded_rect(pw, ph, 10, bgr(18, 18, 21), 0.78)[:, :wv]
    over(dst, panel, x0, y0, op)
    bar = np.zeros((ph, 8, 4), np.float32); bar[:, :, :3] = GOLD; bar[:, :, 3] = 1
    bh = int(ph * ease_out(lt / 0.3))
    if bh > 0: over(dst, bar[:bh], x0, y0, op)
    p1 = ease_out(clamp((lt - 0.12) / 0.4)); p2 = ease_out(clamp((lt - 0.22) / 0.4))
    over(dst, t1, x0 + 50, y0 + 26 + (1 - p1) * 30, op * p1)
    over(dst, t2, x0 + 54, y0 + 30 + t1.shape[0] + (1 - p2) * 30, op * p2)

def accent(dst, lt, lines, y=300, dur=None, big=False):
    """accent statement: gold tick + lines of white bold text on dark glass"""
    if lt < 0: return
    op = 1.0
    if dur is not None and lt > dur - 0.18: op = clamp((dur - lt) / 0.18)
    size = 64 if big else 54
    ts = [text_rgba(l, 'xbold', size, tracking=1, upper=True) for l in lines]
    tw = max(t.shape[1] for t in ts); th = sum(t.shape[0] for t in ts) + 8 * (len(ts) - 1)
    pw, ph = tw + 120, th + 64
    x0 = (W - pw) / 2
    p = ease_out_expo(lt / 0.5)
    panel = rounded_rect(pw, ph, 12, bgr(16, 16, 19), 0.72)
    over(dst, panel, x0, y + (1 - p) * 40, op * p)
    # gold line on top edge growing from centre
    gl = int((pw - 40) * ease_out(clamp((lt - 0.05) / 0.5)))
    if gl > 2:
        line = np.zeros((4, gl, 4), np.float32); line[:, :, :3] = GOLD; line[:, :, 3] = 1
        over(dst, line, (W - gl) / 2, y + (1 - p) * 40, op)
    yy = y + 32 + (1 - p) * 40
    for i, t in enumerate(ts):
        pi = ease_out(clamp((lt - 0.1 - 0.08 * i) / 0.4))
        over(dst, t, (W - t.shape[1]) / 2, yy + (1 - pi) * 24, op * pi)
        yy += t.shape[0] + 8

# ---------------- subtitles ----------------
SUBS = json.load(open('render/subs.json'))
def subtitles(dst, t, y=1500):
    for i, (a, b, runs) in enumerate(SUBS):
        if a - 0.02 <= t < b:
            lt = t - a + 0.02
            p = ease_out(lt / 0.12)
            op = p
            if t > b - 0.05: op *= clamp((b - t) / 0.05)
            tr = text_rgba(tuple((w, c) for w, c in runs), 'xbold', 74, tracking=1, upper=True)
            text_with_shadow(dst, tr, W / 2, y, op, scale=0.92 + 0.08 * p, sh_blur=10, sh_str=0.7, sh_dy=4)
            return

# ---------------- screw rendering ----------------
def draw_screw(dst, name, cx, cy, angle, scale, shadow=True, light=None, opacity=1.0, sh_off=(26, 42)):
    s = SCREW[name]
    lay = affine_rgba(s, angle, scale, cx, cy)
    if shadow:
        a = cv2.GaussianBlur(lay[:, :, 3], (0, 0), 22)
        M = np.float32([[1, 0, sh_off[0]], [0, 1, sh_off[1]]])
        a = cv2.warpAffine(a, M, (W, H))[..., None] * 0.75 * opacity
        dst *= (1 - a)
    rgb = lay[:, :, :3]
    al = lay[:, :, 3:4] * opacity
    if light is not None:
        # specular sweep band moving along the diagonal
        yy, xx = YY, XX
        d = (xx * 0.5 + yy * 0.866) - light
        band = np.exp(-(d / 70) ** 2)[..., None]
        lum = rgb.mean(axis=2, keepdims=True)
        rgb = np.clip(rgb + band * (0.25 + 0.6 * lum) * 0.55, 0, 1)
    dst *= (1 - al)
    dst += rgb * al
    return lay

def hero_shot(lt, dur, name, angle0, angle1, warm=0.0):
    p = lt / dur
    cx = 540 + lerp(-25, 25, ease_io(p)); cy = 1010
    bg = studio_bg(540 - lerp(-40, 40, ease_io(p)), 860, warm)
    # soft golden glow behind
    sc = {'black': 0.86, 'yellow': 0.86, 'silver': 1.22}[name] * lerp(1.0, 1.08, ease_io(p))
    ang = lerp(angle0, angle1, ease_io(p))
    light = lerp(-200, 2400, clamp((lt - 0.2) / 1.6))
    draw_screw(bg, name, cx, cy, ang, sc, light=light)
    return bg

def macro_shot(lt, dur, name, label_y=None):
    """extreme close-up travel along the thread"""
    p = lt / dur
    bg = studio_bg(540, 960, 0.25)
    s = SCREW[name]
    sc = {'yellow': 2.6, 'silver': 3.2, 'black': 2.6}[name]
    ang = lerp(-58, -52, p)
    h = s.shape[0] * sc
    # travel from tip region toward head
    off = lerp(0.22, -0.05, ease_io(p)) * h
    cx = 540 + off * math.sin(math.radians(-ang)) * 0
    cy = 960 + off
    lay = affine_rgba(s, ang, sc, 540 + lerp(30, -30, p), cy)
    a = cv2.GaussianBlur(lay[:, :, 3], (0, 0), 30)
    a = cv2.warpAffine(a, np.float32([[1, 0, 30], [0, 1, 50]]), (W, H))
    bg *= (1 - a[..., None] * 0.7)
    yy, xx = YY, XX
    d = (xx * 0.85 + yy * 0.5) - lerp(-300, 2200, clamp(p * 1.2))
    band = np.exp(-(d / 110) ** 2)[..., None]
    rgb = np.clip(lay[:, :, :3] + band * 0.35, 0, 1)
    al = lay[:, :, 3:4]
    bg = bg * (1 - al) + rgb * al
    # depth of field: blur top & bottom
    bl = cv2.GaussianBlur(bg, (0, 0), 9)
    m = np.clip((np.abs(np.arange(H) - 960) - 380) / 380, 0, 1).astype(np.float32)[:, None, None]
    return bg * (1 - m) + bl * m

# ---------------- cutaway (x-ray) material shots ----------------
def layer_tex(tex, h, w=W, xoff=0):
    t = tex
    if t.shape[1] < w + xoff:
        t = np.concatenate([t, t[:, ::-1]], axis=1)
    t = t[:, xoff:xoff + w]
    return cv2.resize(t, (w, h), interpolation=cv2.INTER_LINEAR)

MAT = {}
def material_stack(kind):
    if kind in MAT: return MAT[kind]
    layers = []   # (y0, img(h,W,3), is_xray_alpha)
    if kind == 'drywall':
        top = 880
        paper = TEX['paper']; gyp = TEX['gypsum']
        h_core = 150
        img = np.concatenate([layer_tex(paper, 8), layer_tex(gyp, h_core), layer_tex(paper, 8)], 0)
        img[0:2] *= 1.12; img = np.clip(img, 0, 1)
        layers.append((top, img))
        prof = layer_tex(TEX['steel'], 18) * 0.95
        prof[0:2] = np.clip(prof[0:2] * 1.3, 0, 1)
        layers.append((top + img.shape[0], prof))
        cavity_top = top + img.shape[0] + 18
    elif kind == 'wood':
        top = 860
        board = proc_wood(190, 11, 1.0)
        beam = proc_wood(420, 5, 0.86)
        layers.append((top, board))
        layers.append((top + 192, beam))
        cavity_top = top + 192 + 420
    elif kind == 'metal':
        top = 880
        st = TEX['steel']
        sheet = layer_tex(st, 16) * 1.05; sheet[0:3] = np.clip(sheet[0:3] * 1.3, 0, 1)
        purlin = layer_tex(st, 52, xoff=200) * 0.72
        purlin[0:2] = np.clip(purlin[0:2] * 1.4, 0, 1)
        layers.append((top, sheet))
        layers.append((top + 16, purlin))
        cavity_top = top + 68
    MAT[kind] = (layers, cavity_top)
    return MAT[kind]

def cutaway_shot(lt, dur, kind, name, t_drive0, t_drive1, length_px):
    """screw vertical, tip down, driving into material section."""
    p = lt / dur
    layers, cav = material_stack(kind)
    top = layers[0][0]
    bg = studio_bg(540, 640, 0.15)
    # darker cavity below material
    bg[cav:] *= 0.55
    # screw position: tip at surface -> head flush
    s = SCREW[name]
    sc = length_px / s.shape[0]
    pd = ease_out(clamp((lt - t_drive0) / (t_drive1 - t_drive0)))
    # slight overshoot settle
    head_y = lerp(top - length_px + 18, top - (6 if name != 'silver' else 2), pd)
    cy = head_y + length_px / 2
    jitter = 0
    driving = t_drive0 < lt < t_drive1
    if driving:
        jitter = math.sin(lt * 190) * 1.6
    lay = affine_rgba(s, 180 if False else 0, sc, 540 + jitter, cy)
    # screw photo has head at top, tip at bottom already
    # motion blur while driving
    if driving:
        vel = (length_px / (t_drive1 - t_drive0)) * 3 * (1 - pd) / FPS
        lay = vblur(lay, min(30, vel))
    # draw shadow onto background behind (soft, to the right)
    a = cv2.GaussianBlur(lay[:, :, 3], (0, 0), 18)
    a = np.roll(np.roll(a, 30, 1), 18, 0)[..., None] * 0.55
    bg *= (1 - a)
    al = lay[:, :, 3:4]
    bg = bg * (1 - al) + lay[:, :, :3] * al
    # materials with x-ray transparency where the screw is
    for y0, img in layers:
        h = img.shape[0]
        seg = bg[y0:y0 + h]
        alay = al[y0:y0 + h]
        xr = 1 - 0.62 * alay      # material opacity where screw is
        seg[:] = seg * (1 - xr) + img[:seg.shape[0]] * xr
        # thin bright edge on top of each layer & dark bottom edge
        bg[y0:y0 + 1] = np.clip(bg[y0:y0 + 1] * 1.25 + 0.04, 0, 1)
        bg[min(H - 1, y0 + h - 1)] *= 0.6
    # outline of screw inside material (gold x-ray edge)
    inside = np.zeros((H, W), np.float32)
    ytop = layers[0][0]; ybot = layers[-1][0] + layers[-1][1].shape[0]
    inside[ytop:ybot] = 1
    edge = cv2.morphologyEx((lay[:, :, 3] > 0.5).astype(np.uint8), cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8)).astype(np.float32)
    edge = cv2.GaussianBlur(edge, (0, 0), 0.8) * inside
    e = (edge * 0.85)[..., None]
    bg = bg * (1 - e) + GOLD * e
    # dimple / contact shadow at entry
    if pd > 0.6:
        k = clamp((pd - 0.6) / 0.4)
        yy, xx = np.mgrid[top - 30:top + 30, 300:780].astype(np.float32)
        hw = {'black': 70, 'yellow': 70, 'silver': 115}[name]
        dmp = np.exp(-((xx - 540) / hw) ** 6 - ((yy - top) / 9) ** 2) * 0.35 * k
        bg[top - 30:top + 30, 300:780] *= (1 - dmp[..., None])
    if kind == 'metal':
        bg = metal_ribs(bg, top)
    # camera push
    zs = lerp(1.0, 1.08, ease_io(p))
    bg = zoom(bg, zs, 540, top)
    return bg

RIBS = None
def metal_ribs(bg, top):
    global RIBS
    if RIBS is None:
        # trapezoid profile: valleys at screw x=540, ribs rising 90px
        m = np.zeros((H, W), np.uint8)
        pitch, hr, wt, wb = 360, 95, 120, 200
        pts = []
        for c in range(-2, 4):
            xc = 540 + pitch / 2 + c * pitch   # rib centres between valleys
            poly = np.array([[xc - wb / 2, top + 2], [xc - wt / 2, top - hr], [xc + wt / 2, top - hr], [xc + wb / 2, top + 2]], np.int32)
            cv2.polylines(m, [poly], False, 255, 16, cv2.LINE_AA)
        a = m.astype(np.float32) / 255
        tex = cv2.resize(TEX['steel'], (W, H))
        # lighting: upper faces brighter
        RIBS = (a, tex * 1.08)
    a, tex = RIBS
    bg = bg * (1 - a[..., None]) + tex * a[..., None]
    return bg

# ---------------- teaser + lineup ----------------
def lineup(dst, cx, cy, scale, opacity=1.0, labels=None, lt=0, spacing=230):
    order = ['black', 'yellow', 'silver']
    for i, n in enumerate(order):
        s = SCREW[n]
        sc = scale
        x = cx + (i - 1) * spacing
        # align heads on same top line
        top = cy - SCREW['black'].shape[0] * sc / 2
        yc = top + s.shape[0] * sc / 2
        pi = ease_out(clamp((lt - i * 0.08) / 0.5)) if labels is not None else 1
        draw_screw(dst, n, x, yc + (1 - pi) * 60, 0, sc, shadow=True, opacity=opacity * pi, sh_off=(14, 22))
        if labels:
            t = text_rgba(((labels[i], 'w85'),), 'bold', 31, tracking=3, upper=True)
            col = text_rgba(((['ҚАРА', 'САРЫ', 'КҮМІС'][i], 'g'),), 'black', 44, tracking=2)
            pl = ease_out(clamp((lt - 0.3 - i * 0.08) / 0.4))
            over_center(dst, col, x, top + SCREW['black'].shape[0] * sc + 70 + (1 - pl) * 20, opacity * pl)
            over_center(dst, t, x, top + SCREW['black'].shape[0] * sc + 125 + (1 - pl) * 20, opacity * pl)

def summary_shot(lt, dur):
    bg = studio_bg(540, 900, 0.2)
    p = lt / dur
    t = text_rgba((('САМОРЕЗДІҢ ', 'w'), ('3 ТҮРІ', 'g')), 'black', 92, tracking=1)
    pt = ease_out(clamp(lt / 0.5))
    over_center(bg, t, W / 2, 330 + (1 - pt) * 30, pt)
    ln = np.zeros((4, 160, 4), np.float32); ln[:, :, :3] = GOLD; ln[:, :, 3] = 1
    over_center(bg, ln, W / 2, 410, pt)
    lineup(bg, 540, 900, 0.62 * lerp(1, 1.04, p), labels=['гипсокартон', 'ағаш', 'металл'], lt=lt, spacing=320)
    return bg

# ---- three screws hovering above the open palms (hook) ----
def _hand_track():
    raw = json.load(open('render/hands.json'))
    n = len(raw); xs = np.full(n, np.nan); ys = np.full(n, np.nan)
    for i, r in enumerate(raw):
        if r: xs[i] = (r['lx'] + r['rx']) / 2; ys[i] = r['top']
    idx = np.arange(n); ok = ~np.isnan(xs)
    xs = np.interp(idx, idx[ok], xs[ok]); ys = np.interp(idx, idx[ok], ys[ok])
    k = np.exp(-0.5 * (np.arange(-12, 13) / 5.0) ** 2); k /= k.sum()
    xs = np.convolve(np.pad(xs, 12, mode='edge'), k, 'valid'); ys = np.convolve(np.pad(ys, 12, mode='edge'), k, 'valid')
    return xs, ys
HX, HY = _hand_track()
PALM = {}
def _palm_sprite(name, sc=0.24):
    if name in PALM: return PALM[name]
    s = cv2.resize(SCREW[name], None, fx=sc, fy=sc, interpolation=cv2.INTER_AREA)
    gain = {'black': 1.25, 'yellow': 1.55, 'silver': 1.6}[name]
    s[:, :, :3] = np.clip((s[:, :, :3] ** 0.85) * gain, 0, 1)
    pad = 40
    s = cv2.copyMakeBorder(s, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=(0, 0, 0, 0))
    a = s[:, :, 3]
    # warm halo so the dark screw separates from the dark sweater
    halo = cv2.GaussianBlur(cv2.dilate(a, np.ones((9, 9), np.uint8)), (0, 0), 14) * 0.5
    rim = np.clip(cv2.dilate(a, np.ones((3, 3), np.uint8)) - a, 0, 1) * 0.7
    out = np.zeros_like(s)
    base_a = np.clip(halo + rim, 0, 1)
    col = (GOLD[None, None, :] * halo[..., None] + WHITE[None, None, :] * rim[..., None]) / np.maximum(base_a[..., None], 1e-4)
    out[:, :, :3] = col * (1 - a[..., None]) + s[:, :, :3] * a[..., None]
    out[:, :, 3] = np.clip(base_a * (1 - a) + a, 0, 1)
    PALM[name] = out
    return out

def palm_screws(dst, t, t_in=0.34, t_out=1.48):
    if t < t_in - 0.05 or t > t_out + 0.3: return
    n = int(round(t * FPS)); n = min(n, len(HX) - 1)
    cx = HX[n]
    bottom = min(HY[n] + 22, 1425)
    for i, name in enumerate(['black', 'yellow', 'silver']):
        sp = _palm_sprite(name)
        pin = ease_out(clamp((t - t_in - i * 0.06) / 0.35))
        pout = ease_in(clamp((t - t_out - (2 - i) * 0.04) / 0.22))
        op = pin * (1 - pout)
        if op <= 0.002: continue
        bob = math.sin(t * 4.2 + i * 1.7) * 5
        x = cx + (i - 1) * 100
        # align tips on one line just above the palms
        y = bottom - (sp.shape[0] - 80) / 2 - 40 + (1 - pin) * 60 + pout * 50 + bob
        sc = lerp(0.82, 1.0, pin) * lerp(1.0, 0.9, pout)
        # soft contact shadow on the sweater/hands
        over_center(dst, sp, x, y, op, scale=sc)

def teaser_card(dst, lt, dur):
    if lt < 0 or lt > dur: return
    op = ease_out(lt / 0.2) * clamp((dur - lt) / 0.2)
    cw, ch = 330, 420
    x0, y0 = W - cw - 50, 210
    yoff = (1 - ease_out(lt / 0.3)) * 30
    card = rounded_rect(cw, ch, 18, bgr(20, 20, 23), 0.86)
    over(dst, card, x0, y0 + yoff, op)
    gl = np.zeros((3, cw - 60, 4), np.float32); gl[:, :, :3] = GOLD; gl[:, :, 3] = 1
    over(dst, gl, x0 + 30, y0 + yoff + 16, op)
    sub = np.zeros((ch, cw, 3), np.float32)
    sub[:] = 0
    # draw screws into a temporary canvas region
    tmp = dst[int(y0 + yoff):int(y0 + yoff) + ch, x0:x0 + cw].copy()
    canvas = np.zeros((H, W, 3), np.float32)
    canvas[int(y0 + yoff):int(y0 + yoff) + ch, x0:x0 + cw] = tmp
    for i, n in enumerate(['black', 'yellow', 'silver']):
        s = SCREW[n]; sc = 0.28
        top = y0 + yoff + 45
        draw_screw(canvas, n, x0 + 75 + i * 90, top + s.shape[0] * sc / 2, 0, sc, shadow=False)
    region = canvas[int(y0 + yoff):int(y0 + yoff) + ch, x0:x0 + cw]
    d = dst[int(y0 + yoff):int(y0 + yoff) + ch, x0:x0 + cw]
    d[:] = d * (1 - op) + region * op

# ---------------- end card ----------------
WA = None
def whatsapp_icon(size=64):
    from PIL import Image, ImageDraw
    S = size * 4
    im = Image.new('L', (S, S), 0); d = ImageDraw.Draw(im)
    lw = int(S * 0.075)
    d.ellipse([lw, lw, S - lw * 1, S - lw * 1], outline=255, width=lw)
    # tail bottom-left
    d.polygon([(int(S * 0.08), int(S * 0.98)), (int(S * 0.15), int(S * 0.66)), (int(S * 0.36), int(S * 0.86))], fill=255)
    # handset
    hs = Image.new('L', (S, S), 0); dh = ImageDraw.Draw(hs)
    dh.rounded_rectangle([int(S * 0.43), int(S * 0.22), int(S * 0.57), int(S * 0.78)], radius=int(S * 0.06), fill=255)
    dh.ellipse([int(S * 0.36), int(S * 0.18), int(S * 0.64), int(S * 0.38)], fill=255)
    dh.ellipse([int(S * 0.36), int(S * 0.62), int(S * 0.64), int(S * 0.82)], fill=255)
    hs = hs.rotate(42, resample=Image.BICUBIC, center=(S / 2, S / 2))
    im = Image.fromarray(np.maximum(np.asarray(im), np.asarray(hs)))
    a = np.asarray(im.resize((size, size), Image.LANCZOS)).astype(np.float32) / 255
    out = np.zeros((size, size, 4), np.float32); out[:, :, :3] = GOLD; out[:, :, 3] = a
    return out

def end_card(dst, lt):
    global WA
    if WA is None: WA = whatsapp_icon(60)
    if lt < 0: return dst
    p = ease_io(clamp(lt / 0.6))
    bl = cv2.GaussianBlur(dst, (0, 0), 1 + 22 * p)
    dst = bl * (1 - 0.62 * p) + GRAPHITE * 0.62 * p
    w1 = text_rgba((('AISULTAN', 'w'),), 'black', 128, tracking=10)
    w2 = text_rgba((('STROY', 'g'),), 'black', 128, tracking=26)
    sub = text_rgba((('Құрылыс материалдары  ·  Алматы', 'w85'),), 'semi', 42, tracking=2)
    wa_t = text_rgba((('WhatsApp арқылы жазыңыз', 'w'),), 'bold', 40, tracking=1)
    p1 = ease_out(clamp((lt - 0.15) / 0.7)); p2 = ease_out(clamp((lt - 0.3) / 0.7))
    p3 = ease_out(clamp((lt - 0.5) / 0.6)); p4 = ease_out(clamp((lt - 0.7) / 0.6))
    cy = 760
    # letter-spacing "settle" (subtle scale)
    over_center(dst, w1, W / 2, cy + (1 - p1) * 24, p1, scale=lerp(1.04, 1.0, p1))
    over_center(dst, w2, W / 2, cy + 130 + (1 - p2) * 24, p2, scale=lerp(1.04, 1.0, p2))
    ln_w = int(220 * p3)
    if ln_w > 2:
        ln = np.zeros((4, ln_w, 4), np.float32); ln[:, :, :3] = GOLD; ln[:, :, 3] = 1
        over_center(dst, ln, W / 2, cy + 235, 1)
    over_center(dst, sub, W / 2, cy + 300 + (1 - p3) * 16, p3)
    # whatsapp row
    rw = WA.shape[1] + 20 + wa_t.shape[1]
    x0 = (W - rw) / 2; yy = cy + 400 + (1 - p4) * 16
    pill = rounded_rect(rw + 70, 96, 48, bgr(255, 255, 255), 0.08)
    over(dst, pill, x0 - 35, yy - 48, p4)
    over(dst, WA, x0, yy - WA.shape[0] / 2, p4)
    over(dst, wa_t, x0 + WA.shape[1] + 20, yy - wa_t.shape[0] / 2, p4)
    return dst

# ---------------- timeline ----------------
T_HOOK_END = 4.0
SEG = [  # (start, end, kind, params)
    (0.0, 4.0, 'hook', None),
    (4.0, 6.0, 'hero', dict(name='black', a0=-30, a1=-22)),
    (6.0, 8.05, 'cut', dict(kind='drywall', name='black', d0=0.25, d1=1.45, L=560)),
    (8.05, 10.0, 'hero', dict(name='yellow', a0=24, a1=31, warm=0.35)),
    (10.0, 12.1, 'cut', dict(kind='wood', name='yellow', d0=0.15, d1=1.35, L=560)),
    (12.1, 15.0, 'macro', dict(name='yellow')),
    (15.0, 17.6, 'hero', dict(name='silver', a0=-24, a1=-16)),
    (17.6, 20.0, 'cut', dict(kind='metal', name='silver', d0=0.2, d1=1.1, L=470)),
    (20.0, 22.6, 'macro', dict(name='silver')),
    (22.6, 24.033, 'summary', None),
    (24.033, 30.767, 'outro', None),
]
TRANS = {4.0: 'whip', 6.0: 'slide', 8.05: 'whip', 10.0: 'zoom', 12.1: 'slide', 15.0: 'whip', 17.6: 'zoom', 20.0: 'slide', 22.6: 'zoom', 24.033: 'whip'}
TD = 0.2  # transition duration

def seg_index(t):
    for i, (a, b, k, prm) in enumerate(SEG):
        if a <= t < b: return i
    return len(SEG) - 1

def render_seg(i, t):
    a, b, kind, prm = SEG[i]
    lt = t - a; dur = b - a
    if kind == 'hook':
        f = src_frame(min(t, 4.2))
        palm_screws(f, t)
        # zoom-in 100->115 then punch-in on "қателесесің" (3.24)
        zs = lerp(1.0, 1.15, ease_io(clamp(t / 3.15)))
        dx = dy = 0
        if t >= 3.20:
            k = t - 3.20
            zs = 1.15 + 0.12 * ease_out_expo(k / 0.08)
            amp = 14 * math.exp(-k * 9)
            dx = amp * math.sin(k * 75); dy = amp * 0.7 * math.cos(k * 61)
        f = zoom(f, zs, 540, 800, dx, dy)
        if 3.2 <= t < 3.3:
            f = zoom_blur(f, 0.05 * (1 - (t - 3.2) / 0.1), 540, 800, n=5)
        return f
    if kind == 'hero':
        f = hero_shot(lt, dur, prm['name'], prm['a0'], prm['a1'], prm.get('warm', 0))
        L1 = {'black': (('ҚАРА ', 'g'), ('САМОРЕЗ', 'w')), 'yellow': (('САРЫ ', 'g'), ('САМОРЕЗ', 'w')), 'silver': (('КҮМІС ', 'g'), ('САМОРЕЗ', 'w'))}[prm['name']]
        L2 = {'black': 'гипсокартонға', 'yellow': 'ағашқа', 'silver': 'металға'}[prm['name']]
        title_plate(f, lt - 0.15, L1, L2, out_t=dur - 0.15 - 0.22)
        wordmark_small(f, clamp(lt / 0.3))
        return f
    if kind == 'cut':
        f = cutaway_shot(lt, dur, prm['kind'], prm['name'], prm['d0'], prm['d1'], prm['L'])
        if prm['kind'] == 'wood':
            accent(f, t - 10.42, [(('АҒАШТЫ ', 'g'), ('МЫҚТАП ҰСТАЙДЫ', 'w'))], y=270, dur=12.1 - 10.42)
        if prm['kind'] == 'metal':
            accent(f, t - 18.2, [(('ЖАЛПАҚ БАСЫ', 'g'),), (('МАТЕРИАЛДЫ ҚЫСЫП ҰСТАЙДЫ', 'w'),)], y=250, dur=20.0 - 18.2)
        if prm['kind'] == 'drywall':
            tag = text_rgba((('ГИПСОКАРТОН', 'w85'),), 'semi', 34, tracking=8)
            over(f, tag, 70, 1110, clamp((lt - 0.3) / 0.4))
            tag2 = text_rgba((('МЕТАЛЛ ПРОФИЛЬ', 'w70'),), 'semi', 28, tracking=6)
            over(f, tag2, 70, 1165, clamp((lt - 0.45) / 0.4))
        wordmark_small(f, 1)
        return f
    if kind == 'macro':
        f = macro_shot(lt, dur, prm['name'])
        if prm['name'] == 'yellow':
            accent(f, t - 12.4, [(('ТОТ БАСУДАН', 'g'),), (('ҚОРҒАЙДЫ', 'w'),)], y=300, dur=15.0 - 12.4, big=True)
        else:
            accent(f, t - 20.72, [(('МЫРЫШ ЖАБЫНЫ', 'g'),), (('КОРРОЗИЯДАН ҚОРҒАЙДЫ', 'w'),)], y=300, dur=22.6 - 20.72, big=True)
        wordmark_small(f, 1)
        return f
    if kind == 'summary':
        return summary_shot(lt, dur)
    if kind == 'outro':
        f = src_frame(t)
        zs = lerp(1.0, 1.08, ease_io(clamp(lt / dur)))
        f = zoom(f, zs, 540, 760)
        if t >= 28.75:
            f = end_card(f, t - 28.75)
        return f

def transition(kind, A, B, p):
    """p 0..1 across the transition"""
    if kind == 'whip':
        e = ease_io(p)
        off = int(e * W)
        speed = math.sin(math.pi * p)
        out = np.empty_like(A)
        out[:, :W - off] = A[:, off:]
        out[:, W - off:] = B[:, :off]
        return hblur(out, 6 + 160 * speed)
    if kind == 'slide':
        e = ease_io(p)
        off = int(e * H)
        speed = math.sin(math.pi * p)
        out = np.empty_like(A)
        out[:H - off] = A[off:]
        out[H - off:] = B[:off]
        return vblur(out, 6 + 220 * speed)
    if kind == 'zoom':
        if p < 0.5:
            q = p / 0.5
            return zoom_blur(zoom(A, 1 + 0.35 * ease_in(q)), 0.25 * q)
        q = (p - 0.5) / 0.5
        return zoom_blur(zoom(B, 1.35 - 0.35 * ease_out(q)), 0.25 * (1 - q))

def frame(n):
    t = n / FPS
    i = seg_index(t)
    a = SEG[i][0]; b = SEG[i][1]
    f = None
    # inside a transition window?
    for T, kind in TRANS.items():
        if T - TD / 2 <= t < T + TD / 2:
            j = seg_index(T)
            A = render_seg(j - 1, t)
            B = render_seg(j, t)
            f = transition(kind, A, B, (t - (T - TD / 2)) / TD)
            break
    if f is None:
        f = render_seg(i, t)
    subtitles(f, t)
    f = f * vignette() + GRAIN[n % 6]
    return np.clip(f * 255, 0, 255).astype(np.uint8)

if __name__ == '__main__':
    SRC = Src()
    mode = sys.argv[1]
    if mode == 'stills':
        ts = [float(x) for x in sys.argv[2:]]
        for t in ts:
            SRC = Src()
            img = frame(int(round(t * FPS)))
            cv2.imwrite(f'frames/st_{t:05.2f}.png', img)
    elif mode == 'video':
        out = sys.argv[2]
        n0 = int(sys.argv[3]) if len(sys.argv) > 3 else 0
        n1 = int(sys.argv[4]) if len(sys.argv) > 4 else NFR
        SRC = Src(max(0, n0 - 20))
        enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{W}x{H}', '-r', '60', '-i', '-',
                                '-c:v', 'libx264', '-preset', 'medium', '-crf', '12', '-pix_fmt', 'yuv420p', out], stdin=subprocess.PIPE)
        import time; t0 = time.time()
        for n in range(n0, n1):
            enc.stdin.write(frame(n).tobytes())
            if n % 60 == 0: print(n, f'{time.time() - t0:.0f}s', flush=True)
        enc.stdin.close(); enc.wait()
