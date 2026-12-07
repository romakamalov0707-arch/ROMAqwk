import sys, os, math, json, subprocess
sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
_argv = sys.argv; sys.argv = ['x', 'none']
import main2 as M
sys.argv = _argv
from lib import *
import clean3
import cv2, numpy as np

# ---- source / timing ----
M.SRCF = 'v3/src3.mov'
M.SRC_LAST = 1306
M.clean = clean3.clean
DUR = 23.3
NFR = int(round(DUR * FPS))
M.DUR = DUR
CUTS = [277 / 60, 552 / 60, 712 / 60, 829 / 60, 966 / 60]
M.CUTS = CUTS
M.SHOTS = [0.0] + CUTS + [DUR]
M.TRANS = {CUTS[0]: 'whip', CUTS[1]: 'zoom', CUTS[2]: 'whip', CUTS[3]: 'whip', CUTS[4]: 'zoom'}
M.PUNCH = [7.28, 18.24, 20.48]
M.SUBS = json.load(open('render/subs3.json'))
T_END = 21.3

def src(t):
    return M.SRC.get(int(round(t * FPS))).astype(np.float32) / 255
M.src = src

HOOK_PUNCH = 3.84
def cam(t, i):
    a, b = M.SHOTS[i], M.SHOTS[i + 1]
    if i == 0:
        zs = lerp(1.0, 1.15, ease_io(clamp((t - 1.2) / (HOOK_PUNCH - 1.2))))
        if t >= HOOK_PUNCH:
            zs = 1.15 + 0.1 * ease_out_expo((t - HOOK_PUNCH) / 0.08)
        return zs
    zs = lerp(1.0, 1.08, ease_io(clamp((t - a) / max(0.5, b - a))))
    k = sum(1 for p in M.PUNCH if a < p <= t)
    return zs * (1 + 0.1 * k)
M.cam = cam

def shot_frame(t, i):
    a, b = M.SHOTS[i], M.SHOTS[i + 1]
    tt = min(max(t, a), b - 1 / FPS)
    tt = min(tt, M.SRC_LAST / FPS)
    f = src(tt)
    zs = cam(t if i < len(M.SHOTS) - 2 else min(t, b), i)
    dx = dy = 0
    if i == 0 and t >= HOOK_PUNCH:
        k = t - HOOK_PUNCH; amp = 13 * math.exp(-k * 9)
        dx = amp * math.sin(k * 75); dy = amp * 0.7 * math.cos(k * 61)
    f = zoom(f, zs, 540, 760, dx, dy)
    for p in M.PUNCH + [HOOK_PUNCH]:
        if p <= t < p + 0.08 and a <= p < b:
            f = zoom_blur(f, 0.05 * (1 - (t - p) / 0.08), 540, 760, n=5)
    return f
M.shot_frame = shot_frame

# ---- graphics ----
TOPGRAD = (0.55 * (1 - np.linspace(0, 1, 600)) ** 1.5)[:, None, None].astype(np.float32)
def hook_title(dst, t):
    if t > 4.5: return
    op = ease_out(clamp((t - 0.1) / 0.4)) * clamp((4.5 - t) / 0.2)
    dst[:600] *= (1 - TOPGRAD * op)
    l1 = text_rgba((('МЕТРДІҢ ҰШЫ', 'w'),), 'black', 76, tracking=2)
    l2 = text_rgba((('НЕГЕ БОС?', 'g'),), 'black', 124, tracking=3)
    p1 = ease_out(clamp((t - 0.1) / 0.45)); p2 = ease_out(clamp((t - 0.25) / 0.45))
    text_with_shadow(dst, l1, W / 2, 245 + (1 - p1) * 24, op * p1, sh_blur=14, sh_str=0.75, sh_dy=5)
    text_with_shadow(dst, l2, W / 2, 360 + (1 - p2) * 24, op * p2, sh_blur=16, sh_str=0.75, sh_dy=6)

def statement(dst, lt, label, main, main_col='w', y=215, dur=None, strike_at=None, size=70):
    """dark glass plate: small tracked label + big main line, optional gold strike-through."""
    if lt < 0: return
    op = 1.0 if dur is None else clamp((dur - lt) / 0.18)
    lb = text_rgba(((label, 'w70'),), 'semi', 32, tracking=7)
    mn = text_rgba(((main, main_col),), 'black', size, tracking=2)
    pw = max(lb.shape[1], mn.shape[1]) + 120; ph = lb.shape[0] + mn.shape[0] + 70
    x0 = (W - pw) / 2
    p = ease_out_expo(lt / 0.45)
    over(dst, rounded_rect(pw, ph, 14, bgr(16, 16, 19), 0.8), x0, y + (1 - p) * 36, op * p)
    gl = int((pw - 40) * ease_out(clamp((lt - 0.05) / 0.45)))
    if gl > 2:
        ln = np.zeros((4, gl, 4), np.float32); ln[:, :, :3] = GOLD; ln[:, :, 3] = 1
        over(dst, ln, (W - gl) / 2, y + (1 - p) * 36, op)
    p1 = ease_out(clamp((lt - 0.08) / 0.4)); p2 = ease_out(clamp((lt - 0.16) / 0.4))
    over(dst, lb, (W - lb.shape[1]) / 2, y + 30 + (1 - p1) * 20, op * p1)
    my = y + 40 + lb.shape[0] + (1 - p2) * 20
    over(dst, mn, (W - mn.shape[1]) / 2, my, op * p2)
    if strike_at is not None and lt >= strike_at:
        sw = int((mn.shape[1] - 10) * ease_out(clamp((lt - strike_at) / 0.25)))
        if sw > 2:
            st = np.zeros((7, sw, 4), np.float32); st[:, :, :3] = GOLD; st[:, :, 3] = 1
            over(dst, st, (W - mn.shape[1]) / 2 + 5, my + mn.shape[0] / 2 - 3, op)

TAGS = [(CUTS[1] + 0.05, CUTS[3] - 0.05, 1, 'СЫРТЫНАН ӨЛШЕУ'), (CUTS[3] + 0.05, CUTS[4] - 0.05, 2, 'ІШІНЕН ӨЛШЕУ')]
def tool_tag(dst, t):
    for a, b, k, name in TAGS:
        if a <= t < b:
            lt = t - a; op = clamp((b - t) / 0.12)
            num = text_rgba(((f'{k:02d}', 'g'),), 'black', 76, tracking=1)
            tot = text_rgba((('/ 02', 'w70'),), 'semi', 30, tracking=3)
            nm = text_rgba(((name, 'w'),), 'black', 58, tracking=2)
            pw = num.shape[1] + nm.shape[1] + 110; ph = 132; x0, y0 = 60, 205
            p = ease_out_expo(lt / 0.4); wv = max(2, int(pw * p))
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
            return

def overlays(f, t):
    i = M.shot_of(t)
    if i == 0: hook_title(f, t)
    # myth -> fact
    if 4.75 <= t < 7.62:
        statement(f, t - 4.75, 'ҚАТЕ ПІКІР', 'БҰЗЫЛЫП ҚАЛДЫ', 'w', dur=7.62 - 4.75, strike_at=7.12 - 4.75)
    if 7.6 <= t < CUTS[1] - 0.05:
        statement(f, t - 7.6, 'ШЫНДЫҒЫНДА', 'ӘДЕЙІ ЖАСАЛҒАН', 'g', dur=CUTS[1] - 0.05 - 7.6)
    tool_tag(f, t)
    if 16.3 <= t < 18.2:
        statement(f, t - 16.3, '2 ЖАҒДАЙДА ДА', 'ӨЛШЕМ ДҰРЫС', 'w', dur=18.2 - 16.3)
    if 20.45 <= t < T_END + 0.2:
        statement(f, t - 20.45, 'МЕТРДІҢ ҰШЫ БОС БОЛСА', 'АҚАУ ЕМЕС', 'g', dur=T_END + 0.2 - 20.45, size=104)
    if 0.0 <= t < T_END and i > 0:
        M.wordmark_small(f, clamp((t - CUTS[0]) / 0.3) * clamp((T_END - t) / 0.2))

def frame(n):
    t = n / FPS
    f = None
    for T, kind in M.TRANS.items():
        if T - M.TD / 2 <= t < T + M.TD / 2:
            j = CUTS.index(T) + 1
            f = M.transition(kind, shot_frame(t, j - 1), shot_frame(t, j), (t - (T - M.TD / 2)) / M.TD)
            break
    if f is None:
        f = shot_frame(t, M.shot_of(t))
    overlays(f, t)
    if t >= T_END: f = M.end_card(f, t - T_END)
    M.subtitles(f, t, y=1522)
    f = f * M.VIGN + M.GRAIN[n % 6]
    return np.clip(f * 255, 0, 255).astype(np.uint8)

if __name__ == '__main__':
    mode = sys.argv[1]
    if mode == 'stills':
        for tv in [float(v) for v in sys.argv[2:]]:
            M.SRC = M.Src(max(0, int(tv * 60) - 30))
            cv2.imwrite(f'frames/v3st_{tv:05.2f}.png', frame(int(round(tv * FPS))))
    elif mode == 'video':
        out = sys.argv[2]; n0 = int(sys.argv[3]); n1 = int(sys.argv[4])
        M.SRC = M.Src(max(0, n0 - 20))
        enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{W}x{H}', '-r', '60', '-i', '-',
                                '-c:v', 'libx264', '-preset', 'medium', '-crf', '12', '-pix_fmt', 'yuv420p', out], stdin=subprocess.PIPE)
        for n in range(n0, n1):
            enc.stdin.write(frame(n).tobytes())
            if n % 60 == 0: print(n, flush=True)
        enc.stdin.close(); enc.wait()
