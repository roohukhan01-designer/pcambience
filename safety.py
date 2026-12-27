import os, sys, traceback, tempfile
from PySide6.QtCore import QLockFile, QTimer
from PySide6.QtWidgets import QMessageBox

LOG = os.path.join(os.path.expanduser("~"), "AmbientTheater-error.txt")
TEST = "--selftest" in sys.argv
shown = []

def hook(kind, value, tb):
    text = "".join(traceback.format_exception(kind, value, tb))
    with open(LOG, "a", encoding="utf-8") as f: f.write(text + "\n")
    if TEST:
        print(text, flush=True); os._exit(1)
    if not shown:
        shown.append(1)
        QMessageBox.critical(None, "Error", f"Send this file to fix the problem:\n{LOG}\n\n{value}")

def start():
    sys.excepthook = hook

def only_one():
    lock = QLockFile(os.path.join(tempfile.gettempdir(), "AmbientTheater.lock"))
    if not lock.tryLock(100):
        QMessageBox.information(None, "PC Ambient Theater", "The app is already open. Look near the clock.")
        sys.exit(0)
    return lock

def selftest(win, app):
    def done():
        win.grab().save("screenshot.png"); print("Self test OK"); win.close(); app.quit()
    if TEST: QTimer.singleShot(4000, done)
