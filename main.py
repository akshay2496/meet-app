import sys
import os
import ctypes
import traceback
import threading
from pathlib import Path
from datetime import datetime

from PyQt5.QtWidgets import QApplication, QMessageBox
from PyQt5.QtCore import Qt

from window import MeetingAssistantWindow
from config import GROQ_API_KEYS

LOG_DIR = Path(__file__).parent


def set_dpi_awareness():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def log_crash(tb_str):
    try:
        log_path = LOG_DIR / "crash.log"
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(f"\n{'='*60}\n")
            f.write(f"CRASH @ {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"{'='*60}\n")
            f.write(tb_str)
            f.write("\n")
    except Exception:
        pass


def excepthook(exc_type, exc_value, exc_tb):
    tb = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
    print(f"CRASH: {tb}")
    log_crash(tb)
    QMessageBox.critical(None, "App Error", f"Something went wrong:\n\n{str(exc_value)}\n\nThe app will close.")


def thread_excepthook(args):
    tb = "".join(traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback))
    print(f"THREAD CRASH: {tb}")
    log_crash(tb)


def main():
    set_dpi_awareness()
    sys.excepthook = excepthook
    threading.excepthook = thread_excepthook

    if not GROQ_API_KEYS:
        app = QApplication(sys.argv)
        QMessageBox.critical(None, "Configuration Error", 
            "GROQ_API_KEY not set!\n\nCopy .env.example to .env and add your API key(s).\n\n")
        sys.exit(1)
    print(f"Loaded {len(GROQ_API_KEYS)} API key(s)")

    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setQuitOnLastWindowClosed(False)

    env_path = Path(__file__).parent / ".env"
    if not env_path.exists():
        example_path = Path(__file__).parent / ".env"
        if not env_path.exists() and example_path.exists():
            print("No .env file found. Copy .env.example to .env and add your API key")

    window = MeetingAssistantWindow()

    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
