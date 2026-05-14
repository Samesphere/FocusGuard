"""
FocusGuard v1.1
Tabs: States | [user canvas tabs] | DND
Config: %APPDATA%\\FocusGuard\\config.json
Data:   user-chosen folder (states/, actions.md, {tab}.md, dnd.json)
"""

import sys, os, json, time, shutil, re
from datetime import datetime
from pathlib import Path

try:
    import numpy as np
    from PIL import Image, ImageDraw, ImageGrab
    SCREEN_MONITOR_AVAILABLE = True
except ImportError:
    SCREEN_MONITOR_AVAILABLE = False

from PyQt6.QtWidgets import (
    QApplication, QWidget, QDialog, QLabel, QPushButton,
    QVBoxLayout, QHBoxLayout, QScrollArea,
    QSystemTrayIcon, QMenu, QLineEdit,
    QTextEdit, QListWidget, QListWidgetItem,
    QTabWidget, QTabBar, QFileDialog, QAbstractItemView,
    QInputDialog, QFrame, QMessageBox, QSizeGrip,
    QFormLayout, QDialogButtonBox
)
from PyQt6.QtCore import (
    Qt, QTimer, pyqtSignal, QObject, QThread, QPoint, QSize, QUrl
)
from PyQt6.QtGui import (
    QIcon, QPixmap, QPainter, QColor, QAction, QCursor,
    QImage, QFont, QPalette, QIntValidator,
    QTextCharFormat, QTextBlockFormat, QTextListFormat, QTextCursor,
    QDesktopServices
)

_INVALID_NAME_CHARS = re.compile(r'[\\/:*?"<>|]')

# ── PATHS ─────────────────────────────────────────────────
BASE_DIR     = Path(__file__).parent
DEFAULTS_DIR = BASE_DIR / "defaults"
ICONS_DIR    = BASE_DIR / "icons"
APPDATA_DIR  = Path(os.environ.get("APPDATA", Path.home())) / "FocusGuard"
CONFIG_FILE  = APPDATA_DIR / "config.json"

# ── CONFIG ────────────────────────────────────────────────
DEFAULT_CONFIG = {
    "data_folder": str(Path.home() / "Documents" / "FocusGuard"),
    "idle_threshold_minutes": 5,
    "check_interval_seconds": 10,
    "screen_diff_threshold": 0.5,
    "idle_question": "Have you lost focus?",
    "watched_apps": {
        "youtube": "YouTube", "facebook": "Facebook",
        "instagram": "Instagram", "twitter": "Twitter/X",
        "netflix": "Netflix", "reddit": "Reddit",
        "tiktok": "TikTok", "discord": "Discord",
        "linkedin": "LinkedIn"
    },
    "tab_labels": {"states": "States", "dnd": "DND"},
    "user_tabs": [
        {"id": "goals", "label": "Goals"},
        {"id": "flow",  "label": "Flow"}
    ],
    "api_key": "",
    "panel_geometry": {}
}

def load_config():
    if CONFIG_FILE.exists():
        try:
            saved = json.loads(CONFIG_FILE.read_text())
            merged = {**DEFAULT_CONFIG, **saved}
            if "tab_labels" not in saved:
                merged["tab_labels"] = dict(DEFAULT_CONFIG["tab_labels"])
            if "user_tabs" not in saved:
                merged["user_tabs"] = list(DEFAULT_CONFIG["user_tabs"])
            return merged
        except Exception:
            pass
    return dict(DEFAULT_CONFIG)

def save_config(c):
    APPDATA_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(json.dumps(c, indent=2))

# ── DATA HELPERS ──────────────────────────────────────────
def get_data_folder() -> Path:
    return Path(load_config().get("data_folder", DEFAULT_CONFIG["data_folder"]))

def _ensure(path: Path, default_src: Path):
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        if default_src.exists(): shutil.copy(default_src, path)
        else: path.write_text("", encoding="utf-8")

def load_canvas(tab_id: str) -> str:
    path = get_data_folder() / f"{tab_id}.md"
    _ensure(path, DEFAULTS_DIR / f"{tab_id}.md")
    try: return path.read_text(encoding="utf-8")
    except Exception: return ""

def save_canvas(tab_id: str, content: str):
    path = get_data_folder() / f"{tab_id}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")

def load_states_index() -> list:
    path = get_data_folder() / "states.json"
    _ensure(path, DEFAULTS_DIR / "states.json")
    try: return json.loads(path.read_text()).get("states", [])
    except Exception: return []

def save_states_index(states: list):
    path = get_data_folder() / "states.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"states": states}, indent=2, ensure_ascii=False))

def load_state_canvas(state_id: str) -> str:
    path = get_data_folder() / "states" / f"{state_id}.md"
    _ensure(path, DEFAULTS_DIR / "states" / f"{state_id}.md")
    try: return path.read_text(encoding="utf-8")
    except Exception: return ""

def save_state_canvas(state_id: str, content: str):
    path = get_data_folder() / "states" / f"{state_id}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")

def load_actions() -> str:
    path = get_data_folder() / "actions.md"
    _ensure(path, DEFAULTS_DIR / "actions.md")
    try: return path.read_text(encoding="utf-8")
    except Exception: return ""

def save_actions(content: str):
    path = get_data_folder() / "actions.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")

def load_tab_data(tab: str) -> dict:
    """Legacy JSON loader — used only for dnd tab settings."""
    path = get_data_folder() / f"{tab}.json"
    if not path.exists():
        src = DEFAULTS_DIR / f"{tab}.json"
        if src.exists():
            shutil.copy(src, path)
            return json.loads(src.read_text())
        return {}
    try: return json.loads(path.read_text())
    except Exception: return {}

# ── ICONS ─────────────────────────────────────────────────
ICON_FRAMES = 20; ICON_SIZE = 32

def generate_icons():
    if not SCREEN_MONITOR_AVAILABLE: return
    ICONS_DIR.mkdir(exist_ok=True)
    if (ICONS_DIR / "purple.png").exists() and len(list(ICONS_DIR.glob("dnd_*.png"))) == ICON_FRAMES:
        return
    SC = 4; S = ICON_SIZE * SC
    def dnd_frame(r1, a1, r2, a2):
        img = Image.new("RGBA", (S, S), (0, 0, 0, 0)); d = ImageDraw.Draw(img); cx = cy = S // 2
        def circ(r, fill=None, outline=None, width=1):
            d.ellipse([cx-r, cy-r, cx+r, cy+r], fill=fill, outline=outline, width=width)
        for r, a in [(r2, a2), (r1, a1)]:
            if r > 0 and a > 0:
                circ(int(r*SC), outline=(34, 197, 102, int(a*255)), width=max(1, int(2.5*SC*(1-r/22))))
        circ(int(7*SC), fill=(34, 197, 102, 255)); circ(int(3.5*SC), fill=(255, 255, 255, 60))
        return img.resize((ICON_SIZE, ICON_SIZE), Image.LANCZOS)
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0)); d = ImageDraw.Draw(img); cx = cy = S // 2
    d.ellipse([cx-int(11*SC), cy-int(11*SC), cx+int(11*SC), cy+int(11*SC)], fill=(124, 106, 255, 40))
    d.ellipse([cx-int(10*SC), cy-int(10*SC), cx+int(10*SC), cy+int(10*SC)], fill=(124, 106, 255, 255))
    d.ellipse([cx-int(4*SC), cy-int(4*SC), cx+int(4*SC), cy+int(4*SC)], fill=(255, 255, 255, 70))
    img.resize((ICON_SIZE, ICON_SIZE), Image.LANCZOS).save(ICONS_DIR / "purple.png")
    for i in range(ICON_FRAMES):
        t1 = i / ICON_FRAMES; t2 = ((i - ICON_FRAMES // 3) % ICON_FRAMES) / ICON_FRAMES
        dnd_frame(7+t1*15, 0.85*(1-t1), 7+t2*15, 0.85*(1-t2)).save(ICONS_DIR / f"dnd_{i:02d}.png")

def pil_to_qicon(path):
    try:
        img = Image.open(path).convert("RGBA")
        qi = QImage(img.tobytes("raw", "RGBA"), img.width, img.height, QImage.Format.Format_RGBA8888)
        return QIcon(QPixmap.fromImage(qi))
    except Exception:
        return _fb("#7c6aff")

def _fb(h):
    px = QPixmap(32, 32); px.fill(Qt.GlobalColor.transparent)
    p = QPainter(px); p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(QColor(h)); p.setPen(Qt.PenStyle.NoPen); p.drawEllipse(1, 1, 30, 30); p.end()
    return QIcon(px)

# ── COLORS + STYLESHEET ───────────────────────────────────
C = {
    "bg": "#0f0f13", "bg2": "#1a1a24", "bg3": "#242433",
    "accent": "#7c6aff", "green": "#22c566",
    "text": "#e8e8f0", "dim": "#8888aa", "border": "#2a2a3a",
    "danger": "#ff6b6b", "alight": "#f0eeff", "adark": "#4a3faa",
    "numbg": "#e9e5ff",
}

SS = f"""
QWidget{{background:{C['bg']};color:{C['text']};font-family:'Segoe UI',sans-serif;font-size:13px;}}
QDialog{{border:1px solid {C['border']};border-radius:16px;}}
QTabWidget::pane{{border:0px;background:{C['bg']};}}
QTabBar::tab{{background:{C['bg3']};color:{C['dim']};padding:9px 16px;border-radius:8px 8px 0 0;margin-right:2px;}}
QTabBar::tab:selected{{background:{C['accent']};color:white;font-weight:bold;}}
QTabBar::tab:hover{{background:{C['bg2']};color:{C['text']};}}
QTabBar::tab:disabled{{color:#444466;background:{C['bg3']};}}
QPushButton{{background:{C['bg3']};color:{C['text']};border:1px solid {C['border']};border-radius:8px;padding:8px 14px;font-size:13px;text-align:left;}}
QPushButton:hover{{background:{C['accent']};border-color:{C['accent']};color:white;}}
QPushButton#yes{{background:{C['accent']};border-color:{C['accent']};color:white;font-weight:bold;text-align:center;}}
QPushButton#yes:hover{{background:#6a5aee;}}
QPushButton#save_btn{{background:{C['green']};border-color:{C['green']};color:#0f0f13;font-weight:bold;text-align:center;padding:8px 20px;}}
QPushButton#save_btn:hover{{background:#1db858;}}
QPushButton#edit_btn{{background:{C['bg3']};border:1px solid {C['accent']};color:{C['accent']};font-weight:bold;text-align:center;padding:8px 20px;}}
QPushButton#edit_btn:hover{{background:{C['accent']};color:white;}}
QPushButton#no{{background:{C['bg3']};text-align:center;}}
QPushButton#danger{{background:{C['danger']};border-color:{C['danger']};color:white;font-weight:bold;text-align:center;}}
QPushButton#ghost{{background:transparent;border:none;color:{C['dim']};padding:4px 8px;font-size:12px;}}
QPushButton#ghost:hover{{color:{C['accent']};background:transparent;border:none;}}
QPushButton#small{{background:{C['bg3']};border:1px solid {C['border']};border-radius:6px;padding:4px 10px;font-size:11px;text-align:center;}}
QPushButton#small:hover{{background:{C['accent']};border-color:{C['accent']};color:white;}}
QPushButton#dnd_active{{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #1a4a2e,stop:1 #0f3320);border:2px solid {C['green']};color:{C['green']};font-weight:bold;border-radius:10px;padding:9px 14px;text-align:left;}}
QPushButton#tb_btn{{background:transparent;border:none;color:{C['dim']};padding:3px 8px;font-size:12px;border-radius:4px;min-width:0;}}
QPushButton#tb_btn:hover{{background:{C['bg3']};color:{C['text']};}}
QPushButton#tb_on{{background:{C['bg3']};border:none;color:{C['accent']};padding:3px 8px;font-size:12px;border-radius:4px;font-weight:bold;min-width:0;}}
QLabel{{background:transparent;color:{C['text']};}}
QLabel#h1{{font-size:16px;font-weight:bold;color:{C['accent']};}}
QLabel#h2{{font-size:14px;font-weight:bold;color:{C['text']};}}
QLabel#sub{{font-size:12px;color:{C['dim']};}}
QLabel#col_header{{font-size:12px;font-weight:bold;color:{C['dim']};padding:4px 0;}}
QLabel#timer{{font-size:28px;font-weight:bold;color:{C['green']};letter-spacing:2px;}}
QLineEdit,QSpinBox{{background:{C['bg3']};border:1px solid {C['border']};border-radius:8px;padding:6px 10px;color:{C['text']};}}
QListWidget{{background:{C['bg2']};border:1px solid {C['border']};border-radius:8px;color:{C['text']};}}
QListWidget::item{{padding:6px 8px;border-radius:4px;}}
QListWidget::item:selected{{background:{C['accent']};}}
QListWidget::item:hover{{background:{C['bg3']};}}
QTextEdit{{background:{C['bg2']};border:1px solid {C['border']};border-radius:8px;padding:6px;color:{C['text']};font-size:13px;}}
QScrollArea{{border:none;background:transparent;}}
QScrollBar:vertical{{background:{C['bg2']};width:5px;border-radius:3px;}}
QScrollBar::handle:vertical{{background:{C['accent']};border-radius:3px;}}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{{height:0;}}
QFrame#div{{background:{C['border']};max-height:1px;}}
"""

# ── MONITOR ───────────────────────────────────────────────
class Sig(QObject):
    idle = pyqtSignal()
    app  = pyqtSignal(str, str)

class Monitor(QThread):
    def __init__(self, sig):
        super().__init__()
        self.sig = sig
        self.running = True
        self.dnd = False
        self.internet_work = False
        self.last_shot = None
        self.idle_since = None
        self.prompted = False
        self.seen = set()

    def reset_idle(self):
        self.idle_since = None
        self.prompted = False

    def _shot(self):
        try:
            return np.array(ImageGrab.grab(all_screens=True).convert("L").resize((320, 180)))
        except Exception:
            return None

    def _changed(self, a, b, t):
        if a is None or b is None: return True
        return np.mean(np.abs(a.astype(int) - b.astype(int))) > t

    def _title(self):
        try:
            import ctypes
            h = ctypes.windll.user32.GetForegroundWindow()
            n = ctypes.windll.user32.GetWindowTextLengthW(h)
            buf = ctypes.create_unicode_buffer(n + 1)
            ctypes.windll.user32.GetWindowTextW(h, buf, n + 1)
            return buf.value.lower()
        except Exception:
            return ""

    def run(self):
        while self.running:
            cfg = load_config()
            interval = cfg.get("check_interval_seconds", 10)
            thr_s    = cfg.get("idle_threshold_minutes", 5) * 60
            diff_t   = cfg.get("screen_diff_threshold", 0.5)
            watched  = cfg.get("watched_apps", {})

            if not self.dnd:
                if SCREEN_MONITOR_AVAILABLE:
                    cur = self._shot()
                    if self.last_shot is not None:
                        if not self._changed(cur, self.last_shot, diff_t):
                            if self.idle_since is None:
                                self.idle_since = time.time()
                            elif not self.prompted and (time.time() - self.idle_since) >= thr_s:
                                self.prompted = True
                                self.sig.idle.emit()
                        else:
                            self.idle_since = None
                            self.prompted = False
                    self.last_shot = cur

                if not self.internet_work:
                    title = self._title()
                    if title:
                        for key, name in watched.items():
                            if key in title and key not in self.seen:
                                self.seen.add(key)
                                self.sig.app.emit(key, name)
                        self.seen = {k for k in self.seen if k in title}

            time.sleep(interval)

    def stop(self):
        self.running = False

# ── POSITION HELPERS ──────────────────────────────────────
def centre(dlg):
    dlg.adjustSize()
    s = QApplication.primaryScreen().geometry()
    dlg.move(s.center().x() - dlg.width() // 2, s.center().y() - dlg.height() // 2)

def near_tray(dlg):
    dlg.adjustSize()
    s = QApplication.primaryScreen().availableGeometry(); m = 12
    dlg.move(max(0, s.right() - dlg.width() - m), max(0, s.bottom() - dlg.height() - m))

# ── BASE DIALOG ───────────────────────────────────────────
class BD(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet(SS); self._dp = None

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._dp = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._dp and e.buttons() == Qt.MouseButton.LeftButton:
            self.move(e.globalPosition().toPoint() - self._dp)

    def mouseReleaseEvent(self, e):
        self._dp = None

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(QColor(C["bg"])); p.setPen(QColor(C["border"]))
        p.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 16, 16)

    def show_centre(self):   self.show(); centre(self)
    def show_near_tray(self): self.show(); near_tray(self)

# ── DEEP WORK OVERLAY ─────────────────────────────────────
class DeepWorkOverlay(BD):
    clicked = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.setFixedSize(200, 72)
        self.setCursor(QCursor(Qt.CursorShape.OpenHandCursor))
        self._drag_start = None
        self._dragging = False
        lo = QVBoxLayout(self); lo.setContentsMargins(20, 12, 20, 12)
        self._lbl = QLabel("90:00"); self._lbl.setObjectName("timer")
        self._lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lo.addWidget(self._lbl)

    def update_time(self, secs):
        m, s = divmod(secs, 60)
        self._lbl.setText(f"{m:02d}:{s:02d}")

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._drag_start = e.globalPosition().toPoint()
            self._dragging = False
            self._dp = self._drag_start - self.frameGeometry().topLeft()
            self.setCursor(QCursor(Qt.CursorShape.ClosedHandCursor))

    def mouseMoveEvent(self, e):
        if self._dp and e.buttons() == Qt.MouseButton.LeftButton:
            if not self._dragging:
                delta = (e.globalPosition().toPoint() - self._drag_start).manhattanLength()
                if delta > 5:
                    self._dragging = True
            self.move(e.globalPosition().toPoint() - self._dp)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.setCursor(QCursor(Qt.CursorShape.OpenHandCursor))
            if not self._dragging:
                self.clicked.emit()
        self._dp = None
        self._drag_start = None
        self._dragging = False

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(QColor(C["bg"])); p.setPen(QColor(C["green"]))
        p.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 28, 28)

# ── CANVAS HELPERS ────────────────────────────────────────
class _LinkedEdit(QTextEdit):
    """QTextEdit that opens hyperlinks when clicked in read-only mode and shows hand cursor on hover."""
    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.isReadOnly():
            anchor = self.anchorAt(e.pos())
            if anchor:
                QDesktopServices.openUrl(QUrl(anchor))
                return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self.isReadOnly():
            anchor = self.anchorAt(e.pos())
            shape = Qt.CursorShape.PointingHandCursor if anchor else Qt.CursorShape.IBeamCursor
            self.viewport().setCursor(QCursor(shape))
        super().mouseMoveEvent(e)


class _LinkDialog(QDialog):
    """Two-field dialog for inserting or editing a hyperlink."""
    def __init__(self, parent, display="", url=""):
        super().__init__(parent)
        self.setMinimumWidth(420)
        self.setWindowTitle("Insert / Edit Link")
        lo = QFormLayout(self)
        self._display = QLineEdit(display)
        self._url = QLineEdit(url)
        lo.addRow("Text to display:", self._display)
        lo.addRow("URL:", self._url)
        btns = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        lo.addRow(btns)

    def values(self):
        return self._display.text().strip(), self._url.text().strip()


# ── CANVAS WIDGET ─────────────────────────────────────────
class CanvasWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._md_mode = False
        self._edit_enabled = False
        self._build()

    def _build(self):
        lo = QVBoxLayout(self); lo.setContentsMargins(0, 0, 0, 0); lo.setSpacing(0)

        # Toolbar
        self._toolbar = QWidget()
        self._toolbar.setStyleSheet(f"background:{C['bg3']};border-bottom:1px solid {C['border']};")
        tb = QHBoxLayout(self._toolbar); tb.setContentsMargins(6, 4, 6, 4); tb.setSpacing(0)

        def tbtn(label, tip, fn, checkable=False):
            b = QPushButton(label); b.setObjectName("tb_btn")
            b.setToolTip(tip); b.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setCheckable(checkable); b.clicked.connect(fn)
            tb.addWidget(b); return b

        self._b_btn  = tbtn("B",  "Bold",          self._apply_bold)
        self._i_btn  = tbtn("I",  "Italic",         self._apply_italic)
        self._u_btn  = tbtn("U",  "Underline",       self._apply_underline)
        tbtn("H1", "Heading 1",     lambda: self._apply_heading(1))
        tbtn("H2", "Heading 2",     lambda: self._apply_heading(2))
        tbtn("•",  "Bullet list",   self._apply_bullet)
        tbtn("1.", "Numbered list", self._apply_numbered)
        tbtn("❝",  "Blockquote",    self._apply_quote)
        tbtn("Aa", "Toggle uppercase", self._apply_uppercase)
        tbtn("🔗", "Hyperlink",     self._apply_link)
        tbtn("↺",  "Undo",          lambda: self._edit.undo())
        tbtn("↻",  "Redo",          lambda: self._edit.redo())
        tb.addStretch()
        self._md_btn = tbtn("MD", "Toggle markdown source", self._toggle_md_mode, checkable=True)

        self._toolbar.setVisible(False)
        lo.addWidget(self._toolbar)

        self._edit = _LinkedEdit()
        self._edit.setReadOnly(True)
        self._edit.setAcceptRichText(True)
        self._edit.document().setDefaultStyleSheet(
            "h1 { font-size: 18pt; font-weight: bold; margin-top: 0; }"
            "h2 { font-size: 12pt; font-weight: bold; margin-top: 0; }"
            "blockquote { background-color: #1e1830; margin: 6px 0;"
            "             padding: 8px 12px; color: #a8a0cc; font-style: italic; }"
            "a { text-decoration: underline; }"
        )
        self._edit.document().setIndentWidth(30)
        lo.addWidget(self._edit, 1)

    # ── content ──────────────────────────────────────────
    @staticmethod
    def _is_html(text: str) -> bool:
        t = text.strip()
        return t.startswith("<!DOCTYPE") or t.startswith("<html")

    def set_content(self, content: str):
        if self._md_mode:
            if self._is_html(content):
                # Convert HTML → markdown for display in MD mode
                self._edit.setHtml(content)
                self._edit.setPlainText(self._edit.toMarkdown().strip())
            else:
                self._edit.setPlainText(content)
        else:
            if self._is_html(content):
                self._edit.setHtml(content)
            else:
                self._edit.setMarkdown(content)

    def get_content(self) -> str:
        if self._md_mode:
            return self._edit.toPlainText()
        # Store as HTML to perfectly preserve blank lines and all formatting
        return self._edit.toHtml()

    # ── edit mode ────────────────────────────────────────
    def set_edit(self, on: bool):
        self._edit_enabled = on
        self._edit.setReadOnly(not on)
        self._toolbar.setVisible(on)
        # No content reload — document already has correct content

    # ── md toggle ────────────────────────────────────────
    def _toggle_md_mode(self):
        if not self._md_mode:
            # WYSIWYG → MD
            md = self._edit.toMarkdown().strip()
            self._edit.setAcceptRichText(False)
            self._edit.setPlainText(md)
            self._md_mode = True
        else:
            # MD → WYSIWYG
            md = self._edit.toPlainText().strip()
            self._edit.setAcceptRichText(True)
            self._edit.setMarkdown(md)
            self._md_mode = False
        self._md_btn.setObjectName("tb_on" if self._md_mode else "tb_btn")
        self._md_btn.setStyle(self._md_btn.style())

    # ── formatting helpers ────────────────────────────────
    def _cursor(self): return self._edit.textCursor()

    def _md_wrap(self, prefix, suffix=""):
        c = self._cursor(); sel = c.selectedText() or "text"
        c.insertText(f"{prefix}{sel}{suffix}"); self._edit.setTextCursor(c)

    def _md_line_prefix(self, prefix):
        c = self._cursor()
        c.movePosition(QTextCursor.MoveOperation.StartOfLine)
        c.insertText(prefix); self._edit.setTextCursor(c)

    def _apply_bold(self):
        if self._md_mode: self._md_wrap("**", "**"); self._edit.setFocus(); return
        c = self._cursor(); fmt = QTextCharFormat()
        bold = c.charFormat().fontWeight() >= QFont.Weight.Bold
        fmt.setFontWeight(QFont.Weight.Normal if bold else QFont.Weight.Bold)
        c.mergeCharFormat(fmt); self._edit.setTextCursor(c); self._edit.setFocus()

    def _apply_italic(self):
        if self._md_mode: self._md_wrap("*", "*"); self._edit.setFocus(); return
        c = self._cursor(); fmt = QTextCharFormat()
        fmt.setFontItalic(not c.charFormat().fontItalic())
        c.mergeCharFormat(fmt); self._edit.setTextCursor(c); self._edit.setFocus()

    def _apply_underline(self):
        if self._md_mode: self._md_wrap("<u>", "</u>"); self._edit.setFocus(); return
        c = self._cursor(); fmt = QTextCharFormat()
        fmt.setFontUnderline(not c.charFormat().fontUnderline())
        c.mergeCharFormat(fmt); self._edit.setTextCursor(c); self._edit.setFocus()

    def _apply_heading(self, level):
        if self._md_mode:
            self._md_line_prefix("#" * level + " "); self._edit.setFocus(); return
        c = self._cursor(); bfmt = QTextBlockFormat()
        cur_lvl = c.blockFormat().headingLevel()
        new_level = 0 if cur_lvl == level else level
        bfmt.setHeadingLevel(new_level)
        c.mergeBlockFormat(bfmt)
        # Also apply char format for visible size and H2 uppercase
        cfmt = QTextCharFormat()
        if new_level == 1:
            cfmt.setFontPointSize(18)
            cfmt.setFontWeight(QFont.Weight.Bold)
            cfmt.setFontCapitalization(QFont.Capitalization.MixedCase)
        elif new_level == 2:
            cfmt.setFontPointSize(12)
            cfmt.setFontWeight(QFont.Weight.Bold)
            cfmt.setFontCapitalization(QFont.Capitalization.MixedCase)
        else:
            cfmt.setFontPointSize(0)
            cfmt.setFontWeight(QFont.Weight.Normal)
            cfmt.setFontCapitalization(QFont.Capitalization.MixedCase)
        c.select(QTextCursor.SelectionType.BlockUnderCursor)
        c.mergeCharFormat(cfmt)
        self._edit.setTextCursor(c); self._edit.setFocus()

    def _toggle_list(self, style: QTextListFormat.Style, md_prefix: str):
        if self._md_mode:
            self._md_line_prefix(md_prefix); self._edit.setFocus(); return
        c = self._cursor()
        doc = self._edit.document()
        start = c.selectionStart()
        end   = c.selectionEnd()

        # Collect all blocks covered by the selection (or the current block)
        blocks = []
        block = doc.findBlock(start)
        while block.isValid() and block.position() <= end:
            blocks.append(block)
            block = block.next()

        # Toggle OFF if every block is already in this list style
        all_listed = blocks and all(
            b.textList() and b.textList().format().style() == style
            for b in blocks
        )

        if all_listed:
            for b in blocks:
                lst = b.textList()
                if lst:
                    lst.remove(b)
                    cur2 = QTextCursor(b)
                    bfmt = QTextBlockFormat(); bfmt.setIndent(0)
                    cur2.setBlockFormat(bfmt)
        else:
            lf = QTextListFormat(); lf.setStyle(style)
            c.createList(lf)

        c.movePosition(QTextCursor.MoveOperation.EndOfBlock)
        self._edit.setTextCursor(c); self._edit.setFocus()

    def _apply_bullet(self):
        self._toggle_list(QTextListFormat.Style.ListDisc, "- ")

    def _apply_numbered(self):
        self._toggle_list(QTextListFormat.Style.ListDecimal, "1. ")

    def _apply_quote(self):
        if self._md_mode:
            self._md_line_prefix("> "); self._edit.setFocus(); return
        c = self._cursor()
        text = c.selectedText() or "Quote"
        c.insertHtml(
            f'<blockquote style="background-color:#1e1830;margin:6px 0;'
            f'padding:8px 12px;color:#a8a0cc;font-style:italic;">{text}</blockquote>'
        )
        self._edit.setTextCursor(c); self._edit.setFocus()

    def _apply_uppercase(self):
        if self._md_mode:
            self._edit.setFocus(); return
        c = self._cursor()
        if not c.hasSelection():
            self._edit.setFocus(); return
        cur_cap = c.charFormat().fontCapitalization()
        fmt = QTextCharFormat()
        fmt.setFontCapitalization(
            QFont.Capitalization.MixedCase
            if cur_cap == QFont.Capitalization.AllUppercase
            else QFont.Capitalization.AllUppercase
        )
        c.mergeCharFormat(fmt)
        self._edit.setTextCursor(c); self._edit.setFocus()

    def _apply_link(self):
        c = self._cursor()
        sel = c.selectedText()
        existing_url = c.charFormat().anchorHref() or ""
        dlg = _LinkDialog(self, display=sel, url=existing_url)
        if dlg.exec() != QDialog.DialogCode.Accepted: return
        display, url = dlg.values()
        if not url: return
        label = display or url
        if self._md_mode:
            c.insertText(f"[{label}]({url})")
        else:
            c.insertHtml(f'<a href="{url}">{label}</a>')
        self._edit.setTextCursor(c); self._edit.setFocus()

# ── CANVAS TAB ────────────────────────────────────────────
class CanvasTab(QWidget):
    def __init__(self, tab_id: str):
        super().__init__()
        self._tab_id = tab_id
        lo = QVBoxLayout(self); lo.setContentsMargins(0, 0, 0, 0)
        self._canvas = CanvasWidget()
        lo.addWidget(self._canvas)
        self.reload()

    def reload(self):
        self._canvas.set_content(load_canvas(self._tab_id))

    def save(self):
        save_canvas(self._tab_id, self._canvas.get_content())

    def set_edit(self, on: bool):
        self._canvas.set_edit(on)

# ── STATES TAB ────────────────────────────────────────────
class StatesTab(QWidget):
    def __init__(self):
        super().__init__()
        self._states = []
        self._cur_idx = 0
        self._edit_mode = False
        self._build()
        self.reload()

    def _build(self):
        lo = QHBoxLayout(self); lo.setContentsMargins(0, 0, 0, 0); lo.setSpacing(0)

        # Col 1: state list
        col1 = QWidget(); col1.setFixedWidth(180)
        col1.setStyleSheet(f"background:{C['bg2']};border-right:1px solid {C['border']};")
        c1v = QVBoxLayout(col1); c1v.setContentsMargins(8, 10, 8, 8); c1v.setSpacing(4)
        hdr = QLabel("STATES"); hdr.setObjectName("col_header"); c1v.addWidget(hdr)
        self._state_list = QListWidget()
        self._state_list.currentRowChanged.connect(self._on_state_selected)
        self._state_list.itemDoubleClicked.connect(self._on_item_double_clicked)
        self._state_list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self._state_list.setDragEnabled(False)
        self._state_list.setAcceptDrops(False)
        self._state_list.setDropIndicatorShown(False)
        self._state_list.model().rowsMoved.connect(self._on_rows_moved)
        self._state_list.setStyleSheet(
            f"QListWidget {{background:{C['bg2']};border:none;border-radius:6px;}}"
            f"QListWidget::item {{padding:6px 8px;border-radius:4px;}}"
            f"QListWidget::item:selected {{background:{C['accent']};color:#fff;}}"
        )
        c1v.addWidget(self._state_list, 1)

        # Action buttons (hidden in read-only mode)
        self._add_btn = QPushButton("+ Add state"); self._add_btn.setObjectName("small")
        self._add_btn.clicked.connect(self._add_state)
        self._rename_btn = QPushButton("Rename"); self._rename_btn.setObjectName("small")
        self._rename_btn.clicked.connect(self._rename_state)
        self._del_btn = QPushButton("Delete"); self._del_btn.setObjectName("small")
        self._del_btn.setStyleSheet(
            f"background:{C['bg3']};border:1px solid {C['danger']};color:{C['danger']};"
            f"border-radius:6px;padding:4px 10px;font-size:11px;text-align:center;"
        )
        self._del_btn.clicked.connect(self._delete_state)
        for b in [self._add_btn, self._rename_btn, self._del_btn]:
            b.setVisible(False); c1v.addWidget(b)
        lo.addWidget(col1)

        # Col 2: per-state canvas
        col2 = QWidget()
        col2.setStyleSheet(f"background:{C['bg']};border-right:1px solid {C['border']};")
        c2v = QVBoxLayout(col2); c2v.setContentsMargins(0, 0, 0, 0)
        self._state_title = QLabel(""); self._state_title.setObjectName("h2")
        self._state_title.setContentsMargins(14, 10, 14, 4)
        c2v.addWidget(self._state_title)
        self._middle = CanvasWidget(); c2v.addWidget(self._middle, 1)
        lo.addWidget(col2, 1)

        # Col 3: actions.md canvas
        col3 = QWidget()
        col3.setStyleSheet(f"background:{C['bg2']};")
        c3v = QVBoxLayout(col3); c3v.setContentsMargins(0, 0, 0, 0)
        rlbl = QLabel("ACTION LIBRARY"); rlbl.setObjectName("col_header")
        rlbl.setContentsMargins(14, 10, 14, 4)
        c3v.addWidget(rlbl)
        self._right = CanvasWidget(); c3v.addWidget(self._right, 1)
        lo.addWidget(col3, 1)

    def reload(self):
        self._states = load_states_index()
        self._state_list.blockSignals(True)
        self._state_list.clear()
        for s in self._states:
            self._state_list.addItem(s["label"])
        self._state_list.blockSignals(False)
        self._right.set_content(load_actions())
        if self._states:
            idx = min(self._cur_idx, len(self._states) - 1)
            self._state_list.setCurrentRow(idx)
            self._load_state(idx)

    def _load_state(self, idx):
        if 0 <= idx < len(self._states):
            self._cur_idx = idx
            s = self._states[idx]
            self._state_title.setText(s["label"])
            self._middle.set_content(load_state_canvas(s["id"]))

    def _on_state_selected(self, row):
        if row < 0: return
        if self._edit_mode:
            # Auto-save current state canvas before switching
            if 0 <= self._cur_idx < len(self._states):
                save_state_canvas(self._states[self._cur_idx]["id"], self._middle.get_content())
        self._load_state(row)

    def set_edit(self, on: bool):
        self._edit_mode = on
        self._middle.set_edit(on)
        self._right.set_edit(on)
        self._state_list.setDragEnabled(on)
        self._state_list.setAcceptDrops(on)
        for b in [self._add_btn, self._rename_btn, self._del_btn]:
            b.setVisible(on)

    def save(self):
        if self._states and 0 <= self._cur_idx < len(self._states):
            save_state_canvas(self._states[self._cur_idx]["id"], self._middle.get_content())
        save_actions(self._right.get_content())
        save_states_index(self._states)

    def _validate_state_name(self, text: str) -> bool:
        if _INVALID_NAME_CHARS.search(text):
            QMessageBox.warning(self, "Invalid Name",
                "State names cannot contain:  \\ / : * ? \" < > |\n\n"
                "These characters are not allowed in file names.")
            return False
        return True

    def _add_state(self):
        text, ok = QInputDialog.getText(self, "Add State", "State name:")
        if not ok or not text.strip(): return
        if not self._validate_state_name(text.strip()): return
        sid = text.strip().lower().replace(" ", "_")
        self._states.append({"id": sid, "label": text.strip()})
        save_states_index(self._states)
        self._state_list.addItem(text.strip())
        self._state_list.setCurrentRow(len(self._states) - 1)

    def _rename_state(self):
        if not self._states: return
        cur = self._states[self._cur_idx]
        text, ok = QInputDialog.getText(self, "Rename State", "New name:", text=cur["label"])
        if not ok or not text.strip(): return
        if not self._validate_state_name(text.strip()): return
        cur["label"] = text.strip()
        self._state_list.currentItem().setText(text.strip())
        self._state_title.setText(text.strip())
        save_states_index(self._states)

    def _delete_state(self):
        if not self._states: return
        label = self._states[self._cur_idx]["label"]
        if QMessageBox.question(
            self, "Delete State", f"Delete '{label}'?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        ) != QMessageBox.StandardButton.Yes:
            return
        self._states.pop(self._cur_idx)
        save_states_index(self._states)
        self._state_list.takeItem(self._cur_idx)
        self._cur_idx = max(0, self._cur_idx - 1)
        if self._states: self._load_state(self._cur_idx)
        else: self._state_title.setText(""); self._middle.set_content("")

    def _on_rows_moved(self, *_):
        by_label = {s["label"]: s for s in self._states}
        self._states = [
            by_label[self._state_list.item(i).text()]
            for i in range(self._state_list.count())
            if self._state_list.item(i).text() in by_label
        ]
        self._cur_idx = self._state_list.currentRow()
        save_states_index(self._states)

    def _on_item_double_clicked(self, _item):
        if self._edit_mode:
            self._rename_state()

# ── DND TAB ───────────────────────────────────────────────
class DndTab(QWidget):
    dnd_started           = pyqtSignal()
    dnd_ended             = pyqtSignal()
    internet_work_started = pyqtSignal()
    internet_work_ended   = pyqtSignal()
    deep_work_done        = pyqtSignal()
    deep_work_started     = pyqtSignal(int)
    deep_work_cancelled   = pyqtSignal()
    deep_work_tick        = pyqtSignal(int)

    def __init__(self):
        super().__init__()
        self._dw_active = False
        self._iw_active = False
        self._dnd_active = False
        self._ct_active = False       # custom timer active
        self._dw_remaining = 0
        self._iw_start = None
        self._dnd_start = None
        self._dw_auto_completing = False
        self._tick = QTimer(self); self._tick.timeout.connect(self._on_tick)
        self._build()

    def _build(self):
        data = load_tab_data("dnd")
        self._deep_work_mins = data.get("deep_work_minutes", 90)
        lo = QVBoxLayout(self); lo.setContentsMargins(24, 20, 24, 20); lo.setSpacing(16)

        self._tlbl = QLabel("")
        self._tlbl.setObjectName("timer")
        self._tlbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._tlbl.setVisible(False)
        lo.addWidget(self._tlbl)

        hint = QLabel("Tap to start  ·  tap again to stop")
        hint.setObjectName("sub"); hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lo.addWidget(hint)

        self._dw_btn = QPushButton(f"{self._deep_work_mins}min Deep Work")
        self._dw_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._dw_btn.clicked.connect(self._toggle_deep_work)
        lo.addWidget(self._dw_btn)

        self._iw_btn = QPushButton("Internet Work")
        self._iw_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._iw_btn.clicked.connect(self._toggle_internet_work)
        lo.addWidget(self._iw_btn)

        self._dnd_btn = QPushButton("DND")
        self._dnd_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._dnd_btn.clicked.connect(self._toggle_dnd)
        lo.addWidget(self._dnd_btn)

        # Separator
        div = QFrame(); div.setFrameShape(QFrame.Shape.HLine); div.setObjectName("div")
        lo.addWidget(div)

        # Custom timer row
        ct_row = QHBoxLayout(); ct_row.setSpacing(8)
        ct_lbl = QLabel("Custom timer:"); ct_lbl.setObjectName("sub")
        self._ct_input = QLineEdit("01:30")
        self._ct_input.setFixedWidth(70)
        self._ct_input.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._ct_input.setToolTip("HH:MM or MM:SS")
        self._ct_btn = QPushButton("▶  Start")
        self._ct_btn.setObjectName("small")
        self._ct_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._ct_btn.clicked.connect(self._toggle_custom)
        ct_row.addWidget(ct_lbl); ct_row.addWidget(self._ct_input)
        ct_row.addWidget(self._ct_btn); ct_row.addStretch()
        lo.addLayout(ct_row)
        lo.addStretch()

    def _set_active(self, btn):
        btn.setObjectName("dnd_active"); btn.setStyle(btn.style())

    def _set_inactive(self, btn):
        btn.setObjectName(""); btn.setStyle(btn.style())

    def _set_disabled(self, btn):
        btn.setEnabled(False)
        btn.setStyleSheet(
            f"color:{C['dim']};background:{C['bg3']};border:1px solid {C['border']};"
            f"border-radius:8px;padding:8px 14px;"
        )

    def _set_enabled(self, btn):
        btn.setEnabled(True); btn.setStyleSheet("")

    def _toggle_deep_work(self):
        if not self._dw_active:
            self._dw_active = True
            self._dw_remaining = self._deep_work_mins * 60
            self._set_active(self._dw_btn)
            self._set_disabled(self._dnd_btn)
            self._set_disabled(self._ct_btn); self._ct_input.setEnabled(False)
            self._tlbl.setVisible(True)
            self._update_display()
            self.deep_work_started.emit(self._dw_remaining)
            if not self._tick.isActive(): self._tick.start(1000)
        else:
            self._dw_active = False
            self._dw_remaining = 0
            self._set_inactive(self._dw_btn)
            if not self._iw_active: self._set_enabled(self._dnd_btn)
            self._set_enabled(self._ct_btn); self._ct_input.setEnabled(True)
            self._update_display()
            if not self._dw_auto_completing:
                self.deep_work_cancelled.emit()
            if not self._iw_active and not self._dnd_active:
                self._tlbl.setText(""); self._tlbl.setVisible(False); self._tick.stop()

    def _toggle_internet_work(self):
        if not self._iw_active:
            self._iw_active = True
            self._iw_start = datetime.now()
            self._set_active(self._iw_btn)
            self._set_disabled(self._dnd_btn)
            self._tlbl.setVisible(True)
            self.internet_work_started.emit()
            if not self._tick.isActive(): self._tick.start(1000)
        else:
            self._iw_active = False
            self._iw_start = None
            self._set_inactive(self._iw_btn)
            if not self._dw_active and not self._ct_active: self._set_enabled(self._dnd_btn)
            self.internet_work_ended.emit()
            if not self._dw_active and not self._ct_active and not self._dnd_active:
                self._tlbl.setText(""); self._tlbl.setVisible(False); self._tick.stop()
            else:
                self._update_display()

    def _toggle_dnd(self):
        if not self._dnd_active:
            self._dnd_active = True
            self._dnd_start = datetime.now()
            self._set_active(self._dnd_btn)
            self._set_disabled(self._dw_btn)
            self._set_disabled(self._iw_btn)
            self._set_disabled(self._ct_btn); self._ct_input.setEnabled(False)
            self._tlbl.setVisible(True)
            self.dnd_started.emit()
            if not self._tick.isActive(): self._tick.start(1000)
        else:
            self._dnd_active = False
            self._dnd_start = None
            self._set_inactive(self._dnd_btn)
            self._set_enabled(self._dw_btn)
            self._set_enabled(self._iw_btn)
            self._set_enabled(self._ct_btn); self._ct_input.setEnabled(True)
            self.dnd_ended.emit()
            if not self._dw_active and not self._ct_active and not self._iw_active:
                self._tlbl.setText(""); self._tlbl.setVisible(False); self._tick.stop()
            else:
                self._update_display()

    def _toggle_custom(self):
        if not self._ct_active:
            text = self._ct_input.text().strip()
            parts = text.split(":")
            try:
                if len(parts) == 2:
                    a, b = int(parts[0]), int(parts[1])
                    secs = a * 3600 + b * 60 if a < 100 else a * 60 + b
                elif len(parts) == 1:
                    secs = int(parts[0]) * 60
                else:
                    raise ValueError
                if secs <= 0: raise ValueError
            except ValueError:
                self._ct_input.setStyleSheet(f"border:1px solid {C['danger']};")
                return
            self._ct_input.setStyleSheet("")
            self._ct_active = True
            self._dw_active = True
            self._dw_remaining = secs
            self._set_active(self._ct_btn)
            self._ct_btn.setText("■  Stop")
            self._ct_input.setEnabled(False)
            self._set_disabled(self._dw_btn)
            self._set_disabled(self._dnd_btn)
            self._tlbl.setVisible(True)
            self._update_display()
            self.deep_work_started.emit(self._dw_remaining)
            if not self._tick.isActive(): self._tick.start(1000)
        else:
            self._ct_active = False
            self._dw_active = False
            self._dw_remaining = 0
            self._set_inactive(self._ct_btn)
            self._ct_btn.setText("▶  Start")
            self._ct_btn.setObjectName("small"); self._ct_btn.setStyle(self._ct_btn.style())
            self._ct_input.setEnabled(True)
            self._set_enabled(self._dw_btn)
            if not self._iw_active: self._set_enabled(self._dnd_btn)
            if not self._dw_auto_completing:
                self.deep_work_cancelled.emit()
            if not self._iw_active and not self._dnd_active:
                self._tlbl.setText(""); self._tlbl.setVisible(False); self._tick.stop()
            else:
                self._update_display()

    def _on_tick(self):
        if self._dw_active:
            self._dw_remaining -= 1
            if self._dw_remaining <= 0:
                self._dw_remaining = 0
                self._update_display()
                try:
                    import winsound
                    winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
                except Exception:
                    pass
                self.deep_work_done.emit()
                self._dw_auto_completing = True
                if self._ct_active:
                    self._toggle_custom()
                else:
                    self._toggle_deep_work()
                self._dw_auto_completing = False
                return
            self.deep_work_tick.emit(self._dw_remaining)
        self._update_display()

    def _update_display(self):
        if self._dw_active:
            m, s = divmod(self._dw_remaining, 60)
            self._tlbl.setText(f"{m:02d}:{s:02d}")
        elif self._dnd_active and self._dnd_start:
            e = int((datetime.now() - self._dnd_start).total_seconds())
            h, r = divmod(e, 3600); m, s = divmod(r, 60)
            self._tlbl.setText(f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}")
        elif self._iw_active and self._iw_start:
            e = int((datetime.now() - self._iw_start).total_seconds())
            h, r = divmod(e, 3600); m, s = divmod(r, 60)
            self._tlbl.setText(f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}")

    def set_edit(self, on): pass

# ── RENAMEABLE TAB BAR ────────────────────────────────────
class RenameableTabBar(QTabBar):
    tab_renamed          = pyqtSignal(int, str)
    tab_delete_requested = pyqtSignal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._editor = None
        self._editing_idx = None
        self._tab_ids_ref = []  # shared reference to MainPanel._tab_ids
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._ctx_menu)

    def _is_system(self, idx):
        if idx < len(self._tab_ids_ref):
            return self._tab_ids_ref[idx] in ("states", "dnd")
        return False

    def _start_rename(self, idx):
        # Dismiss any existing editor first
        if self._editor:
            self._editor.blockSignals(True)
            self._editor.deleteLater()
            self._editor = None; self._editing_idx = None
        self._editing_idx = idx
        rect = self.tabRect(idx)
        self._editor = QLineEdit(self)
        self._editor.setText(self.tabText(idx))
        self._editor.setGeometry(rect.adjusted(4, 4, -4, -4))
        self._editor.setStyleSheet(
            f"background:{C['bg3']};color:{C['text']};border:1px solid {C['accent']};"
            f"border-radius:4px;padding:2px 6px;font-size:12px;"
        )
        self._editor.selectAll(); self._editor.show(); self._editor.setFocus()
        self._editor.returnPressed.connect(self._commit)
        self._editor.editingFinished.connect(self._commit)

    def mouseDoubleClickEvent(self, e):
        idx = self.tabAt(e.pos())
        if idx < 0: return
        self._start_rename(idx)

    def _commit(self):
        if not self._editor or self._editing_idx is None: return
        self._editor.blockSignals(True)
        new_text = self._editor.text().strip()
        idx = self._editing_idx
        if new_text:
            self.setTabText(idx, new_text)
            self.tab_renamed.emit(idx, new_text)
        self._editor.deleteLater(); self._editor = None; self._editing_idx = None

    def _ctx_menu(self, pos):
        idx = self.tabAt(pos)
        if idx < 0 or self._is_system(idx): return
        menu = QMenu(self); menu.setStyleSheet(SS)
        menu.addAction("Rename", lambda: self._start_rename(idx))
        menu.addSeparator()
        a = menu.addAction("Delete…"); a.triggered.connect(lambda: self.tab_delete_requested.emit(idx))
        menu.exec(self.mapToGlobal(pos))

# ── MAIN PANEL ────────────────────────────────────────────
class MainPanel(BD):
    dnd_started            = pyqtSignal()
    dnd_ended              = pyqtSignal()
    internet_work_started  = pyqtSignal()
    internet_work_ended    = pyqtSignal()
    deep_work_done         = pyqtSignal()
    deep_work_started      = pyqtSignal(int)
    deep_work_cancelled    = pyqtSignal()
    deep_work_tick         = pyqtSignal(int)
    panel_hidden_dw_active = pyqtSignal()

    W = 900; H = 600

    def __init__(self):
        super().__init__()
        self.setMinimumSize(self.W, self.H)
        self._edit_on = False
        self._tab_ids = []
        self._tab_widgets = {}
        self._build()
        # Restore saved geometry
        cfg = load_config()
        g = cfg.get("panel_geometry", {})
        if g:
            self.setGeometry(
                g.get("x", 100), g.get("y", 100),
                max(g.get("w", self.W), self.W),
                max(g.get("h", self.H), self.H)
            )

    def _build(self):
        lo = QVBoxLayout(self); lo.setContentsMargins(2, 2, 2, 12); lo.setSpacing(0)
        self._tabbar = RenameableTabBar()
        self._tabbar._tab_ids_ref = self._tab_ids
        self._tabbar.tab_renamed.connect(self._on_tab_renamed)
        self._tabbar.tab_delete_requested.connect(self._delete_tab)
        self._tabbar.tabMoved.connect(self._on_tab_moved)
        self._tabs = QTabWidget(); self._tabs.setTabBar(self._tabbar)
        self._tabs.setStyleSheet(SS)

        cfg = load_config()
        labels = cfg.get("tab_labels", {})

        # States (always first)
        states_w = StatesTab()
        self._tabs.addTab(states_w, labels.get("states", "States"))
        self._tab_ids.append("states")
        self._tab_widgets["states"] = states_w

        # User-defined canvas tabs
        for t in cfg.get("user_tabs", DEFAULT_CONFIG["user_tabs"]):
            w = CanvasTab(t["id"])
            self._tabs.addTab(w, t["label"])
            self._tab_ids.append(t["id"])
            self._tab_widgets[t["id"]] = w

        # DND (always last)
        dnd_w = DndTab()
        self._tabs.addTab(dnd_w, labels.get("dnd", "DND"))
        self._tab_ids.append("dnd")
        self._tab_widgets["dnd"] = dnd_w

        # Wire DND signals
        dnd_w.dnd_started.connect(self.dnd_started)
        dnd_w.dnd_ended.connect(self.dnd_ended)
        dnd_w.internet_work_started.connect(self.internet_work_started)
        dnd_w.internet_work_ended.connect(self.internet_work_ended)
        dnd_w.deep_work_done.connect(self.deep_work_done)
        dnd_w.deep_work_started.connect(self.deep_work_started)
        dnd_w.deep_work_cancelled.connect(self.deep_work_cancelled)
        dnd_w.deep_work_tick.connect(self.deep_work_tick)

        # Corner: [+] [Edit/Save] [✕]
        cw = QWidget(); ch = QHBoxLayout(cw); ch.setContentsMargins(0, 6, 10, 0); ch.setSpacing(6)
        plus_btn = QPushButton("+"); plus_btn.setObjectName("small")
        plus_btn.setFixedSize(28, 28)
        plus_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        plus_btn.clicked.connect(self._add_tab)
        self._edit_btn = QPushButton("Edit"); self._edit_btn.setObjectName("edit_btn")
        self._edit_btn.setFixedHeight(30); self._edit_btn.setMinimumWidth(60)
        self._edit_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._edit_btn.clicked.connect(self._toggle_edit)
        close = QPushButton("✕"); close.setObjectName("ghost")
        close.setFixedSize(28, 28); close.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        close.clicked.connect(self.hide)
        ch.addWidget(plus_btn); ch.addWidget(self._edit_btn); ch.addWidget(close)
        self._tabs.setCornerWidget(cw, Qt.Corner.TopRightCorner)
        lo.addWidget(self._tabs)

        # Resize grip — bottom-right corner
        grip_row = QHBoxLayout(); grip_row.setContentsMargins(0, 0, 4, 0)
        grip_row.addStretch()
        grip = QSizeGrip(self); grip.setFixedSize(14, 14)
        grip_row.addWidget(grip)
        lo.addLayout(grip_row)

    def show_centre(self):
        cfg = load_config()
        if cfg.get("panel_geometry"):
            self.show()   # restore saved position instead of centring
        else:
            super().show_centre()

    # ── edit toggle ───────────────────────────────────────
    def _toggle_edit(self):
        if not self._edit_on:
            self._edit_on = True
            self._edit_btn.setText("Save"); self._edit_btn.setObjectName("save_btn")
            self._edit_btn.setStyle(self._edit_btn.style())
            self._tabbar.setMovable(True)
        else:
            self._save_all()
            self._edit_on = False
            self._edit_btn.setText("Edit"); self._edit_btn.setObjectName("edit_btn")
            self._edit_btn.setStyle(self._edit_btn.style())
            self._tabbar.setMovable(False)
        for w in self._tab_widgets.values():
            if hasattr(w, "set_edit"): w.set_edit(self._edit_on)

    def _save_all(self):
        for w in self._tab_widgets.values():
            if hasattr(w, "save"): w.save()
        for w in self._tab_widgets.values():
            if hasattr(w, "reload"): w.reload()

    # ── tab management ────────────────────────────────────
    def _add_tab(self):
        cfg = load_config()
        user_tabs = cfg.get("user_tabs", [])
        existing = {t["id"] for t in user_tabs}
        tid = "new"; i = 0
        while tid in existing: i += 1; tid = f"new{i}"
        user_tabs.append({"id": tid, "label": tid})
        cfg["user_tabs"] = user_tabs; save_config(cfg)
        path = get_data_folder() / f"{tid}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists(): path.write_text("")
        dnd_idx = self._tab_ids.index("dnd")
        w = CanvasTab(tid)
        self._tabs.insertTab(dnd_idx, w, tid)
        self._tab_ids.insert(dnd_idx, tid)
        self._tab_widgets[tid] = w
        self._tabs.setCurrentIndex(dnd_idx)
        self._tabbar._start_rename(dnd_idx)

    def _on_tab_renamed(self, idx, new_label):
        if idx >= len(self._tab_ids): return
        old_id = self._tab_ids[idx]
        cfg = load_config()
        if old_id in ("states", "dnd"):
            cfg.setdefault("tab_labels", {})[old_id] = new_label
            save_config(cfg); return
        new_id = new_label.lower().replace(" ", "_").replace(" ", "_")
        if new_id == old_id:
            for t in cfg.get("user_tabs", []):
                if t["id"] == old_id: t["label"] = new_label; break
            save_config(cfg); return
        old_path = get_data_folder() / f"{old_id}.md"
        new_path = get_data_folder() / f"{new_id}.md"
        if old_path.exists() and not new_path.exists():
            old_path.rename(new_path)
        for t in cfg.get("user_tabs", []):
            if t["id"] == old_id:
                t["id"] = new_id; t["label"] = new_label; break
        self._tab_ids[idx] = new_id
        w = self._tab_widgets.pop(old_id)
        self._tab_widgets[new_id] = w
        if isinstance(w, CanvasTab): w._tab_id = new_id
        save_config(cfg)

    def _delete_tab(self, idx):
        if idx >= len(self._tab_ids): return
        tid = self._tab_ids[idx]
        if tid in ("states", "dnd"): return
        label = self._tabs.tabText(idx)
        text, ok = QInputDialog.getText(
            self, "Delete Tab", f"Type  {label.upper()}  to confirm deletion:"
        )
        if not ok or text.strip() != label.upper(): return
        path = get_data_folder() / f"{tid}.md"
        if path.exists(): path.unlink()
        cfg = load_config()
        cfg["user_tabs"] = [t for t in cfg.get("user_tabs", []) if t["id"] != tid]
        save_config(cfg)
        self._tabs.removeTab(idx)
        self._tab_ids.pop(idx)
        self._tab_widgets.pop(tid, None)

    def _on_tab_moved(self, from_idx, to_idx):
        self._tab_ids.insert(to_idx, self._tab_ids.pop(from_idx))
        cfg = load_config()
        existing = {t["id"]: t for t in cfg.get("user_tabs", [])}
        cfg["user_tabs"] = [existing[tid] for tid in self._tab_ids if tid in existing]
        save_config(cfg)

    # ── navigation ────────────────────────────────────────
    def open_states(self):
        idx = self._tab_ids.index("states") if "states" in self._tab_ids else 0
        self._tabs.setCurrentIndex(idx); self.show_centre()

    def open_dnd(self):
        idx = self._tab_ids.index("dnd") if "dnd" in self._tab_ids else len(self._tab_ids) - 1
        self._tabs.setCurrentIndex(idx); self.show_centre()

    def recall_dnd(self):
        self.open_dnd(); self.raise_(); self.activateWindow()

    def hideEvent(self, e):
        super().hideEvent(e)
        r = self.geometry()
        cfg = load_config()
        cfg["panel_geometry"] = {"x": r.x(), "y": r.y(), "w": r.width(), "h": r.height()}
        save_config(cfg)
        dnd_w = self._tab_widgets.get("dnd")
        if dnd_w and dnd_w._dw_active:
            self.panel_hidden_dw_active.emit()

# ── DIALOGS ───────────────────────────────────────────────
class IdleDialog(BD):
    def __init__(self, cfg):
        super().__init__(); self.open_panel = False; self.setMinimumWidth(320)
        lo = QVBoxLayout(self); lo.setContentsMargins(28, 26, 28, 26); lo.setSpacing(16)
        q = QLabel(cfg.get("idle_question", "Have you lost focus?"))
        q.setObjectName("h1"); q.setAlignment(Qt.AlignmentFlag.AlignCenter); q.setWordWrap(True)
        lo.addWidget(q)
        row = QHBoxLayout(); row.setSpacing(10)
        yes = QPushButton("Yes"); yes.setObjectName("yes")
        no  = QPushButton("No");  no.setObjectName("no")
        yes.clicked.connect(self._yes); no.clicked.connect(self.reject)
        row.addWidget(yes); row.addWidget(no); lo.addLayout(row)

    def _yes(self): self.open_panel = True; self.accept()

class AppDialog(BD):
    def __init__(self, app_name, cfg):
        super().__init__(); self.open_panel = False; self.setMinimumWidth(310)
        lo = QVBoxLayout(self); lo.setContentsMargins(28, 26, 28, 26); lo.setSpacing(16)
        q = QLabel(f"Opening {app_name}?\nHave you lost focus?")
        q.setObjectName("h1"); q.setAlignment(Qt.AlignmentFlag.AlignCenter); q.setWordWrap(True)
        lo.addWidget(q)
        row = QHBoxLayout(); row.setSpacing(10)
        yes = QPushButton("Yes"); yes.setObjectName("yes")
        no  = QPushButton("No — intentional"); no.setObjectName("no")
        yes.clicked.connect(self._yes); no.clicked.connect(self.reject)
        row.addWidget(yes); row.addWidget(no); lo.addLayout(row)

    def _yes(self): self.open_panel = True; self.accept()

class SettingsDialog(BD):
    def __init__(self):
        super().__init__()
        self.cfg = load_config()
        self.setMinimumWidth(460); self.setMinimumHeight(380)
        self._build()

    def _build(self):
        lo = QVBoxLayout(self); lo.setContentsMargins(24, 22, 24, 22); lo.setSpacing(14)
        t = QLabel("Settings"); t.setObjectName("h1"); lo.addWidget(t)
        tabs = QTabWidget(); tabs.setStyleSheet(SS)
        tabs.addTab(self._gen(), "General")
        tabs.addTab(self._apps(), "Watched Apps")
        api_tab = self._api_tab()
        tabs.addTab(api_tab, "API")
        tabs.setTabEnabled(2, False)
        lo.addWidget(tabs)
        row = QHBoxLayout()
        save = QPushButton("Save"); save.setObjectName("yes"); save.clicked.connect(self._save)
        cancel = QPushButton("Cancel"); cancel.clicked.connect(self.reject)
        row.addWidget(save); row.addWidget(cancel); lo.addLayout(row)

    def _gen(self):
        w = QWidget(); lo = QVBoxLayout(w); lo.setSpacing(8)
        lo.addWidget(QLabel("Idle threshold (minutes):"))
        self._is = QLineEdit(str(self.cfg.get("idle_threshold_minutes", 5)))
        self._is.setValidator(QIntValidator(1, 60)); lo.addWidget(self._is)
        lo.addWidget(QLabel("Check interval (seconds):"))
        self._cs = QLineEdit(str(self.cfg.get("check_interval_seconds", 10)))
        self._cs.setValidator(QIntValidator(5, 60)); lo.addWidget(self._cs)
        lo.addWidget(QLabel("Idle question:"))
        self._q1 = QLineEdit(self.cfg.get("idle_question", "Have you lost focus?")); lo.addWidget(self._q1)
        lo.addWidget(QLabel("Data folder:"))
        df_row = QHBoxLayout()
        self._df = QLineEdit(self.cfg.get("data_folder", DEFAULT_CONFIG["data_folder"]))
        browse = QPushButton("Browse"); browse.setObjectName("small")
        browse.clicked.connect(self._browse_data_folder)
        df_row.addWidget(self._df, 1); df_row.addWidget(browse)
        lo.addLayout(df_row)
        lo.addStretch(); return w

    def _browse_data_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Select Data Folder", self._df.text())
        if folder: self._df.setText(folder)

    def _apps(self):
        w = QWidget(); lo = QVBoxLayout(w); lo.setSpacing(8)
        lo.addWidget(QLabel("key=Display Name (one per line):"))
        self._ae = QTextEdit()
        self._ae.setText("\n".join(f"{k}={v}" for k, v in self.cfg.get("watched_apps", {}).items()))
        lo.addWidget(self._ae); return w

    def _api_tab(self):
        w = QWidget(); lo = QVBoxLayout(w); lo.setContentsMargins(16, 16, 16, 16); lo.setSpacing(8)
        lbl = QLabel("Future LLM API configuration.\n\nThis tab will be used in a future version.")
        lbl.setObjectName("sub"); lbl.setWordWrap(True); lo.addWidget(lbl)
        lo.addStretch(); return w

    def _save(self):
        cfg = load_config()
        cfg["idle_threshold_minutes"] = int(self._is.text() or 5)
        cfg["check_interval_seconds"] = int(self._cs.text() or 10)
        cfg["idle_question"]  = self._q1.text().strip()
        cfg["data_folder"]    = self._df.text().strip()
        apps = {}
        for line in self._ae.toPlainText().splitlines():
            if "=" in line:
                k, _, v = line.partition("="); apps[k.strip().lower()] = v.strip()
        cfg["watched_apps"] = apps
        save_config(cfg); self.accept()

# ── FIRST-RUN SETUP ───────────────────────────────────────
def first_run_setup():
    msg = QMessageBox()
    msg.setWindowTitle("FocusGuard — First Run Setup")
    msg.setText("Choose where to store your FocusGuard data files.\n\nPick a Google Drive, OneDrive, or local folder to keep your states, goals, and settings synced and backed up.")
    msg.setInformativeText(f"Default: {DEFAULT_CONFIG['data_folder']}")
    msg.addButton("Use Default", QMessageBox.ButtonRole.AcceptRole)
    choose = msg.addButton("Choose Folder", QMessageBox.ButtonRole.ActionRole)
    msg.exec()
    cfg = dict(DEFAULT_CONFIG)
    if msg.clickedButton() == choose:
        folder = QFileDialog.getExistingDirectory(None, "Choose Data Folder")
        if folder: cfg["data_folder"] = folder
    save_config(cfg)

# ── MAIN CONTROLLER ───────────────────────────────────────
class FocusGuard(QObject):
    def __init__(self):
        super().__init__()
        self.app = QApplication(sys.argv); self.app.setStyleSheet(SS)
        self.app.setQuitOnLastWindowClosed(False)
        pal = QPalette()
        pal.setColor(QPalette.ColorRole.Window,      QColor(C['bg']))
        pal.setColor(QPalette.ColorRole.WindowText,  QColor(C['text']))
        pal.setColor(QPalette.ColorRole.Base,        QColor(C['bg2']))
        pal.setColor(QPalette.ColorRole.Button,      QColor(C['bg3']))
        pal.setColor(QPalette.ColorRole.ButtonText,  QColor(C['text']))
        pal.setColor(QPalette.ColorRole.Highlight,   QColor(C['accent']))
        pal.setColor(QPalette.ColorRole.HighlightedText, QColor('#ffffff'))
        self.app.setPalette(pal)
        if not CONFIG_FILE.exists():
            first_run_setup()
        generate_icons()
        self.sig = Sig(); self.monitor = Monitor(self.sig)
        self._dlg = None; self._dnd_active = False
        self._panel = MainPanel()
        self._panel.dnd_started.connect(self._on_dnd_started)
        self._panel.dnd_ended.connect(self._on_dnd_ended)
        self._panel.internet_work_started.connect(self._on_iw_started)
        self._panel.internet_work_ended.connect(self._on_iw_ended)
        self._panel.deep_work_done.connect(self._on_deep_work_done)
        self._overlay = DeepWorkOverlay()
        self._overlay.clicked.connect(self._on_overlay_clicked)
        self._panel.deep_work_started.connect(self._on_dw_started)
        self._panel.deep_work_tick.connect(self._overlay.update_time)
        self._panel.deep_work_done.connect(self._on_dw_ended_overlay)
        self._panel.deep_work_cancelled.connect(self._on_dw_ended_overlay)
        self._panel.panel_hidden_dw_active.connect(self._on_panel_hidden_dw)
        self.sig.idle.connect(self._on_idle)
        self.sig.app.connect(self._on_app)
        self._fidx = 0; self._atimer = QTimer(); self._atimer.timeout.connect(self._nf)
        self._dnd_icons = (
            [pil_to_qicon(ICONS_DIR / f"dnd_{i:02d}.png") for i in range(ICON_FRAMES)]
            if SCREEN_MONITOR_AVAILABLE else []
        )
        self._purple = (
            pil_to_qicon(ICONS_DIR / "purple.png")
            if SCREEN_MONITOR_AVAILABLE else _fb("#7c6aff")
        )
        self._build_tray()
        self.monitor.start()

    def _build_tray(self):
        self.tray = QSystemTrayIcon(self._purple)
        self.tray.setToolTip("FocusGuard — Active")
        self.tray.activated.connect(self._tray_act)
        menu = QMenu(); menu.setStyleSheet(SS)
        menu.addAction(self._act("Settings", self._show_settings))
        menu.addSeparator()
        menu.addAction(self._act("Quit", self._quit))
        self.tray.setContextMenu(menu); self.tray.show()
        self.tray.showMessage(
            "FocusGuard", "Active — left-click to open.",
            QSystemTrayIcon.MessageIcon.Information, 2500
        )

    def _act(self, label, fn):
        a = QAction(label, self.app); a.triggered.connect(fn); return a

    def _tray_act(self, reason):
        if reason != QSystemTrayIcon.ActivationReason.Trigger: return
        if self._dnd_active: self._panel.recall_dnd()
        else: self._panel.open_states()

    def _on_dnd_started(self):
        self._dnd_active = True
        self.monitor.dnd = True
        self.monitor.reset_idle()
        self.tray.setToolTip("FocusGuard — DND")
        if self._dnd_icons: self._fidx = 0; self._atimer.start(80)

    def _on_dnd_ended(self):
        self._dnd_active = False
        self.monitor.dnd = False
        self.monitor.reset_idle()
        self.tray.setToolTip("FocusGuard — Active")
        self._atimer.stop(); self.tray.setIcon(self._purple)
        self.tray.showMessage("DND ended", "Back to it!", QSystemTrayIcon.MessageIcon.Information, 2000)

    def _on_iw_started(self):
        self.monitor.internet_work = True
        self.monitor.seen.clear()

    def _on_iw_ended(self):
        self.monitor.internet_work = False
        self.monitor.seen.clear()

    def _on_deep_work_done(self):
        self.tray.showMessage(
            "Deep Work Complete", "Great session! Time for a break.",
            QSystemTrayIcon.MessageIcon.Information, 5000
        )

    def _on_dw_started(self, secs):
        self._overlay.update_time(secs)
        near_tray(self._overlay); self._overlay.show()
        self._panel.hide()

    def _on_overlay_clicked(self):
        self._overlay.hide(); self._panel.open_dnd()

    def _on_panel_hidden_dw(self):
        self._overlay.show()

    def _on_dw_ended_overlay(self):
        self._overlay.hide()

    def _nf(self):
        if self._dnd_icons:
            self.tray.setIcon(self._dnd_icons[self._fidx])
            self._fidx = (self._fidx + 1) % ICON_FRAMES

    def _on_idle(self):
        if self._dlg: return
        cfg = load_config(); dlg = IdleDialog(cfg); self._dlg = dlg
        dlg.show_near_tray(); dlg.exec()
        self._dlg = None; self.monitor.reset_idle()
        if dlg.open_panel: self._panel.open_states()

    def _on_app(self, key, name):
        if self._dlg: return
        cfg = load_config(); dlg = AppDialog(name, cfg); self._dlg = dlg
        dlg.show_near_tray(); dlg.exec()
        self._dlg = None
        if dlg.open_panel: self._panel.open_states()

    def _show_settings(self):
        dlg = SettingsDialog(); dlg.show_near_tray(); dlg.exec()

    def _quit(self):
        self.monitor.stop(); self.app.quit()

    def run(self): sys.exit(self.app.exec())

if __name__ == "__main__":
    FocusGuard().run()
