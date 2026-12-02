"""Top bar: title, connection status, data age, record and STOP buttons."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton

from theme import GREEN, MUTED, RED, YELLOW
from widgets.common import restyle

STATE_COLORS = {"connected": GREEN, "connecting": YELLOW, "searching": YELLOW, "disconnected": RED}


class HeaderBar(QFrame):
    record_toggled = Signal(bool)
    stop_clicked = Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName("Panel")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 8, 12, 8)
        lay.setSpacing(14)

        title = QLabel("UGV  CONTROL  STATION")
        title.setObjectName("AppTitle")
        lay.addWidget(title)

        self.dot = QLabel("●")
        self.status = QLabel("Starting ...")
        lay.addSpacing(10)
        lay.addWidget(self.dot)
        lay.addWidget(self.status)
        lay.addStretch()

        self.uptime = QLabel("")
        self.uptime.setObjectName("Muted")
        self.data_age = QLabel("")
        self.data_age.setObjectName("Muted")
        lay.addWidget(self.uptime)
        lay.addWidget(self.data_age)

        self.record = QPushButton("●  Record CSV")
        self.record.setObjectName("Record")
        self.record.setCheckable(True)
        self.record.setFocusPolicy(Qt.NoFocus)
        self.record.toggled.connect(self._on_record)
        lay.addWidget(self.record)

        stop = QPushButton("STOP")
        stop.setObjectName("Stop")
        stop.setFocusPolicy(Qt.NoFocus)
        stop.clicked.connect(self.stop_clicked.emit)
        lay.addWidget(stop)
        self.set_status("searching", "Starting ...")

    def _on_record(self, on):
        self.record.setProperty("recording", "true" if on else "false")
        self.record.setText("■  Recording ..." if on else "●  Record CSV")
        restyle(self.record)
        self.record_toggled.emit(on)

    def set_status(self, state, text):
        color = STATE_COLORS.get(state, MUTED)
        self.dot.setStyleSheet(f"color: {color}; font-size: 14pt;")
        self.status.setText(text)

    def set_uptime(self, seconds):
        if seconds is None:
            self.uptime.setText("")
        else:
            m, s = divmod(int(seconds), 60)
            self.uptime.setText(f"Link up {m:02d}:{s:02d}")

    def set_data_age(self, age):
        if age is None:
            self.data_age.setText("No data yet")
            self.data_age.setStyleSheet(f"color: {MUTED};")
        else:
            col = GREEN if age < 2.5 else (YELLOW if age < 5 else RED)
            self.data_age.setText(f"Data {age:.1f} s ago")
            self.data_age.setStyleSheet(f"color: {col};")
