"""
Camera and Unity panels.

Both are placeholders for now, with ready-made hooks for later:
  CameraPanel.show_frame(qimage)      -> draw one video frame (from receiver.py logic)
  SimulationPanel.embed_widget(w)     -> put any widget (e.g. an embedded Unity window) inside
"""
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QFrame, QLabel, QSizePolicy, QVBoxLayout

from theme import MUTED
from widgets.common import Panel


class _Placeholder(QFrame):
    def __init__(self, icon: str, headline: str, detail: str):
        super().__init__()
        self.setObjectName("Placeholder")
        lay = QVBoxLayout(self)
        lay.setAlignment(Qt.AlignCenter)
        for text, css in (
            (icon, "font-size: 26pt;"),
            (headline, "font-size: 12pt; font-weight: 600;"),
            (detail, f"color: {MUTED};"),
        ):
            lbl = QLabel(text)
            lbl.setAlignment(Qt.AlignCenter)
            lbl.setStyleSheet(css)
            lbl.setWordWrap(True)
            lay.addWidget(lbl)


class CameraPanel(Panel):
    def __init__(self):
        super().__init__("Camera feed  ·  ESP32-CAM")
        self.placeholder = _Placeholder("📷", "Coming soon",
                                        "Live ESP32-CAM video will appear here")
        self.view = QLabel()
        self.view.setAlignment(Qt.AlignCenter)
        self.view.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.view.setStyleSheet("background: black; border-radius: 8px;")
        self.view.hide()
        self.body.addWidget(self.placeholder, 1)
        self.body.addWidget(self.view, 1)

    def show_frame(self, qimage):
        """Hook for later: call with a QImage for every received frame."""
        if self.placeholder.isVisible():
            self.placeholder.hide()
            self.view.show()
        pix = QPixmap.fromImage(qimage).scaled(self.view.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.view.setPixmap(pix)


class SimulationPanel(Panel):
    def __init__(self):
        super().__init__("Simulation  ·  Unity")
        self.placeholder = _Placeholder("🧭", "Coming soon",
                                        "The Unity simulation will appear here")
        self.body.addWidget(self.placeholder, 1)

    def embed_widget(self, widget):
        """Hook for later: replace the placeholder with the Unity view."""
        self.placeholder.hide()
        self.body.addWidget(widget, 1)
