import ctypes
import ctypes.wintypes
import sys
import time as _time
import traceback
from datetime import datetime
from pathlib import Path

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout,
    QHBoxLayout, QPushButton, QTextEdit, QPlainTextEdit, QLabel,
    QComboBox, QLineEdit, QCheckBox, QSlider,
    QFileDialog, QFrame, QGraphicsDropShadowEffect, QSizeGrip,
    QSystemTrayIcon, QMenu, QAction
)
from PyQt5.QtCore import Qt, QThread, pyqtSignal, QTimer, QAbstractNativeEventFilter, QPoint, QRect, QSize, QPropertyAnimation, QEasingCurve
from PyQt5.QtGui import QFont, QPalette, QColor, QIcon, QCursor, QPixmap, QPainter, QPen
import numpy as np
import sounddevice as sd

from audio import AudioCapture
from ai import MeetingAI
from cropper import ScreenCropper
from local_ocr import ocr_bytes
from config import SAMPLE_RATE, CHUNK_DURATION, SILENCE_DURATION, MIN_AUDIO_SECONDS, MAX_AUDIO_SECONDS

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

WDA_EXCLUDEFROMCAPTURE = 0x00000011
WDA_MONITOR = 0x00000001
WDA_NONE = 0x00000000
WS_EX_NOACTIVATE = 0x08000000
USER32 = ctypes.windll.user32
WM_HOTKEY = 0x0312
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_WIN = 0x0008
HOTKEY_ID = 1
HOTKEY_ID_CROP = 2

STYLE = """
QMainWindow {
    background: transparent;
}
QWidget#mainContainer {
    background-color: rgba(18, 18, 24, 180);
    border-radius: 12px;
    border: 1px solid rgba(60, 60, 80, 100);
}
QLabel {
    color: #ccc;
    background: transparent;
}
QLabel#titleLabel {
    color: #fff;
    font-size: 18px;
    font-weight: bold;
    padding: 8px 0;
}
QLabel#sectionLabel {
    color: #888;
    font-size: 12px;
    font-weight: bold;
    text-transform: uppercase;
    padding-top: 2px;
}
QLabel#statusLabel {
    color: #888;
    font-size: 13px;
}
QLabel#statusRecording {
    color: #ff5252;
    font-size: 13px;
    font-weight: bold;
}
QLabel#fileLoaded {
    color: #4caf50;
    font-size: 12px;
}
QLabel#fileEmpty {
    color: #666;
    font-size: 12px;
}
QPushButton#modeBtn {
    background-color: rgba(40, 40, 55, 200);
    color: #888;
    border: 1px solid rgba(80, 80, 100, 150);
    padding: 8px 20px;
    border-radius: 6px;
    font-size: 13px;
    font-weight: bold;
}
QPushButton#modeBtn:hover {
    background-color: rgba(50, 50, 70, 220);
    color: #aaa;
}
QPushButton#modeBtn:checked {
    background-color: rgba(0, 120, 215, 220);
    color: white;
    border: 1px solid rgba(0, 150, 255, 180);
}
QPushButton#uploadResumeBtn {
    background-color: rgba(30, 90, 50, 200);
    color: #8f8;
    border: 1px solid rgba(50, 150, 80, 150);
    padding: 6px 12px;
    border-radius: 4px;
    font-size: 12px;
}
QPushButton#uploadResumeBtn:hover {
    background-color: rgba(40, 120, 60, 230);
}
QPushButton#uploadJdBtn {
    background-color: rgba(120, 60, 10, 200);
    color: #fa0;
    border: 1px solid rgba(180, 100, 30, 150);
    padding: 6px 12px;
    border-radius: 4px;
    font-size: 12px;
}
QPushButton#uploadJdBtn:hover {
    background-color: rgba(150, 80, 20, 230);
}
QPushButton#startBtn {
    background-color: rgba(0, 100, 180, 220);
    color: white;
    border: none;
    padding: 8px 20px;
    border-radius: 6px;
    font-size: 13px;
    font-weight: bold;
}
QPushButton#startBtn:hover {
    background-color: rgba(0, 120, 215, 240);
}
QPushButton#stopBtn {
    background-color: rgba(200, 40, 40, 220);
    color: white;
    border: none;
    padding: 8px 20px;
    border-radius: 6px;
    font-size: 13px;
    font-weight: bold;
}
QPushButton#stopBtn:hover {
    background-color: rgba(220, 50, 50, 240);
}
QPushButton#clearBtn {
    background-color: rgba(50, 50, 65, 200);
    color: #aaa;
    border: 1px solid rgba(80, 80, 100, 150);
    padding: 6px 14px;
    border-radius: 4px;
    font-size: 12px;
}
QPushButton#clearBtn:hover {
    background-color: rgba(70, 70, 90, 220);
}
QPushButton#askBtn, QPushButton#cropBtn, QPushButton#pasteBtn {
    background-color: rgba(0, 100, 180, 220);
    color: white;
    border: none;
    padding: 8px 16px;
    border-radius: 4px;
    font-size: 13px;
    font-weight: bold;
    min-height: 28px;
}
QPushButton#askBtn:hover, QPushButton#cropBtn:hover, QPushButton#pasteBtn:hover {
    background-color: rgba(0, 120, 215, 240);
}
QTextEdit {
    background-color: rgba(12, 12, 18, 150);
    border: 1px solid rgba(50, 50, 70, 100);
    border-radius: 6px;
    padding: 6px;
    color: #ddd;
    font-family: Consolas;
    font-size: 12px;
}
QLineEdit {
    background-color: rgba(12, 12, 18, 150);
    border: 1px solid rgba(50, 50, 70, 100);
    border-radius: 6px;
    padding: 8px;
    color: #ddd;
    font-size: 13px;
}
QLineEdit:focus {
    border: 1px solid rgba(0, 120, 215, 200);
}
QCheckBox {
    color: #aaa;
    background: transparent;
    font-size: 12px;
}
QCheckBox::indicator {
    width: 14px;
    height: 14px;
    border-radius: 3px;
    border: 1px solid rgba(80, 80, 100, 200);
    background-color: rgba(30, 30, 45, 200);
}
QCheckBox::indicator:checked {
    background-color: rgba(0, 120, 215, 220);
    border: 1px solid rgba(0, 150, 255, 180);
}
QScrollBar:vertical {
    background: rgba(20, 20, 30, 100);
    width: 8px;
    border-radius: 4px;
}
QScrollBar::handle:vertical {
    background: rgba(80, 80, 100, 150);
    border-radius: 4px;
    min-height: 20px;
}
"""


class CropOcrThread(QThread):
    result_ready = pyqtSignal(str, str)

    def __init__(self, ai, pixmap):
        super().__init__()
        self.ai = ai
        self.pixmap = pixmap

    def run(self):
        try:
            text = self._local_ocr()
            error = ""
            if not text:
                text, error = self.ai.extract_text_from_image(self.pixmap)
            self.result_ready.emit(text or "", error or "")
        except Exception as e:
            self.result_ready.emit("", f"OCR error: {e}")

    def _local_ocr(self):
        try:
            from PyQt5.QtCore import QBuffer, QIODevice
            buffer = QBuffer()
            buffer.open(QIODevice.WriteOnly)
            self.pixmap.save(buffer, "PNG")
            buffer.close()
            return ocr_bytes(bytes(buffer.data()))
        except Exception:
            return ""


class CursorOverlay(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.Tool |
            Qt.WindowStaysOnTopHint | Qt.WindowTransparentForInput
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.resize(22, 22)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._track_mouse)

    def _track_mouse(self):
        try:
            pt = ctypes.wintypes.POINT()
            USER32.GetCursorPos(ctypes.byref(pt))
            self.move(pt.x - 11, pt.y - 11)
            self.raise_()
        except Exception:
            pass

    def paintEvent(self, event):
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setPen(QPen(QColor(255, 255, 255, 200), 1.5))
            painter.setBrush(QColor(0, 140, 255, 180))
            painter.drawEllipse(2, 2, 18, 18)
            painter.setBrush(QColor(255, 255, 255, 230))
            painter.drawEllipse(7, 7, 8, 8)
        finally:
            painter.end()

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(50, self._exclude_from_capture)

    def _exclude_from_capture(self):
        try:
            hwnd = int(self.winId())
            USER32.SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE)
        except Exception:
            log_error("cursor_overlay_exclude")


class WinEventFilter(QAbstractNativeEventFilter):
    def __init__(self, window):
        super().__init__()
        self.window = window

    def nativeEventFilter(self, eventType, message):
        try:
            if eventType == b"windows_generic_MSG":
                msg = ctypes.wintypes.MSG.from_address(int(message))
                if msg.message == WM_HOTKEY:
                    if msg.wParam == HOTKEY_ID:
                        self.window.toggle_visibility()
                        return True, 0
                    elif msg.wParam == HOTKEY_ID_CROP:
                        self.window.start_cropper()
                        return True, 0
        except Exception:
            log_error("nativeEventFilter")
        return False, 0


class AudioProcessThread(QThread):
    transcription_ready = pyqtSignal(str)
    question_generating = pyqtSignal(str)
    question_chunk = pyqtSignal(str, str)
    question_done = pyqtSignal(str, str)
    error_occurred = pyqtSignal(str)
    auto_stop_requested = pyqtSignal()

    def __init__(self, audio_capture, ai):
        super().__init__()
        self.audio_capture = audio_capture
        self.ai = ai
        self.is_running = True
        self.auto_answer = True
        self._last_auto_q = ""

    def is_silence(self, audio_data):
        vol = float(np.abs(audio_data).mean())
        max_vol = float(np.abs(audio_data).max())
        return vol < 0.0003 and max_vol < 0.005

    def _is_duplicate(self, text):
        if not self._last_auto_q:
            return False
        a = text.lower().strip(",.!? \t").rstrip(",.!? \t")
        b = self._last_auto_q.lower().strip(",.!? \t").rstrip(",.!? \t")
        return a == b or a.startswith(b) or b.startswith(a)

    def _dedup_text(self, text):
        words = text.split()
        if len(words) < 4:
            return text
        half = len(words) // 2
        first = " ".join(words[:half])
        second = " ".join(words[half:])
        if first.lower().strip(",.!?") == second.lower().strip(",.!?"):
            return first
        third = len(words) // 3
        if third > 1:
            part = " ".join(words[:third])
            if all(" ".join(words[i:i+third]).lower() == part.lower() for i in range(third, len(words)-third+1, third)):
                return part
        return text

    def run(self):
        accumulated = np.array([])
        silence_chunks = 0
        silence_limit = int(SILENCE_DURATION / 0.1)
        min_samples = SAMPLE_RATE * MIN_AUDIO_SECONDS
        max_samples = SAMPLE_RATE * MAX_AUDIO_SECONDS
        started_ok = False
        while self.is_running:
            try:
                if self.audio_capture._is_recording_check():
                    started_ok = True
                    new_audio = self.audio_capture.get_new_audio(clear_old=True)
                    if len(new_audio) > 0:
                        accumulated = np.concatenate([accumulated, new_audio.flatten()])

                    if len(accumulated) >= min_samples:
                        last_chunk = accumulated[-int(SAMPLE_RATE * 0.2):] if len(accumulated) > int(SAMPLE_RATE * 0.2) else accumulated
                        if self.is_silence(last_chunk):
                            silence_chunks += 1
                        else:
                            silence_chunks = 0

                        if silence_chunks >= silence_limit or len(accumulated) >= max_samples:
                            audio_to_process = accumulated
                            accumulated = np.array([])
                            silence_chunks = 0
                            vol = float(np.abs(audio_to_process).mean())
                            max_vol = float(np.abs(audio_to_process).max())
                            if vol > 0.001:
                                print(f"Audio: vol={vol:.4f} max={max_vol:.4f} len={len(audio_to_process)/SAMPLE_RATE:.1f}s")
                            if vol > 0.001 and self.is_running:
                                try:
                                    text = self.ai.transcribe_audio(audio_to_process)
                                    if text and len(text.strip()) > 2 and self.is_running:
                                        text = self._dedup_text(text)
                                        self.ai.add_to_transcript(text)
                                        self.transcription_ready.emit(text)
                                        if self.auto_answer and self.ai.is_question(text) and self.is_running:
                                            if not self._is_duplicate(text):
                                                self._last_auto_q = text
                                                self.question_generating.emit(text)
                                                full_answer = ""
                                                for chunk in self.ai.ask_question_stream(text):
                                                    if not self.is_running:
                                                        break
                                                    full_answer += chunk
                                                    self.question_chunk.emit(text, full_answer)
                                                if full_answer and self.is_running:
                                                    self.question_done.emit(text, full_answer)
                                            else:
                                                print(f"Skipping duplicate: {text[:60]}")
                                except Exception:
                                    log_error("AudioProcessThread.process")
                else:
                    if started_ok:
                        print("Audio capture stopped unexpectedly")
                        self.auto_stop_requested.emit()
                        self.is_running = False

                self.msleep(100)
            except Exception as e:
                log_error("AudioProcessThread.run")
                self.error_occurred.emit(str(e))


class AskQuestionThread(QThread):
    answer_ready = pyqtSignal(str, str)
    error_occurred = pyqtSignal(str)

    def __init__(self, ai, question):
        super().__init__()
        self.ai = ai
        self.question = question

    def run(self):
        try:
            answer = self.ai.ask_question(self.question)
            self.answer_ready.emit(self.question, answer)
        except Exception as e:
            log_error("AskQuestionThread.run")
            self.error_occurred.emit(str(e))


class DragWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._drag_pos = None
        self.setCursor(Qt.SizeAllCursor)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_pos = event.globalPos() - self.window().frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if self._drag_pos and event.buttons() & Qt.LeftButton:
            self.window().move(event.globalPos() - self._drag_pos)
            event.accept()

    def mouseReleaseEvent(self, event):
        self._drag_pos = None
        event.accept()

    def mouseDoubleClickEvent(self, event):
        w = self.window()
        if w.isMaximized():
            w.showNormal()
        else:
            w.showMaximized()


class MeetingAssistantWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.audio_capture = AudioCapture()
        self.ai = MeetingAI()
        self.audio_thread = None
        self.is_recording = False
        self._switching_mode = False
        self._closing = False
        self._last_click_time = 0
        self._ask_thread = None
        self._typing_timer = None
        self._stream_q = ""
        self._stream_a = ""
        self._stream_lock = __import__('threading').Lock()
        self._stream_update_needed = False
        self._stream_update_timer = QTimer()
        self._stream_update_timer.setInterval(120)
        self._stream_update_timer.timeout.connect(self._flush_stream_update)
        self._qa_entries = []
        self.mode = "you"
        self.you_device = None
        self.your_device = None
        self._opacity = 0.90
        self._stealth_mode = False
        self._hide_cursor = False
        self._interview_safe = True
        self._cursor_overlay = None
        self.init_ui()
        self.detect_devices()
        self.set_capture_affinity(self._interview_safe)
        self.register_hotkey()
        self.volume_timer = QTimer()
        self.volume_timer.timeout.connect(self.update_volume_display)
        self.volume_timer.start(200)
        self._setup_tray()
        self.setWindowOpacity(self._opacity)
        if self._stealth_mode:
            self.setWindowOpacity(0.0)
            self.status_label.setText("Stealth mode")

    def init_ui(self):
        self.setWindowTitle("Utility Window")
        screen = QApplication.primaryScreen().geometry()
        w = min(int(screen.width() * 0.45), 900)
        h = int(screen.height() * 0.65)
        x = (screen.width() - w) // 2
        y = (screen.height() - h) // 2
        self.setGeometry(x, y, w, h)
        self.setMinimumSize(500, 400)
        self.apply_font_scale("Medium")

        central = QWidget()
        central.setObjectName("mainContainer")
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setSpacing(4)
        layout.setContentsMargins(14, 4, 14, 6)

        title_bar = QHBoxLayout()
        title_bar.setContentsMargins(0, 0, 0, 0)
        title_bar.setSpacing(0)
        
        title_drag = DragWidget()
        title_drag.setFixedHeight(44)
        title_drag_layout = QHBoxLayout(title_drag)
        title_drag_layout.setContentsMargins(10, 4, 4, 4)
        title_drag_layout.setSpacing(6)
        
        title = QLabel("Meeting Assistant")
        title.setObjectName("titleLabel")
        title.setWordWrap(False)
        title_drag_layout.addWidget(title, 1)

        self.size_combo = QComboBox()
        self.size_combo.addItems(["Small", "Medium", "Large", "Big"])
        self.size_combo.setCurrentText("Medium")
        self.size_combo.setFixedWidth(80)
        self.size_combo.setStyleSheet("""
            QComboBox {
                background-color: rgba(40, 40, 55, 200);
                color: #aaa; border: 1px solid rgba(80, 80, 100, 150);
                border-radius: 4px; font-size: 10px; padding: 2px 4px;
            }
            QComboBox:hover { border: 1px solid rgba(0, 120, 215, 200); }
            QComboBox::dropdown { border: none; width: 16px; }
            QComboBox QAbstractItemView {
                background-color: rgba(30, 30, 45, 240);
                color: #ccc; border: 1px solid rgba(60, 60, 80, 150);
                selection-background-color: rgba(0, 120, 215, 200);
            }
        """)
        self.size_combo.currentTextChanged.connect(self.change_size)
        title_drag_layout.addWidget(self.size_combo)
        
        title_drag_layout.addStretch()
        
        minimize_btn = QPushButton("_")
        minimize_btn.setFixedSize(28, 28)
        minimize_btn.setStyleSheet("""
            QPushButton {
                background-color: rgba(50, 50, 65, 200);
                color: #aaa; border: none; border-radius: 4px;
                font-size: 12px; font-weight: bold;
            }
            QPushButton:hover { background-color: rgba(80, 80, 100, 200); }
        """)
        minimize_btn.clicked.connect(self.showMinimized)
        title_drag_layout.addWidget(minimize_btn)

        close_btn = QPushButton("X")
        close_btn.setFixedSize(28, 28)
        close_btn.setStyleSheet("""
            QPushButton {
                background-color: rgba(200, 40, 40, 200);
                color: white; border: none; border-radius: 4px;
                font-size: 12px; font-weight: bold;
            }
            QPushButton:hover { background-color: rgba(220, 50, 50, 240); }
        """)
        close_btn.clicked.connect(self.close_app)
        title_drag_layout.addWidget(close_btn)
        
        title_bar.addWidget(title_drag)
        layout.addLayout(title_bar)

        separator1 = QFrame()
        separator1.setFrameShape(QFrame.HLine)
        separator1.setStyleSheet("background-color: rgba(60, 60, 80, 100); max-height: 1px;")
        layout.addWidget(separator1)

        status_row = QHBoxLayout()
        self.status_label = QLabel("Stopped")
        self.status_label.setObjectName("statusLabel")
        status_row.addWidget(self.status_label)
        self.volume_bar = QLabel("[" + "-" * 20 + "]")
        self.volume_bar.setStyleSheet("color: #444; font-family: Consolas; font-size: 10px; background: transparent;")
        status_row.addWidget(self.volume_bar)
        status_row.addStretch()
        layout.addLayout(status_row)

        mode_label = QLabel("MODE")
        mode_label.setObjectName("sectionLabel")
        layout.addWidget(mode_label)

        mode_row = QHBoxLayout()
        mode_row.setSpacing(8)

        self.you_btn = QPushButton("YOU (Mic)")
        self.you_btn.setObjectName("modeBtn")
        self.you_btn.setCheckable(True)
        self.you_btn.setChecked(True)
        self.you_btn.clicked.connect(lambda: self.set_mode("you"))
        mode_row.addWidget(self.you_btn)

        self.he_btn = QPushButton("HE (Speaker)")
        self.he_btn.setObjectName("modeBtn")
        self.he_btn.setCheckable(True)
        self.he_btn.setChecked(False)
        self.he_btn.clicked.connect(lambda: self.set_mode("he"))
        mode_row.addWidget(self.he_btn)

        layout.addLayout(mode_row)

        stealth_row = QHBoxLayout()
        stealth_row.setSpacing(8)
        stealth_row.setContentsMargins(0, 0, 0, 0)

        self.stealth_cb = QCheckBox("Stealth (hidden)")
        self.stealth_cb.setChecked(self._stealth_mode)
        self.stealth_cb.toggled.connect(self.toggle_stealth)
        stealth_row.addWidget(self.stealth_cb)

        self.stealth_input_cb = QCheckBox("Hide typing")
        self.stealth_input_cb.setChecked(True)
        self.stealth_input_cb.toggled.connect(self.toggle_stealth_input)
        stealth_row.addWidget(self.stealth_input_cb)

        self.hide_cursor_cb = QCheckBox("Hide cursor")
        self.hide_cursor_cb.setChecked(self._hide_cursor)
        self.hide_cursor_cb.toggled.connect(self.toggle_hide_cursor)
        stealth_row.addWidget(self.hide_cursor_cb)

        self.interview_safe_cb = QCheckBox("Interview Safe Mode")
        self.interview_safe_cb.setToolTip(
            "Keep ON during an AI interview. The app won't steal focus and is hidden from "
            "screen capture, so the interview can't detect you using it. "
            "Turn OFF when you want to type into the app normally."
        )
        self.interview_safe_cb.setChecked(self._interview_safe)
        self.interview_safe_cb.toggled.connect(self.toggle_interview_safe)
        stealth_row.addWidget(self.interview_safe_cb)

        opacity_label = QLabel("Opacity:")
        opacity_label.setStyleSheet("color: #888; font-size: 10px; background: transparent;")
        stealth_row.addWidget(opacity_label)

        self.opacity_slider = QSlider(Qt.Horizontal)
        self.opacity_slider.setRange(0, 100)
        self.opacity_slider.setValue(int(self._opacity * 100))
        self.opacity_slider.setFixedWidth(80)
        self.opacity_slider.valueChanged.connect(self.change_opacity)
        self.opacity_slider.setStyleSheet("""
            QSlider::groove:horizontal {
                background: rgba(50,50,70,150);
                height: 4px; border-radius: 2px;
            }
            QSlider::handle:horizontal {
                background: rgba(0,120,215,220);
                width: 10px; height: 10px;
                margin: -3px 0; border-radius: 5px;
            }
        """)
        stealth_row.addWidget(self.opacity_slider)

        self.opacity_val_label = QLabel(f"{int(self._opacity * 100)}%")
        self.opacity_val_label.setStyleSheet("color: #888; font-size: 10px; background: transparent;")
        self.opacity_val_label.setFixedWidth(28)
        stealth_row.addWidget(self.opacity_val_label)

        stealth_row.addStretch()
        layout.addLayout(stealth_row)

        docs_label = QLabel("DOCUMENTS")
        docs_label.setObjectName("sectionLabel")
        layout.addWidget(docs_label)

        docs_row = QHBoxLayout()
        docs_row.setSpacing(4)

        self.resume_btn = QPushButton("Resume")
        self.resume_btn.setObjectName("uploadResumeBtn")
        self.resume_btn.clicked.connect(self.upload_resume)
        docs_row.addWidget(self.resume_btn)

        self.resume_label = QLabel("No file")
        self.resume_label.setObjectName("fileEmpty")
        self.resume_label.setMaximumWidth(60)
        docs_row.addWidget(self.resume_label)

        self.jd_btn = QPushButton("JD")
        self.jd_btn.setObjectName("uploadJdBtn")
        self.jd_btn.clicked.connect(self.upload_jd)
        docs_row.addWidget(self.jd_btn)

        self.jd_label = QLabel("No file")
        self.jd_label.setObjectName("fileEmpty")
        self.jd_label.setMaximumWidth(60)
        docs_row.addWidget(self.jd_label)

        docs_row.addSpacing(6)

        self.record_btn = QPushButton("START")
        self.record_btn.setObjectName("startBtn")
        self.record_btn.clicked.connect(self.toggle_recording)
        docs_row.addWidget(self.record_btn)

        self.auto_ans_cb = QCheckBox("Auto")
        self.auto_ans_cb.setChecked(True)
        docs_row.addWidget(self.auto_ans_cb)

        self.clear_btn = QPushButton("Clear")
        self.clear_btn.setObjectName("clearBtn")
        self.clear_btn.clicked.connect(self.clear_all)
        docs_row.addWidget(self.clear_btn)

        layout.addLayout(docs_row)

        profile_code_row = QHBoxLayout()
        profile_code_row.setSpacing(8)
        profile_code_row.setContentsMargins(0, 0, 0, 0)

        profile_col = QVBoxLayout()
        profile_col.setContentsMargins(0, 0, 0, 0)
        profile_col.setSpacing(2)
        profile_label = QLabel("JOB PROFILE")
        profile_label.setObjectName("sectionLabel")
        profile_col.addWidget(profile_label)
        profile_input_row = QHBoxLayout()
        profile_input_row.setSpacing(4)
        profile_input_row.setContentsMargins(0, 0, 0, 0)
        self.profile_input = QLineEdit()
        self.profile_input.setPlaceholderText("e.g. Web Developer...")
        profile_input_row.addWidget(self.profile_input, 1)
        self.set_profile_btn = QPushButton("Set")
        self.set_profile_btn.setObjectName("setBtn")
        self.set_profile_btn.clicked.connect(self.set_job_profile)
        profile_input_row.addWidget(self.set_profile_btn, 0)
        profile_col.addLayout(profile_input_row)
        profile_code_row.addLayout(profile_col, 1)

        self.code_widget = QWidget()
        self.code_widget.setObjectName("codeWidget")
        code_col = QVBoxLayout(self.code_widget)
        code_col.setContentsMargins(0, 0, 0, 0)
        code_col.setSpacing(2)
        code_label = QLabel("CODE CONTEXT")
        code_label.setObjectName("sectionLabel")
        code_col.addWidget(code_label)
        code_input_row = QHBoxLayout()
        code_input_row.setSpacing(4)
        code_input_row.setContentsMargins(0, 0, 0, 0)
        self.code_input = QPlainTextEdit()
        self.code_input.setPlaceholderText("Paste code...")
        self.code_input.setFixedHeight(80)
        code_input_row.addWidget(self.code_input, 1)
        self.set_code_btn = QPushButton("Set")
        self.set_code_btn.setObjectName("setBtn")
        self.set_code_btn.clicked.connect(self.set_code_context)
        code_input_row.addWidget(self.set_code_btn, 0, Qt.AlignBottom)
        code_col.addLayout(code_input_row)
        profile_code_row.addWidget(self.code_widget, 1)

        layout.addLayout(profile_code_row)

        qa_ask_row = QHBoxLayout()
        qa_ask_row.setSpacing(8)

        qa_col = QVBoxLayout()
        qa_label = QLabel("Q&A (Auto Detected)")
        qa_label.setObjectName("sectionLabel")
        qa_col.addWidget(qa_label)

        self.qa_area = QTextEdit()
        self.qa_area.setReadOnly(True)
        self.qa_area.setMinimumHeight(200)
        qa_col.addWidget(self.qa_area)
        qa_ask_row.addLayout(qa_col, 1)

        self.ask_widget = QWidget()
        self.ask_widget.setObjectName("askWidget")
        ask_col = QVBoxLayout(self.ask_widget)
        ask_col.setContentsMargins(0, 0, 0, 0)
        ask_label = QLabel("ASK A QUESTION")
        ask_label.setObjectName("sectionLabel")
        ask_col.addWidget(ask_label)

        ask_input_row = QHBoxLayout()
        ask_input_row.setSpacing(4)

        self.question_input = QTextEdit()
        self.question_input.setPlaceholderText("Type your question here...")
        self.question_input.setMinimumHeight(40)
        self.question_input.setMaximumHeight(120)
        ask_input_row.addWidget(self.question_input, 1)

        btn_col = QVBoxLayout()
        btn_col.setSpacing(4)
        btn_col.setContentsMargins(0, 0, 0, 0)

        paste_ask_btn = QPushButton("Paste")
        paste_ask_btn.setObjectName("pasteBtn")
        paste_ask_btn.clicked.connect(self.paste_and_ask)
        btn_col.addWidget(paste_ask_btn)

        self.crop_btn = QPushButton("Crop")
        self.crop_btn.setObjectName("cropBtn")
        self.crop_btn.clicked.connect(self.start_cropper)
        btn_col.addWidget(self.crop_btn)

        self.ask_btn = QPushButton("Ask")
        self.ask_btn.setObjectName("askBtn")
        self.ask_btn.clicked.connect(self.ask_question)
        btn_col.addWidget(self.ask_btn)

        ask_input_row.addLayout(btn_col, 0)
        ask_col.addLayout(ask_input_row)

        self.manual_answer_area = QTextEdit()
        self.manual_answer_area.setReadOnly(True)
        ask_col.addWidget(self.manual_answer_area)
        qa_ask_row.addWidget(self.ask_widget, 1)

        layout.addLayout(qa_ask_row, 1)

        hint = QLabel("Ctrl+Alt+M show/hide  |  Ctrl+Alt+C crop text")
        hint.setObjectName("hintLabel")
        hint.setAlignment(Qt.AlignCenter)
        layout.addWidget(hint)

        grip_layout = QHBoxLayout()
        grip_layout.setContentsMargins(0, 0, 0, 0)
        grip_layout.addStretch()
        grip = QSizeGrip(self)
        grip.setFixedSize(16, 16)
        grip.setStyleSheet("background: transparent;")
        grip_layout.addWidget(grip)
        layout.addLayout(grip_layout)

        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.Tool |
            Qt.WindowStaysOnTopHint |
            Qt.WindowCloseButtonHint | Qt.WindowMinimizeButtonHint
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self._hide_from_taskbar()

    def _hide_from_taskbar(self):
        try:
            hwnd = int(self.winId())
            GWL_EXSTYLE = -20
            WS_EX_TOOLWINDOW = 0x00000080
            WS_EX_APPWINDOW = 0x00040000
            user32 = ctypes.windll.user32
            style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            style = style | WS_EX_TOOLWINDOW
            style = style & ~WS_EX_APPWINDOW
            if self._interview_safe:
                style = style | WS_EX_NOACTIVATE
            else:
                style = style & ~WS_EX_NOACTIVATE
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style)
        except Exception:
            log_error("_hide_from_taskbar")

    def toggle_interview_safe(self, enabled):
        self._interview_safe = enabled
        self._hide_from_taskbar()
        self.set_capture_affinity(enabled)

    def set_capture_affinity(self, enabled):
        try:
            hwnd = int(self.winId())
            USER32.SetWindowDisplayAffinity(
                hwnd, WDA_EXCLUDEFROMCAPTURE if enabled else WDA_NONE
            )
        except Exception:
            log_error("set_capture_affinity")

    def change_size(self, size):
        screen = QApplication.primaryScreen().geometry()
        ratios = {
            "Small": (0.35, 0.5),
            "Medium": (0.45, 0.65),
            "Large": (0.55, 0.75),
            "Big": (0.7, 0.85)
        }
        wr, hr = ratios.get(size, (0.45, 0.65))
        w = int(screen.width() * wr)
        h = int(screen.height() * hr)
        x = (screen.width() - w) // 2
        y = (screen.height() - h) // 2
        self.setGeometry(x, y, w, h)
        self.apply_font_scale(size)

    def apply_font_scale(self, size):
        scales = {
            "Small": {"title": 16, "section": 11, "btn": 11, "text": 11, "input": 12, "hint": 10},
            "Medium": {"title": 18, "section": 12, "btn": 12, "text": 12, "input": 13, "hint": 11},
            "Large": {"title": 22, "section": 14, "btn": 14, "text": 14, "input": 15, "hint": 12},
            "Big": {"title": 26, "section": 16, "btn": 16, "text": 16, "input": 17, "hint": 14}
        }
        s = scales.get(size, scales["Medium"])
        st = "font-family: Arial;"
        ss = []
        ss.append(f"QMainWindow {{ background: transparent; }}")
        ss.append(f"QWidget#mainContainer {{ background-color: rgba(18,18,24,180); border-radius: 12px; border: 1px solid rgba(60,60,80,100); }}")
        ss.append(f"QLabel {{ color: #ccc; background: transparent; font-size: {s['section']}px; {st} }}")
        ss.append(f"QLabel#titleLabel {{ color: #fff; font-size: {s['title']}px; font-weight: bold; padding: 8px 0; {st} }}")
        ss.append(f"QLabel#sectionLabel {{ color: #888; font-size: {s['section']}px; font-weight: bold; text-transform: uppercase; padding-top: 2px; {st} }}")
        ss.append(f"QLabel#statusLabel {{ color: #888; font-size: {s['section']}px; {st} }}")
        ss.append(f"QLabel#statusRecording {{ color: #ff5252; font-size: {s['section']}px; font-weight: bold; {st} }}")
        ss.append(f"QLabel#fileLoaded {{ color: #4caf50; font-size: {s['btn']}px; {st} }}")
        ss.append(f"QLabel#fileEmpty {{ color: #666; font-size: {s['btn']}px; {st} }}")
        ss.append(f"QPushButton#modeBtn {{ background-color: rgba(40,40,55,200); color: #888; border: 1px solid rgba(80,80,100,150); padding: 8px 20px; border-radius: 6px; font-size: {s['btn']}px; font-weight: bold; {st} }}")
        ss.append(f"QPushButton#modeBtn:hover {{ background-color: rgba(50,50,70,220); color: #aaa; }}")
        ss.append(f"QPushButton#modeBtn:checked {{ background-color: rgba(0,120,215,220); color: white; border: 1px solid rgba(0,150,255,180); }}")
        ss.append(f"QPushButton#uploadResumeBtn {{ background-color: rgba(30,90,50,200); color: #8f8; border: 1px solid rgba(50,150,80,150); padding: 6px 12px; border-radius: 4px; font-size: {s['btn']}px; {st} }}")
        ss.append(f"QPushButton#uploadResumeBtn:hover {{ background-color: rgba(40,120,60,230); }}")
        ss.append(f"QPushButton#uploadJdBtn {{ background-color: rgba(120,60,10,200); color: #fa0; border: 1px solid rgba(180,100,30,150); padding: 6px 12px; border-radius: 4px; font-size: {s['btn']}px; {st} }}")
        ss.append(f"QPushButton#uploadJdBtn:hover {{ background-color: rgba(150,80,20,230); }}")
        ss.append(f"QPushButton#startBtn {{ background-color: rgba(0,100,180,220); color: white; border: none; padding: 8px 20px; border-radius: 6px; font-size: {s['btn']+1}px; font-weight: bold; {st} }}")
        ss.append(f"QPushButton#startBtn:hover {{ background-color: rgba(0,120,215,240); }}")
        ss.append(f"QPushButton#stopBtn {{ background-color: rgba(200,40,40,220); color: white; border: none; padding: 8px 20px; border-radius: 6px; font-size: {s['btn']+1}px; font-weight: bold; {st} }}")
        ss.append(f"QPushButton#stopBtn:hover {{ background-color: rgba(220,50,50,240); }}")
        ss.append(f"QPushButton#clearBtn {{ background-color: rgba(50,50,65,200); color: #aaa; border: 1px solid rgba(80,80,100,150); padding: 6px 14px; border-radius: 4px; font-size: {s['btn']}px; {st} }}")
        ss.append(f"QPushButton#clearBtn:hover {{ background-color: rgba(70,70,90,220); }}")
        ss.append(f"QPushButton#askBtn, QPushButton#cropBtn, QPushButton#pasteBtn {{ background-color: rgba(0,100,180,220); color: white; border: none; padding: 8px 16px; border-radius: 4px; font-size: {s['btn']+1}px; font-weight: bold; min-height: 28px; {st} }}")
        ss.append(f"QPushButton#askBtn:hover, QPushButton#cropBtn:hover, QPushButton#pasteBtn:hover {{ background-color: rgba(0,120,215,240); }}")
        ss.append(f"QPushButton#setBtn {{ background-color: rgba(0,130,80,200); color: white; border: none; padding: 6px 14px; border-radius: 4px; font-size: {s['btn']}px; font-weight: bold; min-height: 24px; {st} }}")
        ss.append(f"QPushButton#setBtn:hover {{ background-color: rgba(0,160,100,240); }}")
        ss.append(f"QTextEdit, QPlainTextEdit {{ background-color: rgba(12,12,18,150); border: 1px solid rgba(80,80,120,150); border-radius: 6px; padding: 8px; color: #ddd; {st} font-size: {s['text']}px; }}")
        ss.append(f"QTextEdit:focus, QPlainTextEdit:focus {{ border: 1px solid rgba(0,140,255,220); }}")
        ss.append(f"            QLineEdit {{ background-color: rgba(12,12,18,150); border: 1px solid rgba(80,80,120,150); border-radius: 6px; padding: 10px; color: #ddd; font-size: {s['input']+2}px; {st} }}")
        ss.append(f"QLineEdit:focus {{ border: 1px solid rgba(0,120,215,200); }}")
        ss.append(f"QCheckBox {{ color: #aaa; background: transparent; font-size: {s['btn']}px; {st} }}")
        ss.append(f"QLabel#hintLabel {{ color: #555; font-size: {s['hint']}px; background: transparent; {st} }}")
        ss.append(f"QScrollBar:vertical {{ background: rgba(20,20,30,100); width: 8px; border-radius: 4px; }}")
        ss.append(f"QScrollBar::handle:vertical {{ background: rgba(80,80,100,150); border-radius: 4px; min-height: 20px; }}")
        self.setStyleSheet("\n".join(ss))

    def exclude_from_capture(self):
        self.set_capture_affinity(True)

    def showEvent(self, event):
        super().showEvent(event)
        self.set_capture_affinity(self._interview_safe)
        self._hide_from_taskbar()

    def register_hotkey(self):
        self.hotkey_filter = WinEventFilter(self)
        QApplication.instance().installNativeEventFilter(self.hotkey_filter)

        user32 = ctypes.windll.user32
        result = user32.RegisterHotKey(None, HOTKEY_ID, MOD_CONTROL | MOD_ALT, ord("M"))
        print(f"Hotkey Ctrl+Alt+M registered: {result}")
        result2 = user32.RegisterHotKey(None, HOTKEY_ID_CROP, MOD_CONTROL | MOD_ALT, ord("C"))
        print(f"Hotkey Ctrl+Alt+C registered: {result2}")

    def _check_cooldown(self, min_interval=0.3):
        now = _time.time()
        if now - self._last_click_time < min_interval:
            return False
        self._last_click_time = now
        return True

    def toggle_visibility(self):
        try:
            if self.isVisible():
                if self._stealth_mode:
                    self.setWindowOpacity(0.0)
                self.hide()
            else:
                self.setWindowOpacity(max(self._opacity, 0.05))
                self.showNormal()
                self.activateWindow()
                self.raise_()
                if self._stealth_mode:
                    QTimer.singleShot(2000, self._rehide_stealth)
        except Exception:
            log_error("toggle_visibility")

    def _rehide_stealth(self):
        if self._stealth_mode:
            self.hide()
            self.setWindowOpacity(0.0)

    def _make_tray_icon(self):
        pixmap = QPixmap(32, 32)
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setBrush(QColor(0, 120, 215))
        painter.setPen(Qt.NoPen)
        painter.drawRoundedRect(4, 4, 24, 24, 6, 6)
        painter.setPen(QColor(255, 255, 255))
        painter.setFont(QFont("Arial", 14, QFont.Bold))
        painter.drawText(8, 6, 24, 24, Qt.AlignCenter, "M")
        painter.end()
        return QIcon(pixmap)

    def _setup_tray(self):
        self.tray_icon = QSystemTrayIcon(self._make_tray_icon(), self)
        tray_menu = QMenu()
        show_action = QAction("Show/Hide", self)
        show_action.triggered.connect(self.toggle_visibility)
        tray_menu.addAction(show_action)
        tray_menu.addSeparator()
        stealth_action = QAction("Toggle Stealth", self)
        stealth_action.triggered.connect(lambda: self.stealth_cb.toggle())
        tray_menu.addAction(stealth_action)
        tray_menu.addSeparator()
        quit_action = QAction("Quit", self)
        quit_action.triggered.connect(self.close_app)
        tray_menu.addAction(quit_action)
        self.tray_icon.setContextMenu(tray_menu)
        self.tray_icon.activated.connect(self._tray_activated)
        self.tray_icon.show()

    def _tray_activated(self, reason):
        if reason == QSystemTrayIcon.DoubleClick:
            self.toggle_visibility()

    def toggle_stealth(self, enabled):
        self._stealth_mode = enabled
        if enabled:
            self.setWindowOpacity(0.0)
            self.status_label.setText("Stealth mode")
        else:
            self.setWindowOpacity(self._opacity)
            self.showNormal()
            self.activateWindow()
            self.raise_()

    def toggle_hide_cursor(self, enabled):
        self._hide_cursor = enabled
        if enabled:
            while USER32.ShowCursor(False) >= 0:
                pass
            pixmap = QPixmap(1, 1)
            pixmap.fill(Qt.transparent)
            QApplication.setOverrideCursor(QCursor(pixmap))
            if not hasattr(self, '_cursor_overlay') or self._cursor_overlay is None:
                self._cursor_overlay = CursorOverlay()
            self._cursor_overlay._timer.start(16)
            self._cursor_overlay.show()
        else:
            if hasattr(self, '_cursor_overlay') and self._cursor_overlay:
                self._cursor_overlay._timer.stop()
                self._cursor_overlay.hide()
            while QApplication.overrideCursor():
                QApplication.restoreOverrideCursor()
            USER32.ShowCursor(True)

    def change_opacity(self, value):
        self._opacity = value / 100.0
        self.opacity_val_label.setText(f"{value}%")
        if not self._stealth_mode:
            self.setWindowOpacity(self._opacity)
        self.set_capture_affinity(self._interview_safe)

    def close_app(self):
        self._closing = True
        self.stop_recording()
        if self._ask_thread and self._ask_thread.isRunning():
            self._ask_thread.wait(2000)
        try:
            self.volume_timer.stop()
        except Exception:
            pass
        try:
            self.tray_icon.hide()
        except Exception:
            pass
        try:
            user32 = ctypes.windll.user32
            user32.UnregisterHotKey(None, HOTKEY_ID)
            user32.UnregisterHotKey(None, HOTKEY_ID_CROP)
        except Exception:
            pass
        if self._hide_cursor:
            if hasattr(self, '_cursor_overlay') and self._cursor_overlay:
                self._cursor_overlay._timer.stop()
                self._cursor_overlay.hide()
                self._cursor_overlay.deleteLater()
            while QApplication.overrideCursor():
                QApplication.restoreOverrideCursor()
            USER32.ShowCursor(True)
        QApplication.instance().quit()

    def _is_virtual_device(self, name):
        lower = name.lower()
        return any(kw in lower for kw in ['sound mapper', 'primary sound capture', 'pc speaker'])

    def _find_best_mic(self):
        all_devs = self.audio_capture.list_devices()
        default_mic = None
        try:
            default_mic = sd.default.device.input
        except AttributeError:
            try:
                default_mic = sd.default.device[0]
            except Exception:
                default_mic = None
        if default_mic is not None:
            try:
                info = sd.query_devices(default_mic)
                name_lower = info['name'].lower()
                if 'stereo mix' not in name_lower and not self._is_virtual_device(info['name']):
                    print(f"YOU mic (default): [{default_mic}] {info['name']}")
                    return default_mic
            except:
                pass

        for d in all_devs:
            lower = d['name'].lower()
            if 'stereo mix' not in lower and not self._is_virtual_device(d['name']):
                print(f"YOU mic (first available): [{d['index']}] {d['name']}")
                return d['index']

        if all_devs:
            print(f"YOU mic (fallback): [{all_devs[0]['index']}] {all_devs[0]['name']}")
            return all_devs[0]['index']
        return None

    def detect_devices(self):
        try:
            self.you_device = self.audio_capture.find_loopback_device()
            all_devs = self.audio_capture.list_devices()
            default_mic = None
            try:
                default_mic = sd.default.device.input
            except AttributeError:
                try:
                    default_mic = sd.default.device[0]
                except Exception:
                    default_mic = None
            if default_mic is not None and default_mic >= 0:
                dev_info = sd.query_devices(default_mic)
                name_lower = dev_info['name'].lower()
                if 'stereo mix' in name_lower or self._is_virtual_device(dev_info['name']):
                    self.your_device = default_mic
                    for d in all_devs:
                        lower = d['name'].lower()
                        if 'stereo mix' not in lower and not self._is_virtual_device(d['name']):
                            self.your_device = d['index']
                            break
                else:
                    self.your_device = default_mic
            elif all_devs:
                self.your_device = all_devs[0]['index']
                for d in all_devs:
                    lower = d['name'].lower()
                    if 'stereo mix' not in lower and not self._is_virtual_device(d['name']):
                        self.your_device = d['index']
                        break
            else:
                self.your_device = None

            print(f"Mic device: {self.your_device}")
            print(f"Loopback device: {self.you_device}")
            if self.you_device is None:
                print("WARNING: No loopback device found!")
                print("To enable loopback in Windows:")
                print("1. Right-click speaker icon -> Sound settings")
                print("2. Go to Input/Recording devices")
                print("3. Show disabled devices and enable 'Stereo Mix'")
                print("Or use a virtual audio cable like VB-Cable")
            if hasattr(self, 'status_label'):
                if self.your_device is not None:
                    dev_name = next((d['name'][:40] for d in all_devs if d['index'] == self.your_device), "None")
                    self.status_label.setText(f"Mic: {dev_name} ({self.your_device})")
                else:
                    self.status_label.setText("Mic: None")
        except Exception as e:
            print(f"Device detection error: {e}")
            self.you_device = None
            self.your_device = None
            if hasattr(self, 'status_label'):
                self.status_label.setText("Mic: None")

    def read_file(self, filepath):
        try:
            if filepath.lower().endswith('.pdf'):
                from PyPDF2 import PdfReader
                reader = PdfReader(filepath)
                text = ""
                for page in reader.pages:
                    text += page.extract_text() + "\n"
                return text
            elif filepath.lower().endswith('.docx'):
                from docx import Document
                doc = Document(filepath)
                return "\n".join([p.text for p in doc.paragraphs])
            else:
                with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
                    return f.read()
        except Exception as e:
            return f"Error reading file: {e}"

    def upload_resume(self):
        filepath, _ = QFileDialog.getOpenFileName(
            self, "Select Resume", "",
            "Files (*.pdf *.docx *.txt *.doc);;All Files (*)"
        )
        if filepath:
            content = self.read_file(filepath)
            self.ai.set_resume(content)
            name = filepath.split('/')[-1].split('\\')[-1]
            self.resume_label.setText(name)
            self.resume_label.setObjectName("fileLoaded")
            self.resume_label.setStyleSheet("color: #4caf50; font-size: 11px; background: transparent;")

    def upload_jd(self):
        filepath, _ = QFileDialog.getOpenFileName(
            self, "Select Job Description", "",
            "Files (*.pdf *.docx *.txt *.doc);;All Files (*)"
        )
        if filepath:
            content = self.read_file(filepath)
            self.ai.set_jd(content)
            name = filepath.split('/')[-1].split('\\')[-1]
            self.jd_label.setText(name)
            self.jd_label.setObjectName("fileLoaded")
            self.jd_label.setStyleSheet("color: #fa0; font-size: 11px; background: transparent;")

    def set_job_profile(self):
        text = self.profile_input.text().strip()
        if text:
            self.ai.set_profile(text)
            self.profile_input.setStyleSheet(
                "background-color: rgba(12,12,18,150); border: 1px solid #4caf50; "
                "border-radius: 6px; padding: 10px; color: #4caf50; font-size: 15px;"
            )

    def set_code_context(self):
        text = self.code_input.toPlainText().strip()
        if text:
            self.ai.set_code_context(text)
            self.code_input.setStyleSheet(
                "background-color: rgba(12,12,18,150); border: 1px solid #4caf50; "
                "border-radius: 6px; padding: 8px; color: #4caf50; font-size: 13px;"
            )

    def set_mode(self, mode):
        if self._switching_mode or self._closing:
            return
        if not self._check_cooldown(1.5):
            return
        self._switching_mode = True
        self.mode = mode
        self.you_btn.setChecked(mode == "you")
        self.he_btn.setChecked(mode == "he")
        self._set_buttons_enabled(False)
        try:
            self.detect_devices()
            if self.is_recording:
                self._hard_stop()
            if self._typing_timer is not None and self._typing_timer.isActive():
                self._typing_timer.stop()

            if mode == "he":
                self.record_btn.hide()
                self._hard_start()
            else:
                self.record_btn.show()
                self.record_btn.setText("START")
                self.record_btn.setObjectName("startBtn")
        finally:
            self._switching_mode = False
            self._set_buttons_enabled(True)

    def toggle_recording(self):
        if self._switching_mode or self._closing:
            return
        if not self._check_cooldown(1.5):
            return
        self._switching_mode = True
        self._set_buttons_enabled(False)
        try:
            if self.is_recording:
                self._hard_stop()
            else:
                self._hard_start()
        finally:
            self._switching_mode = False
            self._set_buttons_enabled(True)

    def _set_buttons_enabled(self, enabled):
        self.record_btn.setEnabled(enabled)
        self.ask_btn.setEnabled(enabled)
        self.crop_btn.setEnabled(enabled)
        self.resume_btn.setEnabled(enabled)
        self.jd_btn.setEnabled(enabled)
        self.clear_btn.setEnabled(enabled)
        paste_btn = self.findChild(QPushButton, "pasteBtn")
        if paste_btn:
            paste_btn.setEnabled(enabled)

    def _hard_stop(self):
        self.is_recording = False
        old_thread = self.audio_thread
        self.audio_thread = None
        if old_thread:
            old_thread.is_running = False
            if old_thread.isRunning():
                if not old_thread.wait(500):
                    old_thread.finished.connect(old_thread.deleteLater)
            else:
                old_thread.deleteLater()
            try:
                old_thread.transcription_ready.disconnect()
                old_thread.question_generating.disconnect()
                old_thread.question_chunk.disconnect()
                old_thread.question_done.disconnect()
                old_thread.error_occurred.disconnect()
            except TypeError:
                pass
        try:
            self.audio_capture.stop_capture()
        except Exception:
            pass
        if self.mode == "you":
            self.record_btn.setText("START")
            self.record_btn.setObjectName("startBtn")
        self.status_label.setText("Stopped")
        self.status_label.setObjectName("statusLabel")

    def _hard_start(self):
        if self.is_recording:
            return
        try:
            self.audio_capture.stop_capture()
        except Exception:
            pass
        if self.mode == "you":
            device = self.your_device
            if device is None or device < 0:
                device = self._find_best_mic()
                if device is not None and device >= 0:
                    self.your_device = device
        else:
            device = self.you_device
            if device is None or device < 0:
                self.detect_devices()
                device = self.you_device
        if device is None or device < 0:
            if self.mode == "he":
                self.status_label.setText("Enable Stereo Mix!")
                self.status_label.setObjectName("statusRecording")
                self.status_label.setStyleSheet("color: #f44; font-size: 11px; background: transparent; border: none;")
            else:
                self.status_label.setText("No mic found! Check headset/mic")
                self.status_label.setObjectName("statusRecording")
            return

        self.audio_capture.set_device(device)
        try:
            self.audio_capture.start_capture()
        except Exception as e:
            print(f"Capture start error: {e}")
            self.status_label.setText(f"Capture error: {str(e)[:40]}")
            self.status_label.setObjectName("statusRecording")
            return

        _time.sleep(0.3)
        if not self.audio_capture._is_recording_check():
            self.status_label.setText("Capture failed! Check mic/device")
            self.status_label.setObjectName("statusRecording")
            return

        self.is_recording = True

        self.audio_thread = AudioProcessThread(self.audio_capture, self.ai)
        self.audio_thread.transcription_ready.connect(self.on_transcription)
        self.audio_thread.question_generating.connect(self.on_question_generating)
        self.audio_thread.question_chunk.connect(self.on_question_chunk)
        self.audio_thread.question_done.connect(self.on_question_done)
        self.audio_thread.error_occurred.connect(self.on_error)
        self.audio_thread.auto_stop_requested.connect(self._hard_stop)
        self.audio_thread.auto_answer = self.auto_ans_cb.isChecked()
        self.audio_thread.start()

        self.record_btn.setText("STOP")
        self.record_btn.setObjectName("stopBtn")
        dev_name = next((d['name'][:50] for d in self.audio_capture.list_devices() if d['index'] == device), f"Device {device}")
        self.status_label.setText(f"Recording ({dev_name})")

    def start_recording(self):
        self._hard_start()

    def stop_recording(self):
        self._hard_stop()

    def _stop_recording_fast(self):
        self._hard_stop()

    def update_volume_display(self):
        try:
            vol = self.audio_capture.get_volume()
            bars = int(vol * 2000)
            bars = max(0, min(20, bars))
            filled = "#" * bars + "-" * (20 - bars)
            if self.is_recording:
                self.volume_bar.setText("[" + filled + "]")
                color = "#4f4" if bars > 1 else "#444"
                self.volume_bar.setStyleSheet(f"color: {color}; font-family: Consolas; font-size: 10px; background: transparent;")
            else:
                self.volume_bar.setText("[" + "-" * 20 + "]")
                self.volume_bar.setStyleSheet("color: #333; font-family: Consolas; font-size: 10px; background: transparent;")
        except Exception:
            pass

    def on_transcription(self, text):
        self.status_label.setText(f"Transcribed: {text[:60]}...")

    def _escape_html(self, text):
        return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    def _rebuild_qa_area(self):
        html_parts = []
        for i, (q, a) in enumerate(self._qa_entries):
            display_q = self._mask_text(q) if self.stealth_input_cb.isChecked() else q
            eq = self._escape_html(display_q)
            ea = self._escape_html(a)
            html_parts.append(
                f'<p style="color:#ff5252;font-weight:bold;font-size:22px;'
                f'margin:8px 0 4px 0;">Q: {eq}</p>'
                f'<p style="color:#ddd;font-size:18px;line-height:1.2;'
                f'margin:0 0 2px 0;white-space:pre-wrap;">{ea}</p>'
            )
            if i < len(self._qa_entries) - 1:
                html_parts.append(
                    f'<hr style="border:none;border-top:1px solid '
                    f'rgba(80,80,100,80);margin:4px 0;">'
                )
        self.qa_area.setHtml("".join(html_parts))
        QApplication.processEvents()

    def _scroll_to_latest_question(self):
        if not self._qa_entries:
            return
        q = self._qa_entries[-1][0]
        search = self._mask_text(q) if self.stealth_input_cb.isChecked() else q
        doc = self.qa_area.document()
        cursor = doc.find(search[:50])
        if cursor is not None and not cursor.isNull():
            self.qa_area.setTextCursor(cursor)
            self.qa_area.ensureCursorVisible()

    def on_question_generating(self, question):
        try:
            if self._typing_timer is not None:
                self._typing_timer.stop()
                self._typing_timer.deleteLater()
            self._stream_q = question
            self._stream_a = ""
            self._typing_dots = 0
            self._qa_entries.clear()
            self._qa_entries.append([question, ""])
            self._rebuild_qa_area()
            self._scroll_to_latest_question()
            self._typing_timer = QTimer()
            self._typing_timer.timeout.connect(self._animate_typing)
            self._typing_timer.start(400)
        except Exception:
            log_error("on_question_generating")

    def _animate_typing(self):
        try:
            self._typing_dots = (self._typing_dots + 1) % 4
            dots = "." * (self._typing_dots + 1)
            if not self._stream_a and self._qa_entries:
                self._qa_entries[-1][1] = dots
                self._rebuild_qa_area()
                QApplication.processEvents()
        except Exception:
            log_error("_animate_typing")

    def _flush_stream_update(self):
        try:
            self._stream_update_timer.stop()
            if self._stream_update_needed and self._qa_entries:
                self._stream_update_needed = False
                self._qa_entries[-1][1] = self._stream_a
                self._rebuild_qa_area()
        except Exception:
            log_error("_flush_stream_update")

    def on_question_chunk(self, question, partial_answer):
        try:
            if self._typing_timer is not None and self._typing_timer.isActive():
                self._typing_timer.stop()
            self._stream_a = partial_answer
            self._stream_update_needed = True
            if not self._stream_update_timer.isActive():
                self._stream_update_timer.start()
        except Exception:
            log_error("on_question_chunk")

    def on_question_done(self, question, answer):
        try:
            if self._stream_update_timer.isActive():
                self._stream_update_timer.stop()
            if self._typing_timer is not None and self._typing_timer.isActive():
                self._typing_timer.stop()
            self._stream_a = answer
            self._stream_update_needed = False
            if self._qa_entries:
                self._qa_entries[-1][1] = answer
                self._rebuild_qa_area()
        except Exception:
            log_error("on_question_done")

    def on_error(self, error_msg):
        try:
            self.status_label.setText(f"Error: {error_msg[:50]}")
        except Exception:
            pass

    def smooth_scroll(self, text_edit):
        try:
            if hasattr(text_edit, '_scroll_anim') and text_edit._scroll_anim is not None:
                text_edit._scroll_anim.stop()
                text_edit._scroll_anim.deleteLater()
            scrollbar = text_edit.verticalScrollBar()
            anim = QPropertyAnimation(scrollbar, b"value")
            anim.setDuration(300)
            anim.setStartValue(scrollbar.value())
            anim.setEndValue(scrollbar.maximum())
            anim.setEasingCurve(QEasingCurve.OutQuad)
            anim.start()
            text_edit._scroll_anim = anim
        except Exception:
            pass

    def _get_question_text(self):
        return self.question_input.toPlainText().strip()

    def _clear_question_input(self):
        self.question_input.clear()

    def start_cropper(self):
        if self._closing:
            return
        self.hide()
        QApplication.processEvents()
        self._cropper = ScreenCropper(callback=self._on_crop_captured)

    def _on_crop_captured(self, pixmap):
        self.show()
        self.activateWindow()
        self.raise_()
        if pixmap is None:
            return
        try:
            if pixmap.isNull():
                self.status_label.setText("Crop failed: empty image")
                return
            self.status_label.setText("Processing OCR...")
            QApplication.processEvents()
            self._crop_thread = CropOcrThread(self.ai, pixmap)
            self._crop_thread.result_ready.connect(self._on_crop_ocr_done)
            self._crop_thread.finished.connect(self._crop_thread.deleteLater)
            self._crop_thread.start()
        except Exception as e:
            log_error("crop_callback")
            self.status_label.setText(f"Crop error: {e}")

    def _on_crop_ocr_done(self, text, error):
        if text:
            self._paste_text_into_input(text)
            self.status_label.setText(f"Cropped: {text[:60]}...")
            if self.mode == "he":
                self.ask_question()
        else:
            msg = error or "No text found in selection"
            self.status_label.setText(msg)

    def paste_and_ask(self):
        try:
            import pyperclip
            text = pyperclip.paste().strip()
        except Exception:
            try:
                from PyQt5.QtWidgets import QApplication
                text = QApplication.clipboard().text().strip()
            except Exception:
                text = ""
        if not text:
            return
        self._paste_text_into_input(text)
        self.ask_question()

    def _paste_text_into_input(self, text):
        self.question_input.setPlainText(text)

    def ask_question(self):
        if self._closing:
            return
        if not self._check_cooldown(0.5):
            return
        question = self._get_question_text()
        if not question:
            return
        if self._ask_thread and self._ask_thread.isRunning():
            return
        self.manual_answer_area.setHtml(
            '<p style="color:#888; font-size:12px; margin:0;">Thinking...</p>'
        )
        self._clear_question_input()
        self.ask_btn.setEnabled(False)
        self._ask_thread = AskQuestionThread(self.ai, question)
        self._ask_thread.answer_ready.connect(self._on_ask_answer)
        self._ask_thread.error_occurred.connect(self._on_ask_error)
        self._ask_thread.finished.connect(lambda: self.ask_btn.setEnabled(True))
        self._ask_thread.start()

    def _mask_text(self, text):
        if not self.stealth_input_cb.isChecked():
            return text
        if len(text) <= 4:
            return "▪" * len(text)
        return text[0] + "▪" * (len(text) - 2) + text[-1]

    def toggle_stealth_input(self, enabled):
        self.profile_input.setEchoMode(QLineEdit.Password if enabled else QLineEdit.Normal)

    def _on_ask_answer(self, question, answer):
        try:
            display_q = self._mask_text(question) if self.stealth_input_cb.isChecked() else question
            html = (
                '<p style="color:#ff5252; font-weight:bold; font-size:13px; margin:0 0 4px 0;">'
                f'Q: {display_q}</p>'
                f'<p style="color:#ddd; font-size:12px; line-height:1.2; margin:0; white-space:pre-wrap;">{answer}</p>'
            )
            self.manual_answer_area.setHtml(html)
        except Exception:
            pass

    def _on_ask_error(self, error_msg):
        try:
            html = (
                '<p style="color:#ff5252; font-size:12px; margin:0;">'
                f'Error: {error_msg}</p>'
            )
            self.manual_answer_area.setHtml(html)
        except Exception:
            pass

    def clear_all(self):
        self._stream_update_timer.stop()
        self.qa_area.clear()
        self.manual_answer_area.clear()
        self.code_input.clear()
        self.code_input.setStyleSheet("")
        self.ai.clear_transcript()
        self.ai.code_context = ""
        self.audio_capture.clear_buffer()
        self._qa_entries.clear()

    def closeEvent(self, event):
        self.close_app()
