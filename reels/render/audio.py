import numpy as np, wave
SR = 48000
DUR = 30.767
N = int(SR * DUR)
rng = np.random.default_rng(11)

def write(path, x):
    x = np.clip(x, -1, 1)
    if x.ndim == 1: x = np.stack([x, x], 1)
    w = wave.open(path, 'wb'); w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((x * 32767).astype(np.int16).tobytes()); w.close()

def onepole_lp(x, fc):
    a = np.exp(-2 * np.pi * fc / SR)
    from scipy.signal import lfilter
    return lfilter([1 - a], [1, -a], x, axis=0)

from scipy.signal import butter, sosfilt, lfilter
def bp(x, lo, hi, order=2):
    return sosfilt(butter(order, [lo, hi], 'bandpass', fs=SR, output='sos'), x, axis=0)
def hp(x, f, order=2): return sosfilt(butter(order, f, 'highpass', fs=SR, output='sos'), x, axis=0)
def lp(x, f, order=2): return sosfilt(butter(order, f, 'lowpass', fs=SR, output='sos'), x, axis=0)

def add(buf, sig, t, gain=1.0, pan=0.0):
    i = int(t * SR)
    if i >= len(buf): return
    if sig.ndim == 1:
        l = np.cos((pan + 1) * np.pi / 4); r = np.sin((pan + 1) * np.pi / 4)
        sig = np.stack([sig * l * 1.414, sig * r * 1.414], 1)
    n = min(len(sig), len(buf) - i)
    if i < 0:
        sig = sig[-i:]; n = min(len(sig), len(buf)); i = 0
    buf[i:i + n] += sig[:n] * gain

# ================= MUSIC =================
BPM = 120.0
beat = 60 / BPM
def env(n, a, d):
    t = np.arange(n) / SR
    return np.minimum(1, t / max(a, 1e-4)) * np.exp(-t / d)

def kick():
    n = int(0.45 * SR); t = np.arange(n) / SR
    f = 48 + 95 * np.exp(-t / 0.035)
    ph = 2 * np.pi * np.cumsum(f) / SR
    s = np.sin(ph) * np.exp(-t / 0.22)
    click = hp(rng.normal(0, 1, n), 2500) * np.exp(-t / 0.004) * 0.15
    return np.tanh((s + click) * 1.6) * 0.8

def hat(open_=False):
    n = int((0.25 if open_ else 0.06) * SR); t = np.arange(n) / SR
    s = hp(rng.normal(0, 1, n), 7500, 4) * np.exp(-t / (0.07 if open_ else 0.014))
    return s * 0.5

def clap():
    n = int(0.3 * SR); t = np.arange(n) / SR
    nz = bp(rng.normal(0, 1, n), 900, 4000)
    e = np.exp(-t / 0.09)
    for d in (0.0, 0.011, 0.022):
        e += (t >= d) * np.exp(-np.maximum(t - d, 0) / 0.006) * 0.8
    tone = np.sin(2 * np.pi * 185 * t) * np.exp(-t / 0.04) * 0.3
    return (nz * e * 0.35 + tone)

def note(f, n_sec, kind='saw', det=0.0):
    n = int(n_sec * SR); t = np.arange(n) / SR
    if kind == 'saw':
        out = 0
        for d in (-det, det) if det else (0,):
            ph = (f * (1 + d) * t) % 1.0
            out = out + (2 * ph - 1)
        return out / (2 if det else 1)
    if kind == 'tri':
        ph = (f * t) % 1.0
        return 2 * np.abs(2 * ph - 1) - 1
    return np.sin(2 * np.pi * f * t)

def mtof(m): return 440 * 2 ** ((m - 69) / 12)
# progression Am - F - C - G (1 bar each, 2s per bar)
CH = [(57, [57, 60, 64, 69]), (53, [53, 57, 60, 65]), (48, [55, 60, 64, 67]), (55, [55, 59, 62, 67])]
bar = 4 * beat

music = np.zeros((N + SR, 2))
drums = np.zeros_like(music); bass = np.zeros_like(music); pad = np.zeros_like(music); arp = np.zeros_like(music)
K, HC, HO, CL = kick(), hat(), hat(True), clap()
nbars = int(DUR / bar) + 2
kick_times = []
for b in range(nbars):
    t0 = b * bar
    root, chord = CH[b % 4]
    for q in range(4):
        tq = t0 + q * beat
        in_hook = tq < 4.0
        if not in_hook or q % 2 == 0:
            if not (3.1 < tq < 4.0):
                add(drums, K, tq, 0.9 if not in_hook else 0.55); kick_times.append(tq)
        if not in_hook and q in (1, 3): add(drums, CL, tq, 0.5)
        for e8 in range(2):
            th = tq + e8 * beat / 2
            if e8 == 1: add(drums, HO if (q == 3 and not in_hook) else HC, th, 0.32 if not in_hook else 0.2, pan=0.25)
            elif not in_hook: add(drums, HC, th, 0.14, pan=-0.2)
        # bass 8ths, octave pattern
        for e8 in range(2):
            tb = tq + e8 * beat / 2
            m = root - 12 + (12 if (e8 == 1 and q % 2 == 1) else 0)
            s = note(mtof(m), beat / 2 * 0.9, 'saw', 0.004)
            s = lp(s, 380 if tb > 4 else 220) * env(len(s), 0.004, 0.18)
            add(bass, s, tb, 0.5 if tb > 4 else 0.35)
    # pad chord
    for m in chord:
        s = note(mtof(m), bar, 'saw', 0.006)
        L = lp(s, 1400); e = np.minimum(1, np.arange(len(s)) / (0.4 * SR)) * np.minimum(1, (len(s) - np.arange(len(s))) / (0.3 * SR))
        add(pad, L * e * 0.09, t0, 1.0, pan=rng.uniform(-0.5, 0.5))
    # pluck arp 16ths
    seq = [0, 2, 1, 3, 2, 1, 3, 2]
    for k in range(16):
        tk = t0 + k * beat / 4
        m = chord[seq[k % 8]] + 12
        s = note(mtof(m), 0.18, 'tri') * env(int(0.18 * SR), 0.002, 0.05)
        add(arp, s, tk, 0.16 if tk > 4 else 0.07, pan=0.35 if k % 2 else -0.35)
# delay on arp
dl = int(beat * 0.75 * SR)
arp2 = arp.copy(); arp2[dl:] += arp[:-dl][:, ::-1] * 0.35
# sidechain pump
sc = np.ones(len(music))
for kt in kick_times:
    i = int(kt * SR); n = int(0.28 * SR)
    if i >= len(sc): continue
    n = min(n, len(sc) - i)
    sc[i:i + n] = np.minimum(sc[i:i + n], 0.45 + 0.55 * (np.arange(n) / n) ** 0.7)
music = drums + bass * sc[:, None] + pad * sc[:, None] * 1.3 + arp2 * sc[:, None]
# arrangement: hook filtered (low-passed), riser into 4.0, dip at impact, outro softer, end hit then tail
t = np.arange(len(music)) / SR
hook_lp = lp(music, 900)
mixw = np.clip((t - 3.6) / 0.4, 0, 1)[:, None]
music = hook_lp * (1 - mixw) + music * mixw
# riser 2.4 -> 4.0
n = int(1.6 * SR); tr = np.arange(n) / SR
rz = bp(rng.normal(0, 1, n), 600, 6000) * (tr / 1.6) ** 2 * 0.12
add(music, rz, 2.4, pan=0)
# outro: soften after 24.03, stop drums at 28.75 leaving pad tail
g = np.ones(len(music))
g[t > 24.03] = 0.8
music *= g[:, None]
cut = int(28.75 * SR)
tail = pad[cut:] * 1.3
music[cut:] = tail + arp2[cut:] * 0.4
fade = np.clip((DUR - t) / 1.2, 0, 1)[:, None]
music *= fade
music = music[:N]
music /= np.max(np.abs(music)) + 1e-9
write('out/music.wav', music * 0.9)

# ================= SFX =================
sfx = np.zeros((N, 2))
def whoosh(dur=0.42, f0=250, f1=3200, pan_from=-0.7, pan_to=0.7, gain=0.5):
    n = int(dur * SR); x = rng.normal(0, 1, n)
    out = np.zeros(n); blk = 256
    tt = np.arange(n) / n
    fc = f0 * (f1 / f0) ** np.sin(np.pi * tt * 0.9)
    # time-varying bandpass via block processing
    zi = None
    from scipy.signal import sosfilt_zi
    for i in range(0, n, blk):
        f = fc[i]
        sos = butter(2, [max(80, f * 0.6), min(18000, f * 1.6)], 'bandpass', fs=SR, output='sos')
        out[i:i + blk] = sosfilt(sos, x[i:i + blk])
    e = np.sin(np.pi * tt) ** 2
    out *= e
    pans = np.linspace(pan_from, pan_to, n)
    l = np.cos((pans + 1) * np.pi / 4); r = np.sin((pans + 1) * np.pi / 4)
    return np.stack([out * l, out * r], 1) * 1.414 * gain

def tick(gain=0.35, f=2100):
    n = int(0.06 * SR); t = np.arange(n) / SR
    s = np.sin(2 * np.pi * f * t) * np.exp(-t / 0.008) + hp(rng.normal(0, 1, n), 3000) * np.exp(-t / 0.002) * 0.6
    s += np.sin(2 * np.pi * f * 0.5 * t) * np.exp(-t / 0.02) * 0.4
    return s * gain

def impact(gain=0.9, big=True):
    n = int(1.4 * SR); t = np.arange(n) / SR
    f = 38 + 70 * np.exp(-t / 0.08)
    boom = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / (0.5 if big else 0.35))
    crack = bp(rng.normal(0, 1, n), 200, 5000) * np.exp(-t / 0.03) * 0.6
    tail = lp(rng.normal(0, 1, n), 900) * np.exp(-t / 0.4) * 0.12
    return np.tanh((boom + crack + tail) * 1.4) * gain

def drill(dur, seat=True, base=190, gain=0.32):
    n = int(dur * SR); t = np.arange(n) / SR
    # spin-up then load (pitch sag while screw bites)
    ramp = np.minimum(1, t / 0.12)
    f = base * (0.55 + 0.45 * ramp) * (1 - 0.08 * np.clip((t - 0.15) / dur, 0, 1))
    ph = 2 * np.pi * np.cumsum(f) / SR
    motor = sum(np.sin(ph * k) / k ** 0.8 for k in range(1, 9))
    whine = np.sin(ph * 6.3) * 0.25
    gear = 1 + 0.35 * np.sin(2 * np.pi * 31 * t)
    nz = bp(rng.normal(0, 1, n), 1500, 7000) * 0.25
    s = (motor * 0.35 + whine) * gear + nz
    s = bp(s, 120, 9000)
    e = np.minimum(1, t / 0.03) * np.minimum(1, (dur - t) / 0.06)
    s = s * e
    if seat:
        # clutch ratchet at the end
        m = int(0.22 * SR); tc = np.arange(m) / SR
        clicks = np.zeros(m)
        for k in range(6):
            i = int(k * SR / 26)
            L = min(400, m - i)
            clicks[i:i + L] += hp(rng.normal(0, 1, L), 2000) * np.exp(-np.arange(L) / 60)
        s = np.concatenate([s, clicks * 0.8])
    return s * gain

TR = [4.0, 6.0, 8.05, 10.0, 12.1, 15.0, 17.6, 20.0, 22.6, 24.033]
for k, T in enumerate(TR):
    d = 0.42
    w = whoosh(d, pan_from=0.6 if k % 2 else -0.6, pan_to=-0.6 if k % 2 else 0.6, gain=0.42)
    add(sfx, w, T - d * 0.55)
for T in [0.36, 4.17, 8.22, 15.17, 10.44, 12.42, 18.22, 20.74, 22.62, 28.9]:
    add(sfx, tick(), T)
add(sfx, impact(0.9), 3.20)
add(sfx, impact(0.55, big=False), 28.78)
add(sfx, drill(1.2, True, 185), 6.0 + 0.25)
add(sfx, drill(1.2, False, 175), 10.0 + 0.15)
add(sfx, drill(0.9, True, 200), 17.6 + 0.2)
write('out/sfx.wav', sfx)
print('ok', np.abs(sfx).max())
