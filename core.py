import numpy as np

def downscale(frame):
    h, w = frame.shape[:2]
    ys = (np.arange(18) * h // 18) + h // 36
    xs = (np.arange(32) * w // 32) + w // 64
    return frame[np.ix_(ys, xs)].astype(np.float32) / 255

def edges(g):
    lit = g.max(axis=2) > 0.06                       # skip black bars
    r, c = np.where(lit.any(1))[0], np.where(lit.any(0))[0]
    if len(r) > 4 and len(c) > 4:
        g = g[r[0]:r[-1] + 1, c[0]:c[-1] + 1]
    s = g[:max(3, int(len(g) * 0.78))]               # skip subtitle area
    return {"left": s[:, :3].mean(1), "right": s[:, -3:].mean(1),
            "top": s[:2].mean(0), "bottom": s[-2:].mean(0)}

def led_colors(e, n):
    # order: start bottom-left, go up, right, down, back left
    path = np.concatenate([e["left"][::-1], e["top"], e["right"], e["bottom"][::-1]])
    return path[np.arange(n) * len(path) // n]

def bass_level(samples, rate):
    spec = np.abs(np.fft.rfft(samples * np.hanning(len(samples))))
    f = np.fft.rfftfreq(len(samples), 1 / rate)
    band = spec[(f >= 35) & (f <= 110)]
    return float(min(1.0, band.max() * 4 / len(samples) * 2))

def follow(old, new):                                # fast rise, slow fall
    return old + (new - old) * (0.6 if new > old else 0.12)

def glow_image(e, strength, W=96, H=54):
    """Soft RGBA light on top and sides. Nothing at the bottom (subtitles)."""
    x, y = np.linspace(0, 1, W), np.linspace(0, 1, H)
    def along(c, t): return np.stack([np.interp(t, np.linspace(0, 1, len(c)), c[:, i]) for i in range(3)], -1)
    X, Y = np.meshgrid(x, y)
    low = np.clip((0.8 - Y) / 0.2, 0, 1)
    wt = np.clip(1 - Y / 0.16, 0, 1) ** 2
    wl = np.clip(1 - X / 0.09, 0, 1) ** 2 * low
    wr = np.clip(1 - (1 - X) / 0.09, 0, 1) ** 2 * low
    rgb = (along(e["top"], x)[None] * wt[..., None] + along(e["left"], y)[:, None] * wl[..., None]
           + along(e["right"], y)[:, None] * wr[..., None]) / np.maximum(wt + wl + wr, 1e-6)[..., None]
    a = np.clip(wt + wl + wr, 0, 1) * strength
    return (np.dstack([rgb, a]).clip(0, 1) * 255).astype(np.uint8).copy(order="C")
