import ctypes
import ctypes.wintypes
import traceback
from pathlib import Path
from datetime import datetime

from PyQt5.QtWidgets import QWidget, QApplication
from PyQt5.QtCore import Qt, QRect, QTimer
from PyQt5.QtGui import QPainter, QColor, QPen, QPixmap, QFont

WDA_EXCLUDEFROMCAPTURE = 0x00000011

LOG_DIR = Path(__file__).parent

def log_error(context):
    tb = traceback.format_exc()
    if tb.strip() and tb != "NoneType: None\n":
        print(f"ERROR [{context}]: {tb}")
        try:
            log_path = LOG_DIR / "crash.log"
            with open(log_path, "a", encoding="utf-8") as f:
                f.write(f"\n--- ERROR [{context}] @ {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} ---\n")
                f.write(tb)
                f.write("\n")
        except Exception:
            pass


class ScreenCropper(QWidget):
    def __init__(self, callback=None):
        super().__init__()
        self.callback = callback
        self._start_pos = None
        self._end_pos = None
        self._selecting = False
        self._captured = False

        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.Tool |
            Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setCursor(Qt.CrossCursor)

        screen = QApplication.primaryScreen().geometry()
        self.setGeometry(screen)
        self.showFullScreen()

        self.raise_()
        self.activateWindow()

        QTimer.singleShot(100, self._exclude_from_capture)

    def _exclude_from_capture(self):
        try:
            hwnd = int(self.winId())
            ctypes.windll.user32.SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE)
        except Exception:
            log_error("cropper_exclude_from_capture")

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        screen = QApplication.primaryScreen().geometry()

        painter.fillRect(screen, QColor(0, 0, 0, 15))

        if self._start_pos and self._end_pos:
            rect = QRect(self._start_pos, self._end_pos).normalized()
            painter.setCompositionMode(QPainter.CompositionMode_Clear)
            painter.fillRect(rect, Qt.transparent)
            painter.setCompositionMode(QPainter.CompositionMode_SourceOver)

            pen = QPen(QColor(0, 120, 215, 80), 2)
            painter.setPen(pen)
            painter.drawRect(rect)

        painter.end()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._start_pos = event.pos()
            self._end_pos = event.pos()
            self._selecting = True
            self._captured = False
            self.update()

    def mouseMoveEvent(self, event):
        if self._selecting:
            self._end_pos = event.pos()
            self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self._selecting:
            self._selecting = False
            self._end_pos = event.pos()
            rect = QRect(self._start_pos, self._end_pos).normalized()
            if rect.width() > 10 and rect.height() > 10:
                self._captured = True
                self._capture_region(rect)
            else:
                self.close()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.close()

    def _capture_region(self, rect):
        try:
            self.hide()
            QApplication.processEvents()
            QApplication.processEvents()
            screen = QApplication.primaryScreen()
            full = screen.grabWindow(0)
            dpr = screen.devicePixelRatio()
            x = int(rect.x() * dpr)
            y = int(rect.y() * dpr)
            w = int(rect.width() * dpr)
            h = int(rect.height() * dpr)
            x = max(0, min(x, full.width() - 1))
            y = max(0, min(y, full.height() - 1))
            w = min(w, full.width() - x)
            h = min(h, full.height() - y)
            pixmap = full.copy(x, y, w, h)
            if self.callback:
                self.callback(pixmap)
        except Exception as e:
            log_error("capture_region")
            print(f"Capture error: {e}")
        finally:
            self.close()

    def closeEvent(self, event):
        if not self._captured and self.callback:
            self.callback(None)
        super().closeEvent(event)
