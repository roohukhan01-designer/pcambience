import ctypes, json, colorsys, threading, urllib.request

def color_boost(sat, contrast):
    """Real GPU color change for the whole screen (Windows Magnification)."""
    lum = (0.2126, 0.7152, 0.0722)
    m = [[0.0] * 5 for _ in range(5)]
    for i in range(3):
        for j in range(3):
            m[i][j] = (lum[i] * (1 - sat) + (sat if i == j else 0)) * contrast
        m[4][i] = (1 - contrast) / 2
    m[3][3] = m[4][4] = 1.0
    mag = ctypes.windll.magnification
    mag.MagInitialize()
    mag.MagSetFullscreenColorEffect((ctypes.c_float * 25)(*sum(m, [])))

def call(url, data, method="PUT"):
    req = urllib.request.Request(url, json.dumps(data).encode() if data is not None else None, method=method)
    with urllib.request.urlopen(req, timeout=2) as r:
        return json.loads(r.read() or "null")

def pair(kind, ip):
    if kind == "Hue":
        return call(f"http://{ip}/api", {"devicetype": "theater#pc"}, "POST")[0]["success"]["username"]
    return call(f"http://{ip}:16021/api/v1/new", None, "POST")["auth_token"]

busy = threading.Lock()

def send_smart(kind, ip, key, light, rgb):
    if not busy.acquire(blocking=False): return
    def work():
        try:
            h, s, v = colorsys.rgb_to_hsv(*rgb)
            if kind == "Hue":
                call(f"http://{ip}/api/{key}/lights/{light}/state", {"on": True, "hue": int(h * 65535),
                     "sat": int(s * 254), "bri": max(1, int(v * 254)), "transitiontime": 2})
            else:
                call(f"http://{ip}:16021/api/v1/{key}/state", {"hue": {"value": int(h * 360)},
                     "sat": {"value": int(s * 100)}, "brightness": {"value": int(v * 100)}})
        except Exception:
            pass
        threading.Event().wait(0.2)      # Hue allows only a few changes per second
        busy.release()
    threading.Thread(target=work, daemon=True).start()
