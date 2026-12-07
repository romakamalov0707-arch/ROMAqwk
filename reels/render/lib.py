import cv2, numpy as np
from PIL import Image, ImageDraw, ImageFont
from functools import lru_cache

W, H, FPS = 1080, 1920, 60
# colours (RGB floats 0..1 used on BGR canvas -> store as BGR)
def bgr(r, g, b): return np.array([b, g, r], np.float32) / 255.0
GRAPHITE = bgr(24, 25, 28)
GOLD = bgr(212, 182, 122)        # gold-beige accent
GOLD_D = bgr(176, 146, 92)
WHITE = bgr(255, 255, 255)

FD = '/usr/share/fonts/opentype/inter/'
FONTS = {
    'black': FD + 'InterDisplay-Black.otf',
    'xbold': FD + 'InterDisplay-ExtraBold.otf',
    'bold': FD + 'InterDisplay-Bold.otf',
    'semi': FD + 'InterDisplay-SemiBold.otf',
    'med': FD + 'InterDisplay-Medium.otf',
}

@lru_cache(None)
def font(kind, size):
    return ImageFont.truetype(FONTS[kind], size)

def clamp(x, a=0.0, b=1.0): return max(a, min(b, x))
def ease_out(p): p = clamp(p); return 1 - (1 - p) ** 3
def ease_in(p): p = clamp(p); return p ** 3
def ease_io(p): p = clamp(p); return 3 * p * p - 2 * p * p * p
def ease_out_expo(p): p = clamp(p); return 1 if p >= 1 else 1 - 2 ** (-10 * p)
def lerp(a, b, p): return a + (b - a) * p

@lru_cache(None)
def text_rgba(runs, kind, size, tracking=0, upper=False):
    """runs: tuple of (text, colorname). returns float32 premultiplied-ready RGBA (BGR order) array."""
    f = font(kind, size)
    pad = int(size * 0.5)
    # measure
    xs = []
    x = pad
    asc, desc = f.getmetrics()
    chars = []
    for txt, col in runs:
        if upper: txt = txt.upper()
        for ch in txt:
            chars.append((ch, col, x))
            adv = f.getlength(ch)
            x += adv + tracking
    w = int(x - tracking + pad)
    h = asc + desc + 2 * pad
    img = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cols = {'w': (255, 255, 255, 255), 'g': (122, 182, 212, 255), 'gd': (92, 146, 176, 255),
            'w85': (255, 255, 255, 218), 'w70': (255, 255, 255, 180), 'dark': (28, 25, 24, 255)}
    for ch, col, cx in chars:
        d.text((cx, pad), ch, font=f, fill=cols[col])
    a = np.asarray(img).astype(np.float32) / 255.0
    # trim horizontally/vertically to alpha bbox with small margin
    ys, xs_ = np.nonzero(a[:, :, 3] > 0.01)
    if len(ys) == 0: return a
    m = 4
    a = a[max(0, ys.min() - m):ys.max() + m + 1, max(0, xs_.min() - m):xs_.max() + m + 1]
    return np.ascontiguousarray(a)

def over(dst, src, x, y, opacity=1.0):
    """alpha composite src (h,w,4 float, straight alpha, BGR) onto dst (H,W,3 float) at top-left x,y."""
    if opacity <= 0.001: return dst
    h, w = src.shape[:2]
    x, y = int(round(x)), int(round(y))
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(dst.shape[1], x + w), min(dst.shape[0], y + h)
    if x1 <= x0 or y1 <= y0: return dst
    s = src[y0 - y:y1 - y, x0 - x:x1 - x]
    a = s[:, :, 3:4] * opacity
    d = dst[y0:y1, x0:x1]
    d *= (1 - a)
    d += s[:, :, :3] * a
    return dst

def over_center(dst, src, cx, cy, opacity=1.0, scale=1.0):
    if abs(scale - 1) > 1e-3:
        src = cv2.resize(src, None, fx=scale, fy=scale, interpolation=cv2.INTER_LINEAR)
    h, w = src.shape[:2]
    return over(dst, src, cx - w / 2, cy - h / 2, opacity)

def shadow_of(src, blur=10, strength=0.6, color=(0, 0, 0)):
    a = src[:, :, 3]
    pad = int(blur * 3)
    a = cv2.copyMakeBorder(a, pad, pad, pad, pad, cv2.BORDER_CONSTANT, 0)
    a = cv2.GaussianBlur(a, (0, 0), blur) * strength
    out = np.zeros(a.shape + (4,), np.float32)
    out[:, :, :3] = np.array(color, np.float32)
    out[:, :, 3] = a
    return out, pad

def text_with_shadow(dst, txt_rgba, cx, cy, opacity=1.0, scale=1.0, sh_blur=9, sh_str=0.55, sh_dy=4):
    if abs(scale - 1) > 1e-3:
        txt_rgba = cv2.resize(txt_rgba, None, fx=scale, fy=scale, interpolation=cv2.INTER_LINEAR)
    sh, pad = shadow_cache(txt_rgba, sh_blur, sh_str)
    h, w = txt_rgba.shape[:2]
    over(dst, sh, cx - w / 2 - pad, cy - h / 2 - pad + sh_dy, opacity)
    over(dst, txt_rgba, cx - w / 2, cy - h / 2, opacity)
    return dst

_shc = {}
def shadow_cache(src, blur, st):
    k = (id(src), src.shape, blur, st)
    if k not in _shc:
        if len(_shc) > 200: _shc.clear()
        _shc[k] = (shadow_of(src, blur, st), src)
    return _shc[k][0]

def rounded_rect(w, h, r, color, alpha=1.0):
    img = Image.new('L', (w * 2, h * 2), 0)
    ImageDraw.Draw(img).rounded_rectangle([0, 0, w * 2 - 1, h * 2 - 1], r * 2, fill=255)
    m = np.asarray(img.resize((w, h), Image.LANCZOS)).astype(np.float32) / 255
    out = np.zeros((h, w, 4), np.float32)
    out[:, :, :3] = color
    out[:, :, 3] = m * alpha
    return out

def radial_bg(cx, cy, inner, outer, r):
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    d = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) / r
    k = np.clip(d, 0, 1) ** 1.4
    return inner[None, None, :] * (1 - k[..., None]) + outer[None, None, :] * k[..., None]

def affine_rgba(src, angle_deg, scale, cx, cy, out_w=W, out_h=H):
    """place rgba src rotated/scaled with its center at (cx,cy) in an out-sized rgba canvas."""
    h, w = src.shape[:2]
    M = cv2.getRotationMatrix2D((w / 2, h / 2), angle_deg, scale)
    M[0, 2] += cx - w / 2
    M[1, 2] += cy - h / 2
    return cv2.warpAffine(src, M, (out_w, out_h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))

def hblur(img, k):
    k = int(k)
    if k < 3: return img
    return cv2.blur(img, (k, 1))

def vblur(img, k):
    k = int(k)
    if k < 3: return img
    return cv2.blur(img, (1, k))

def zoom(img, s, ax=W / 2, ay=H / 2, dx=0, dy=0):
    M = np.float32([[s, 0, ax - s * ax + dx], [0, s, ay - s * ay + dy]])
    return cv2.warpAffine(img, M, (img.shape[1], img.shape[0]), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)

def zoom_blur(img, strength, ax=W / 2, ay=H / 2, n=7):
    if strength < 0.004: return img
    acc = np.zeros_like(img)
    for i in range(n):
        acc += zoom(img, 1 + strength * i / (n - 1), ax, ay)
    return acc / n
