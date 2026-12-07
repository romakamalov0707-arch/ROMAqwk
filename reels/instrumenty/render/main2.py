import sys, os, subprocess, math, json
import cv2, numpy as np
sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from lib import *
from clean import clean

SRCF = 'v2/src2.mov'
SRC_LAST = 1250            # last content frame in source (20.83 s)
DUR = 22.35                # content + held end card
NFR = int(round(DUR * FPS))
rng = np.random.default_rng(5)

# ---------------- grade ----------------
x = np.arange(256) / 255.0
s = x * x * (3 - 2 * x)
c = np.clip((x * 0.7 + s * 0.3 - 0.012) / 0.985, 0, 1)
LUT_B = np.clip(c * 0.94 * 255, 0, 255).astype(np.uint8)
LUT_G = np.clip((c * 0.99 + 0.004) * 255, 0, 255).astype(np.uint8)
LUT_R = np.clip((c * 1.04 + 0.008) * 255, 0, 255).astype(np.uint8)
def grade(f):
    b, g, r = cv2.split(f)
    out = cv2.merge([cv2.LUT(b, LUT_B), cv2.LUT(g, LUT_G), cv2.LUT(r, LUT_R)])
    hsv = cv2.cvtColor(out, cv2.COLOR_BGR2HSV).astype(np.float32)
    hsv[..., 1] *= 0.9          # tame the shop's saturated reds/blues
    hsv[..., 2] = np.minimum(hsv[..., 2], 247)   # no clipped highlights
    return cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)

yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
d = np.sqrt(((xx - W / 2) / (W * 0.75)) ** 2 + ((yy - H * 0.45) / (H * 0.7)) ** 2)
VIGN = (1 - 0.3 * np.clip(d - 0.35, 0, 1) ** 1.5)[..., None].astype(np.float32)
GRAIN = [cv2.GaussianBlur(rng.normal(0, 1, (H, W)).astype(np.float32), (0, 0), 0.7)[..., None] * 0.012 for _ in range(6)]

class Src:
    def __init__(self, start=1):
        start = max(1, min(start, SRC_LAST - 40))
        self.p = subprocess.Popen(['ffmpeg', '-v', 'error', '-ss', f'{start / 60:.4f}', '-i', SRCF,
                                   '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-'], stdout=subprocess.PIPE)
        self.i = start - 1; self.cache = {}
    def get(self, n):
        n = max(1, min(SRC_LAST, n))
        while self.i < n:
            buf = self.p.stdout.read(W * H * 3)
            if len(buf) < W * H * 3: break
            self.i += 1
            f = np.frombuffer(buf, np.uint8).reshape(H, W, 3)
            f, _ = clean(f)
            self.cache[self.i] = grade(f)
            for k in list(self.cache):
                if k < self.i - 40: del self.cache[k]
        if n in self.cache: return self.cache[n]
        return self.cache[max(k for k in self.cache if k <= n)] if any(k <= n for k in self.cache) else self.cache[min(self.cache)]
SRC = None
def src(t):
    return SRC.get(int(round(t * FPS)) + 1).astype(np.float32) / 255

# ---------------- shots / timing ----------------
CUTS = [3.6, 317 / 60, 604 / 60, 839 / 60, 1093 / 60]          # hard cuts in the source
SHOTS = [0.0] + CUTS + [DUR]
TRANS = {317 / 60: 'whip', 604 / 60: 'whip', 839 / 60: 'zoom', 1093 / 60: 'whip'}   # 3.6 already has a zoom move in source
TD = 0.2
PUNCH = [6.85, 7.95, 12.35, 16.1]                # punch-ins inside long takes

def shot_of(t):
    for i in range(len(SHOTS) - 1):
        if SHOTS[i] <= t < SHOTS[i + 1]: return i
    return len(SHOTS) - 2

def cam(t, i):
    """camera scale for shot i at time t (slow push + punch-ins + hook)."""
    a, b = SHOTS[i], SHOTS[i + 1]
    if i == 0:   # hook
        zs = lerp(1.0, 1.15, ease_io(clamp(t / 2.7)))
        if t >= 2.76:
            zs = 1.15 + 0.1 * ease_out_expo((t - 2.76) / 0.08)
        return zs
    zs = lerp(1.0, 1.08, ease_io(clamp((t - a) / max(0.5, b - a))))
    k = sum(1 for p in PUNCH if a < p <= t)
    for p in PUNCH:
        if a < p <= t and t - p < 0.07:   # snap in
            pass
    return zs * (1.11 if k % 2 == 1 else 1.0)

def shot_frame(t, i, clamp_t=True):
    a, b = SHOTS[i], SHOTS[i + 1]
    tt = min(max(t, a), b - 1 / FPS) if clamp_t else t
    tt = min(tt, SRC_LAST / FPS)
    f = src(tt)
    zs = cam(tt if t <= b else t, i)
    dx = dy = 0
    ay = 760
    if i == 0 and t >= 2.76:
        k = t - 2.76; amp = 13 * math.exp(-k * 9)
        dx = amp * math.sin(k * 75); dy = amp * 0.7 * math.cos(k * 61)
    f = zoom(f, zs, 540, ay, dx, dy)
    # short zoom-blur on punch-ins
    for p in PUNCH + [2.76]:
        if p <= t < p + 0.08 and a <= p < b:
            f = zoom_blur(f, 0.05 * (1 - (t - p) / 0.08), 540, ay, n=5)
    return f

def transition(kind, A, B, p):
    if kind == 'whip':
        e = ease_io(p); off = int(e * W); sp = math.sin(math.pi * p)
        out = np.empty_like(A); out[:, :W - off] = A[:, off:]; out[:, W - off:] = B[:, :off]
        return hblur(out, 6 + 160 * sp)
    if kind == 'zoom':
        if p < 0.5:
            q = p / 0.5; return zoom_blur(zoom(A, 1 + 0.35 * ease_in(q)), 0.25 * q)
        q = (p - 0.5) / 0.5; return zoom_blur(zoom(B, 1.35 - 0.35 * ease_out(q)), 0.25 * (1 - q))

# ---------------- graphics ----------------
def wordmark_small(dst, op):
    t = text_rgba((('AISULTAN ', 'w'), ('STROY', 'g')), 'black', 30, tracking=6)
    over_center(dst, t, W / 2, 120, op * 0.9)

def hook_title(dst, t):
    if t > 3.55: return
    op = ease_out(clamp((t - 0.15) / 0.4)) * clamp((3.55 - t) / 0.15)
    l1 = text_rgba((('ҮЙДЕ БОЛУ КЕРЕК', 'w'),), 'black', 64, tracking=2)
    l2 = text_rgba((('6 ИНСТРУМЕНТ', 'g'),), 'black', 96, tracking=3)
    p1 = ease_out(clamp((t - 0.15) / 0.45)); p2 = ease_out(clamp((t - 0.3) / 0.45))
    dst[:560] *= (1 - TOPGRAD * op)
    text_with_shadow(dst, l1, W / 2, 250 + (1 - p1) * 24, op * p1, sh_blur=14, sh_str=0.75, sh_dy=5)
    text_with_shadow(dst, l2, W / 2, 345 + (1 - p2) * 24, op * p2, sh_blur=16, sh_str=0.75, sh_dy=6)

TOPGRAD = (0.5 * (1 - np.linspace(0, 1, 560)) ** 1.5)[:, None, None].astype(np.float32)
TAGS = [(4.32, 5.25, 1, 'БАЛҒА'), (5.45, 6.85, 2, 'ПЛОСКОГУБЦЫ'), (6.85, 7.95, 3, 'МЕТР'),
        (7.95, 10.0, 4, 'РАЗВОДНОЙ КЛЮЧ'), (10.15, 12.35, 5, 'ОТВЁРТКА'), (12.35, 13.92, 6, 'СТРОИТЕЛЬНЫЙ НОЖ')]
def tool_tag(dst, t):
    for a, b, k, name in TAGS:
        if a - 0.02 <= t < b:
            lt = t - a
            op = clamp((b - t) / 0.12)
            num = text_rgba(((f'{k:02d}', 'g'),), 'black', 76, tracking=1)
            tot = text_rgba((('/ 06', 'w70'),), 'semi', 30, tracking=3)
            nm = text_rgba(((name, 'w'),), 'black', 58, tracking=2)
            pw = num.shape[1] + nm.shape[1] + 110
            ph = 132
            x0, y0 = 60, 205
            p = ease_out_expo(lt / 0.4)
            wv = max(2, int(pw * p))
            over(dst, rounded_rect(pw, ph, 10, bgr(18, 18, 21), 0.8)[:, :wv], x0, y0, op)
            bar = np.zeros((ph, 7, 4), np.float32); bar[:, :, :3] = GOLD; bar[:, :, 3] = 1
            bh = int(ph * ease_out(lt / 0.25))
            if bh > 0: over(dst, bar[:bh], x0, y0, op)
            p1 = ease_out(clamp((lt - 0.08) / 0.35)); p2 = ease_out(clamp((lt - 0.16) / 0.35))
            over(dst, num, x0 + 34, y0 + 14 + (1 - p1) * 20, op * p1)
            over(dst, tot, x0 + 40, y0 + 88 + (1 - p1) * 20, op * p1)
            sep = np.zeros((ph - 44, 2, 4), np.float32); sep[:, :, :3] = 1; sep[:, :, 3] = 0.25
            over(dst, sep, x0 + 34 + num.shape[1] + 18, y0 + 22, op * p1)
            over(dst, nm, x0 + 34 + num.shape[1] + 42, y0 + (ph - nm.shape[0]) / 2 + (1 - p2) * 20, op * p2)
            # progress bar 6 segments under plate
            for j in range(6):
                seg = np.zeros((5, (pw - 50) // 6 - 6, 4), np.float32)
                seg[:, :, :3] = GOLD if j < k else WHITE
                seg[:, :, 3] = 1 if j < k else 0.25
                if j == k - 1: seg[:, :int(seg.shape[1] * ease_out(lt / 0.5)), 3] = 1; seg[:, int(seg.shape[1] * ease_out(lt / 0.5)):, :3] = WHITE; seg[:, int(seg.shape[1] * ease_out(lt / 0.5)):, 3] = 0.25
                over(dst, seg, x0 + j * ((pw - 50) // 6), y0 + ph + 14, op * p)
            return

def tick_icon(size=34):
    from PIL import Image, ImageDraw
    S = size * 4
    im = Image.new('L', (S, S), 0); d = ImageDraw.Draw(im)
    d.line([(S * 0.18, S * 0.55), (S * 0.42, S * 0.78), (S * 0.84, S * 0.26)], fill=255, width=int(S * 0.13), joint='curve')
    a = np.asarray(im.resize((size, size), Image.LANCZOS)).astype(np.float32) / 255
    o = np.zeros((size, size, 4), np.float32); o[:, :, :3] = GOLD; o[:, :, 3] = a
    return o
TICK = tick_icon()
ITEMS = ['Балға', 'Плоскогубцы', 'Метр', 'Разводной ключ', 'Отвёртка', 'Строительный нож']
def checklist(dst, t, t0=14.05, t_price=15.34, t_end=18.1):
    if t < t0 or t > t_end: return
    lt = t - t0
    op = clamp((t_end - t) / 0.18)
    pw, ph = 940, 470
    x0 = (W - pw) / 2; y0 = 800
    p = ease_out_expo(lt / 0.45)
    over(dst, rounded_rect(pw, ph, 16, bgr(16, 16, 19), 0.8), x0, y0 + (1 - p) * 40, op * p)
    gl = int((pw - 60) * ease_out(clamp((lt - 0.05) / 0.5)))
    if gl > 2:
        line = np.zeros((4, gl, 4), np.float32); line[:, :, :3] = GOLD; line[:, :, 3] = 1
        over(dst, line, (W - gl) / 2, y0 + (1 - p) * 40, op)
    hd = text_rgba((('6 ИНСТРУМЕНТ', 'w'),), 'black', 44, tracking=4)
    over_center(dst, hd, W / 2, y0 + 56 + (1 - p) * 40, op * p)
    for j, it in enumerate(ITEMS):
        pj = ease_out(clamp((lt - 0.15 - j * 0.09) / 0.3))
        col, row = j % 2, j // 2
        xx_ = x0 + 70 + col * 440; yy_ = y0 + 110 + row * 62
        over(dst, TICK, xx_, yy_ + (1 - pj) * 14, op * pj)
        tx = text_rgba(((it, 'w85'),), 'semi', 36, tracking=1)
        over(dst, tx, xx_ + 50, yy_ + 17 - tx.shape[0] / 2 + (1 - pj) * 14, op * pj)
    if t >= t_price:
        pp = ease_out(clamp((t - t_price) / 0.4))
        sep = np.zeros((2, pw - 140, 4), np.float32); sep[:, :, :3] = 1; sep[:, :, 3] = 0.18
        over(dst, sep, x0 + 70, y0 + 318, op * pp)
        lab = text_rgba((('БАРЛЫҒЫ', 'w70'),), 'semi', 32, tracking=6)
        pr = text_rgba((('6 000 ₸', 'g'),), 'black', 96, tracking=2)
        over(dst, lab, x0 + 70, y0 + 378 - lab.shape[0] / 2 + (1 - pp) * 16, op * pp)
        over(dst, pr, x0 + pw - 70 - pr.shape[1] * lerp(1.06, 1, pp), y0 + 392 - pr.shape[0] / 2 + (1 - pp) * 16, op * pp)

SUBS = json.load(open('render/subs2.json'))
def subtitles(dst, t, y=1500):
    for a, b, runs in SUBS:
        if a - 0.02 <= t < b:
            lt = t - a + 0.02
            p = ease_out(lt / 0.12)
            op = p * (clamp((b - t) / 0.05) if t > b - 0.05 else 1)
            tr = text_rgba(tuple((w, c) for w, c in runs), 'xbold', 74, tracking=1, upper=True)
            text_with_shadow(dst, tr, W / 2, y, op, scale=0.92 + 0.08 * p, sh_blur=10, sh_str=0.7, sh_dy=4)
            return

def whatsapp_icon(size=60):
    from PIL import Image, ImageDraw
    S = size * 4
    im = Image.new('L', (S, S), 0); d = ImageDraw.Draw(im)
    lw = int(S * 0.075)
    d.ellipse([lw, lw, S - lw, S - lw], outline=255, width=lw)
    d.polygon([(int(S * 0.08), int(S * 0.98)), (int(S * 0.15), int(S * 0.66)), (int(S * 0.36), int(S * 0.86))], fill=255)
    hs = Image.new('L', (S, S), 0); dh = ImageDraw.Draw(hs)
    dh.rounded_rectangle([int(S * 0.43), int(S * 0.22), int(S * 0.57), int(S * 0.78)], radius=int(S * 0.06), fill=255)
    dh.ellipse([int(S * 0.36), int(S * 0.18), int(S * 0.64), int(S * 0.38)], fill=255)
    dh.ellipse([int(S * 0.36), int(S * 0.62), int(S * 0.64), int(S * 0.82)], fill=255)
    hs = hs.rotate(42, resample=Image.BICUBIC, center=(S / 2, S / 2))
    im = Image.fromarray(np.maximum(np.asarray(im), np.asarray(hs)))
    a = np.asarray(im.resize((size, size), Image.LANCZOS)).astype(np.float32) / 255
    o = np.zeros((size, size, 4), np.float32); o[:, :, :3] = GOLD; o[:, :, 3] = a
    return o
WA = whatsapp_icon(60)

def end_card(dst, lt):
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
    over_center(dst, w1, W / 2, cy + (1 - p1) * 24, p1, scale=lerp(1.04, 1.0, p1))
    over_center(dst, w2, W / 2, cy + 130 + (1 - p2) * 24, p2, scale=lerp(1.04, 1.0, p2))
    ln_w = int(220 * p3)
    if ln_w > 2:
        ln = np.zeros((4, ln_w, 4), np.float32); ln[:, :, :3] = GOLD; ln[:, :, 3] = 1
        over_center(dst, ln, W / 2, cy + 235, 1)
    over_center(dst, sub, W / 2, cy + 300 + (1 - p3) * 16, p3)
    rw = WA.shape[1] + 20 + wa_t.shape[1]
    x0 = (W - rw) / 2; y_ = cy + 400 + (1 - p4) * 16
    over(dst, rounded_rect(rw + 70, 96, 48, bgr(255, 255, 255), 0.08), x0 - 35, y_ - 48, p4)
    over(dst, WA, x0, y_ - WA.shape[0] / 2, p4)
    over(dst, wa_t, x0 + WA.shape[1] + 20, y_ - wa_t.shape[0] / 2, p4)
    return dst

T_END = 19.3

def frame(n):
    t = n / FPS
    f = None
    for T, kind in TRANS.items():
        if T - TD / 2 <= t < T + TD / 2:
            j = CUTS.index(T) + 1
            A = shot_frame(t, j - 1); B = shot_frame(t, j)
            f = transition(kind, A, B, (t - (T - TD / 2)) / TD)
            break
    if f is None:
        f = shot_frame(t, shot_of(t))
    i = shot_of(t)
    if i == 0: hook_title(f, t)
    tool_tag(f, t)
    checklist(f, t)
    if 3.6 <= t < T_END: wordmark_small(f, clamp((t - 3.6) / 0.3) * clamp((T_END - t) / 0.2))
    if t >= T_END: f = end_card(f, t - T_END)
    subtitles(f, t)
    f = f * VIGN + GRAIN[n % 6]
    return np.clip(f * 255, 0, 255).astype(np.uint8)

if __name__ == '__main__':
    mode = sys.argv[1]
    if mode == 'stills':
        for tv in [float(v) for v in sys.argv[2:]]:
            SRC = Src(max(1, int(tv * 60) - 30))
            cv2.imwrite(f'frames/v2st_{tv:05.2f}.png', frame(int(round(tv * FPS))))
    elif mode == 'video':
        out = sys.argv[2]; n0 = int(sys.argv[3]); n1 = int(sys.argv[4])
        SRC = Src(max(1, n0 - 20))
        enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{W}x{H}', '-r', '60', '-i', '-',
                                '-c:v', 'libx264', '-preset', 'medium', '-crf', '12', '-pix_fmt', 'yuv420p', out], stdin=subprocess.PIPE)
        for n in range(n0, n1):
            enc.stdin.write(frame(n).tobytes())
            if n % 60 == 0: print(n, flush=True)
        enc.stdin.close(); enc.wait()
