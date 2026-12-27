import os, time, ctypes, json, socket, threading, urllib.request
from ctypes import wintypes
from concurrent.futures import ThreadPoolExecutor
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import *
from PySide6.QtWidgets import *
import core

STYLE = """
QWidget{background:#0d0f16;color:#e8eaf0;font:10pt 'Segoe UI'}
QLabel,QCheckBox{background:transparent}
QScrollArea{border:0}
QListWidget{background:#131622;border:0;border-radius:14px;padding:8px;outline:0}
QListWidget::item{padding:12px 8px;border-radius:8px;color:#8b93a7}
QListWidget::item:selected{background:#7c5cff;color:white}
QFrame#card{background:#151927;border:1px solid #252b3f;border-radius:14px;padding:8px}
QFrame#card QWidget{background:#151927}
QFrame#card QPushButton{background:#7c5cff}
QLabel#title{font-size:18pt;font-weight:600}
QPushButton{background:#7c5cff;border:0;border-radius:9px;padding:9px;font-weight:600}
QPushButton:hover{background:#9378ff}
QFrame#card QComboBox,QFrame#card QLineEdit,QFrame#card QSpinBox{background:#1f2436;border:1px solid #323a55;border-radius:7px;padding:5px}
QSlider::groove:horizontal{height:6px;background:#2a3048;border-radius:3px}
QSlider::sub-page:horizontal{background:#7c5cff;border-radius:3px}
QSlider::handle:horizontal{background:white;width:16px;margin:-5px 0;border-radius:8px}
"""
PLAYERS = ("vlc", "mpc-hc", "mpc-be", "potplayer", "mpv", "plex", "jellyfin", "chrome", "msedge", "firefox")
EQ = {"Off": "", "More bass": "Preamp: -6 dB\nFilter: ON LSC Fc 100 Hz Gain 6 dB\n",
      "Clear voices": "Preamp: -4 dB\nFilter: ON PK Fc 2500 Hz Gain 4 dB Q 1\n"}
APO = r"C:\Program Files\EqualizerAPO\config"

class Preview(QWidget):
    def __init__(self, win):
        super().__init__(); self.win = win; self.setMinimumHeight(170)
    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        r = self.rect().adjusted(16, 16, -16, -16)
        p.fillRect(r, QColor("#05060a"))
        e = self.win.soft
        if not e: return
        img = core.glow_image(e, 0.9)
        p.drawImage(r, QImage(img.data, 96, 54, 384, QImage.Format_RGBA8888))
        cols, n = core.led_colors(e, 48), 48
        path = QPainterPath(); path.moveTo(r.bottomLeft())
        for c in (r.topLeft(), r.topRight(), r.bottomRight(), r.bottomLeft()): path.lineTo(c)
        p.setPen(Qt.NoPen)
        for i in range(n):
            p.setBrush(QColor(*(int(v * 255) for v in cols[i])))
            p.drawEllipse(path.pointAtPercent((i + .5) / n), 5, 5)

def active_app():
    u, k = ctypes.windll.user32, ctypes.windll.kernel32
    k.OpenProcess.restype = wintypes.HANDLE
    hwnd = u.GetForegroundWindow()
    pid = wintypes.DWORD(); u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if pid.value == os.getpid(): return None
    h = k.OpenProcess(0x1000, False, pid.value)
    if not h: return None
    buf, size = ctypes.create_unicode_buffer(520), wintypes.DWORD(520)
    k.QueryFullProcessImageNameW(wintypes.HANDLE(h), 0, buf, ctypes.byref(size))
    k.CloseHandle(wintypes.HANDLE(h))
    name = os.path.basename(buf.value).lower()
    if name.startswith(PLAYERS): return "Cinema"
    r = wintypes.RECT(); u.GetWindowRect(hwnd, ctypes.byref(r))
    full = r.right - r.left >= u.GetSystemMetrics(0) and r.bottom - r.top >= u.GetSystemMetrics(1)
    return "Game" if full and name != "explorer.exe" else None

def find_wled():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.connect(("8.8.8.8", 80))
    base = s.getsockname()[0].rsplit(".", 1)[0]; s.close()
    def check(i):
        try:
            with urllib.request.urlopen(f"http://{base}.{i}/json/info", timeout=0.8) as r:
                if json.load(r).get("brand") == "WLED": return f"{base}.{i}"
        except Exception: pass
    with ThreadPoolExecutor(64) as pool:
        return [x for x in pool.map(check, range(1, 255)) if x]

def upgrade(win, app):
    import sys, __main__
    app.setStyleSheet(STYLE); app.setApplicationName("PC Ambient Theater"); win.resize(820, 640)
    old = win.layout()
    shell = QWidget(); row = QHBoxLayout(shell); old.insertRow(0, shell)
    nav = QListWidget(); nav.setFixedWidth(150); stack = QStackedWidget()
    row.addWidget(nav); row.addWidget(stack)
    nav.currentRowChanged.connect(stack.setCurrentIndex)

    def page(name):
        body = QWidget(); box = QVBoxLayout(body)
        area = QScrollArea(); area.setWidgetResizable(True); area.setWidget(body)
        stack.addWidget(area); nav.addItem(name)
        head = QLabel(name.split("  ")[1]); head.setObjectName("title"); box.addWidget(head)
        return box
    def card(box):
        f = QFrame(); f.setObjectName("card"); form = QFormLayout(f); box.addWidget(f); return form
    def move(form, label, w):
        r = old.takeRow(w)
        if r.labelItem and r.labelItem.widget(): r.labelItem.widget().deleteLater()
        if isinstance(w, QSlider):
            holder = QWidget(); h = QHBoxLayout(holder); h.setContentsMargins(0, 0, 0, 0)
            value = QLabel(str(w.value())); value.setFixedWidth(34)
            w.valueChanged.connect(lambda v, t=value: t.setText(str(v)))
            h.addWidget(w); h.addWidget(value); w = holder
        form.addRow(label, w) if label else form.addRow(w)

    home = page("🏠  Home"); preview = Preview(win); preview.setMinimumHeight(280); home.addWidget(preview)
    top = card(home); move(top, "Preset", win.preset)
    power = QPushButton("⏻  Turn on / off"); power.setMinimumHeight(48); top.addRow(power); home.addStretch()

    pic = page("🎬  Picture"); f = card(pic)
    for name, sl in win.sl.items(): move(f, name, sl)
    f = card(pic)
    for label, w in (("Color boost", win.sat), ("Contrast", win.con), ("", win.screen_on), ("", win.bars)):
        move(f, label, w)
    mine, reset = QPushButton("Save as My preset"), QPushButton("Reset")
    f.addRow(mine); f.addRow(reset); pic.addStretch()

    lights = page("💡  Lights"); f = card(lights)
    for label, w in (("WLED IP", win.ip), ("Arduino port", win.com), ("LED count", win.count), ("", win.rev),
                     ("Start shift", win.shift)):
        move(f, label, w)
    smart = card(lights)
    for label, w in (("Smart light", win.kind), ("Light IP", win.sip), ("Light key", win.key_),
                     ("Hue number", win.light), ("", win.pb)):
        move(smart, label, w)
    pages = {"Lights": f}; lights.addStretch()

    sett = page("⚙  Settings"); pages["More"] = card(sett)
    start = QCheckBox("Start with Windows"); pages["More"].addRow(start); sett.addStretch()

    about = page("ℹ  About"); f = card(about)
    f.addRow(QLabel("PC Ambient Theater\nMade by Roohu\nSupport: roohukhan01@gmail.com\n\n"
                    "Note: Netflix, Prime Video and Disney+ block screen capture."))
    about.addStretch(); nav.setCurrentRow(0)
    note = QLabel(); note.setWordWrap(True); old.addRow(note)

    def load_mine():
        v = win.store.value("mine")
        if v:
            __main__.PRESETS["My preset"] = tuple(int(x) for x in v.split(",")) + (60,)
            if win.preset.findText("My preset") < 0: win.preset.addItem("My preset")
    def save_mine():
        win.store.setValue("mine", ",".join(str(x.value()) for x in win.sl.values()))
        load_mine(); win.preset.setCurrentText("My preset"); note.setText("Saved.")
    def do_reset():
        win.preset.setCurrentText("Cinema"); win.use("Cinema"); win.sat.setValue(100); win.con.setValue(100)
    load_mine()
    if win.store.value("preset") == "My preset": win.preset.setCurrentText("My preset")
    mine.clicked.connect(save_mine); reset.clicked.connect(do_reset)

    run_key = r"Software\Microsoft\Windows\CurrentVersion\Run"
    def autostart(on):
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, run_key, 0, winreg.KEY_SET_VALUE) as k:
                if on: winreg.SetValueEx(k, "AmbientTheater", 0, winreg.REG_SZ, f'"{sys.executable}"')
                else: winreg.DeleteValue(k, "AmbientTheater")
        except Exception as ex: note.setText(f"Startup setting: {ex}")
    start.setChecked(str(win.store.value("start")).lower() == "true")
    start.toggled.connect(autostart); win.saved["start"] = start

    # WLED find and test
    found = []
    find, test = QPushButton("Find WLED lights"), QPushButton("Test lights")
    pages["Lights"].addRow(find); pages["Lights"].addRow(test)
    def search():
        def work():
            try: ips = find_wled(); found.append(ips[0] if ips else "")
            except Exception: found.append("")
        find.setEnabled(False); note.setText("Searching...")
        threading.Thread(target=work, daemon=True).start()
    def run_test():
        win.timer.stop()
        colors = [(1, 0, 0), (0, 1, 0), (0, 0, 1)]
        for t in range(6):
            e = {k: __import__("numpy").tile(colors[t // 2], (8, 1)) for k in ("left", "right", "top", "bottom")}
            QTimer.singleShot(t * 500, lambda e=e: win.leds(e))
        QTimer.singleShot(3200, win.timer.start)
    find.clicked.connect(search); test.clicked.connect(run_test)

    # screen, auto preset, EQ
    screen = QComboBox()
    screen.addItems([f"Screen {i + 1}" for i in range(len(app.screens()))])
    auto = QCheckBox("Auto preset (movie or game)")
    eq = QComboBox(); eq.addItems(EQ)
    hide = QPushButton("Hide to tray")
    pages["More"].addRow("Screen", screen); pages["More"].addRow(auto)
    pages["More"].addRow("Sound EQ", eq); pages["More"].addRow(hide)
    pages["More"].addRow(QLabel("Ctrl+Alt+T: on/off\nCtrl+Alt+P: next preset"))

    def set_screen(i):
        win.monitor, win.cam, win.grid = i, None, None
        win.overlay.setGeometry(app.screens()[i].geometry())
    def set_eq(name):
        try:
            if not os.path.isdir(APO):
                if name != "Off": note.setText("Install the free app Equalizer APO first.")
                return
            with open(os.path.join(APO, "theater.txt"), "w") as f: f.write(EQ[name])
            main = os.path.join(APO, "config.txt")
            with open(main, errors="ignore") as f: text = f.read()
            if "theater.txt" not in text:
                with open(main, "a") as f: f.write("\nInclude: theater.txt\n")
        except OSError as ex: note.setText(f"EQ error: {ex}")
    screen.currentIndexChanged.connect(set_screen); eq.currentTextChanged.connect(set_eq)
    app.aboutToQuit.connect(lambda: set_eq("Off"))
    for key, w in (("monitor", screen), ("auto", auto), ("eq", eq)):
        win.saved[key] = w
        v = win.store.value(key)
        if v is None: continue
        if key == "auto": w.setChecked(str(v).lower() == "true")
        elif w.findText(v) >= 0: w.setCurrentText(v)

    # tray and shortcuts
    pix = QPixmap(64, 64); pix.fill(Qt.transparent)
    p = QPainter(pix); p.setBrush(QColor("#7c5cff")); p.drawEllipse(4, 4, 56, 56); p.end()
    win.setWindowIcon(QIcon(pix))
    tray = QSystemTrayIcon(QIcon(pix), win); menu = QMenu()
    def toggle():
        if win.timer.isActive(): win.timer.stop(); win.overlay.hide(); note.setText("Paused")
        else: win.timer.start(); note.setText("")
    menu.addAction("Open", win.showNormal); menu.addAction("On / Off", toggle)
    menu.addAction("Quit", win.close)
    tray.setContextMenu(menu); tray.show()
    tray.activated.connect(lambda r: win.showNormal() if r == QSystemTrayIcon.Trigger else None)
    hide.clicked.connect(win.hide); power.clicked.connect(lambda: toggle())

    state = {"keys": (False, False), "app": None, "n": 0}
    def loop():
        down = lambda k: bool(ctypes.windll.user32.GetAsyncKeyState(k) & 0x8000)
        mod = down(0x11) and down(0x12)
        keys = (mod and down(0x54), mod and down(0x50))
        if keys[0] and not state["keys"][0]: toggle()
        if keys[1] and not state["keys"][1]:
            win.preset.setCurrentIndex((win.preset.currentIndex() + 1) % win.preset.count())
        state["keys"] = keys; state["n"] += 1
        if auto.isChecked() and state["n"] % 20 == 0:
            now = active_app()
            if now and now != state["app"]: win.preset.setCurrentText(now); state["app"] = now
        if found:
            ip = found.pop(); find.setEnabled(True)
            if ip: win.ip.setText(ip)
            note.setText(f"Found: {ip}" if ip else "No WLED light found.")
        if win.isVisible() and state["n"] % 2 == 0: preview.update()
    timer = QTimer(win); timer.timeout.connect(loop); timer.start(50)
    win._extra = (tray, menu, timer)
