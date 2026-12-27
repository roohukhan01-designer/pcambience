import sys, time, socket, threading, ctypes
import numpy as np
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPainter, QColor, QLinearGradient, QRadialGradient
from PySide6.QtWidgets import *
import core, extras
from PySide6.QtCore import QSettings
from PySide6.QtGui import QImage

# glow, vignette, bass, dimmer (0-100), fps
PRESETS = {"Cinema": (55, 45, 30, 25, 60), "Game": (60, 20, 50, 10, 60),
           "Night": (25, 55, 10, 45, 60)}

class Audio(threading.Thread):
    bass = 0.0; rms = 0.0; error = ""
    def run(self):
        try:
            import soundcard as sc
            ctypes.windll.ole32.CoInitializeEx(None, 0)
            mic = sc.get_microphone(sc.default_speaker().name, include_loopback=True)
            buf = np.zeros(4096)
            with mic.recorder(samplerate=48000, blocksize=1024) as rec:
                while True:
                    d = rec.record(numframes=1024).mean(axis=1)
                    buf = np.concatenate([buf[len(d):], d])
                    self.rms = float(np.sqrt(np.mean(d * d)))
                    self.bass = core.follow(self.bass, core.bass_level(buf, 48000))
        except Exception as ex:
            self.error = f"No audio: {ex}"

class Overlay(QWidget):
    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint |
                         Qt.Tool | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setGeometry(QApplication.primaryScreen().geometry())
        self.state = None
        # hide overlay from screen capture, or it would copy its own glow
        self.safe = bool(ctypes.windll.user32.SetWindowDisplayAffinity(int(self.winId()), 0x11))

    def paintEvent(self, _):
        if not self.state: return
        e, glow, vig, dim, bars = self.state
        p = QPainter(self); w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor(0, 0, 0, int(dim * 255)))
        v = QRadialGradient(w / 2, h / 2, max(w, h) * 0.65)
        v.setColorAt(0.55, QColor(0, 0, 0, 0)); v.setColorAt(1, QColor(0, 0, 0, int(vig * 220)))
        p.fillRect(self.rect(), v)
        if bars:
            b = max(0, int((h - w / 2.39) / 2))
            p.fillRect(0, 0, w, b, Qt.black); p.fillRect(0, h - b, w, b, Qt.black)
        img = core.glow_image(e, glow)
        q = QImage(img.data, img.shape[1], img.shape[0], img.shape[1] * 4, QImage.Format_RGBA8888)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawImage(self.rect(), q)

class App(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("PC Ambient Theater")
        f = QFormLayout(self)
        self.preset = QComboBox(); self.preset.addItems(PRESETS)
        f.addRow("Preset", self.preset)
        self.sl = {}
        for name in ("Glow", "Vignette", "Bass pulse", "Auto dimmer"):
            s = QSlider(Qt.Horizontal); s.setRange(0, 100); f.addRow(name, s); self.sl[name] = s
        self.screen_on = QCheckBox("Screen overlay"); self.screen_on.setChecked(True)
        self.bars = QCheckBox("Cinema black bars")
        self.ip = QLineEdit(placeholderText="example 192.168.1.50")
        self.com = QLineEdit(placeholderText="example COM3")
        self.count = QSpinBox(); self.count.setRange(1, 490); self.count.setValue(60)
        self.status = QLabel("Starting..."); self.status.setWordWrap(True)
        self.sat = QSlider(Qt.Horizontal); self.sat.setRange(50, 180); self.sat.setValue(100)
        self.con = QSlider(Qt.Horizontal); self.con.setRange(80, 130); self.con.setValue(100)
        self.rev = QCheckBox("Reverse LED direction")
        self.shift = QSpinBox(); self.shift.setRange(0, 489)
        self.kind = QComboBox(); self.kind.addItems(["Off", "Hue", "Nanoleaf"])
        self.sip = QLineEdit(); self.key_ = QLineEdit(); self.light = QSpinBox(); self.light.setRange(1, 99)
        self.pb = QPushButton("Pair (press the light button first)"); self.pb.clicked.connect(self.do_pair)
        for row in ((self.screen_on,), (self.bars,), ("WLED IP", self.ip),
                    ("Arduino port", self.com), ("LED count", self.count),
                    (self.rev,), ("LED start shift", self.shift),
                    ("Color boost", self.sat), ("Contrast", self.con),
                    ("Smart light", self.kind), ("Light IP", self.sip), ("Light key", self.key_),
                    ("Hue light number", self.light), (self.pb,), (self.status,),
                    ):
            f.addRow(*row)
        self.overlay = Overlay(); self.audio = Audio(daemon=True); self.audio.start()
        self.udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.serial = None; self.port = ""
        self.cam = None; self.grid = None; self.lum = 0.0; self.black_since = None
        self.timer = QTimer(); self.timer.timeout.connect(self.tick)
        self.preset.currentTextChanged.connect(self.use); self.use("Cinema")
        self.com.editingFinished.connect(self.open_serial)
        self.soft = None
        for w in (self.sat, self.con): w.valueChanged.connect(self.boost)
        self.store = QSettings("Roohu", "AmbientTheater")
        self.saved = {"preset": self.preset, **self.sl, "sat": self.sat, "con": self.con, "screen": self.screen_on,
            "bars": self.bars, "ip": self.ip, "com": self.com, "count": self.count, "rev": self.rev,
            "shift": self.shift, "kind": self.kind, "sip": self.sip, "key": self.key_, "light": self.light}
        for k, w in self.saved.items():
            v = self.store.value(k)
            if v is None: continue
            if isinstance(w, QComboBox): w.setCurrentText(v)
            elif isinstance(w, QCheckBox): w.setChecked(str(v).lower() == "true")
            elif isinstance(w, QLineEdit): w.setText(v)
            else: w.setValue(int(v))
        self.open_serial()

    def boost(self):
        try: extras.color_boost(self.sat.value() / 100, self.con.value() / 100)
        except Exception as ex: self.status.setText(f"Color boost error: {ex}")

    def do_pair(self):
        try: self.key_.setText(extras.pair(self.kind.currentText(), self.sip.text().strip()))
        except Exception as ex: QMessageBox.warning(self, "Pair failed", f"Press the light button, then try again.\n{ex}")

    def use(self, name):
        *vals, fps = PRESETS[name]
        for s, v in zip(self.sl.values(), vals): s.setValue(v)
        self.fps = fps; self.timer.start(1000 // fps)

    def open_serial(self):
        port = self.com.text().strip()
        if port == self.port: return
        if self.serial: self.serial.close()
        self.serial, self.port = None, port
        if port:
            try:
                import serial
                self.serial = serial.Serial(port, 115200, write_timeout=0.05)
            except Exception as ex:
                self.status.setText(f"Port error: {ex}"); self.port = ""

    def tick(self):
        t = time.perf_counter()
        try:
            if self.cam is None:
                import dxcam
                self.cam = dxcam.create(output_idx=getattr(self, "monitor", 0), output_color="RGB")
            frame = self.cam.grab()
        except Exception as ex:
            self.cam = None; self.status.setText(f"Capture error: {ex}"); return
        if frame is not None: self.grid = core.downscale(frame)
        if self.grid is None: return
        e = core.edges(self.grid)
        if self.soft and all(len(self.soft[k]) == len(e[k]) for k in e):
            e = {k: self.soft[k] + (e[k] - self.soft[k]) * 0.3 for k in e}
        self.soft = e
        self.lum += (float(self.grid.mean()) - self.lum) * 0.08
        glow, vig, bass, dim = (s.value() / 100 for s in self.sl.values())
        pulse = bass * self.audio.bass
        dimmer = dim * max(0.0, self.lum - 0.45) / 0.55
        self.leds({k: np.clip(v * (1 + pulse) * (1 - dimmer), 0, 1) for k, v in e.items()})

        show = self.screen_on.isChecked() and self.overlay.safe
        self.overlay.setVisible(show)
        if show:
            state = (e, min(1, glow * (1 + pulse)), vig, dimmer, self.bars.isChecked())
            key = np.concatenate([np.concatenate([e[k].ravel() for k in e]), state[1:]])
            # repaint only when something changed, to save CPU
            if not hasattr(self, "key") or len(key) != len(self.key) or np.abs(key - self.key).max() > 0.015:
                self.key = key; self.overlay.state = state; self.overlay.update()

        black = self.grid.max() < 0.02 and self.audio.rms > 0.005
        self.black_since = (self.black_since or t) if black else None
        ms = (time.perf_counter() - t) * 1000
        if black and t - self.black_since > 3:
            msg = "Black picture but sound is playing. Netflix, Prime Video and Disney+ block screen capture (DRM)."
        elif not self.overlay.safe:
            msg = "Overlay is off: needs Windows 10 (2004) or newer."
        else:
            msg = self.audio.error or f"Running. {ms:.1f} ms per frame, target {self.fps} FPS"
        self.status.setText(msg)
        wanted = 1000 // self.fps
        self.timer.setInterval(max(wanted, int(ms * 3)))   # slow down if PC is busy

    def leds(self, e):
        ip, n = self.ip.text().strip(), self.count.value()
        if self.kind.currentText() != "Off" and self.key_.text():
            rgb = np.concatenate(list(e.values())).mean(0)
            extras.send_smart(self.kind.currentText(), self.sip.text().strip(), self.key_.text(),
                              self.light.value(), [float(c) for c in rgb])
        if not ip and not self.serial: return
        c = core.led_colors(e, n)
        if self.rev.isChecked(): c = c[::-1]
        data = (np.roll(c, self.shift.value(), axis=0) * 255).astype(np.uint8).tobytes()
        try:
            if ip.count(".") == 3:
                self.udp.sendto(bytes([2, 2]) + data, (ip, 21324))     # WLED DRGB
            if self.serial:
                hi, lo = (n - 1) >> 8, (n - 1) & 255
                self.serial.write(b"Ada" + bytes([hi, lo, hi ^ lo ^ 0x55]) + data)  # Adalight
        except Exception as ex:
            self.status.setText(f"LED error: {ex}")

    def closeEvent(self, _):
        for k, w in self.saved.items():
            if isinstance(w, QComboBox): v = w.currentText()
            elif isinstance(w, QCheckBox): v = w.isChecked()
            elif isinstance(w, QLineEdit): v = w.text()
            else: v = w.value()
            self.store.setValue(k, v)
        self.timer.stop()
        try: extras.color_boost(1, 1)   # give the screen its normal colors back
        except Exception: pass
        QApplication.quit()

import safety
safety.start()
app = QApplication(sys.argv)
lock = safety.only_one()
win = App()
from more import upgrade
upgrade(win, app)
win.show()
safety.selftest(win, app)
sys.exit(app.exec())
